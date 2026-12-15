# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Inbound email handler for news.snapshot."""
import json
import logging
import re
import time
from datetime import timedelta

from bs4 import BeautifulSoup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.addons.mail.tools.alias_error import AliasError
from odoo.addons.newsassistant.models.news_source import parse_ai_json
from odoo.addons.queue_job.exception import RetryableJobError

_logger = logging.getLogger(__name__)

# Hard cap on the stored size of an inbound email body. Guards against
# oversized/spam messages exhausting memory or storage (the body is not the
# only cost: it is later sent to the LLM for extraction).
MAX_INBOUND_BODY_LENGTH = 500_000

# Inbound sender policy.
#
# The mailbox is a shared inbox: the standalone ``mail.alias`` has no parent
# record, so Odoo cannot resolve the ``followers`` contact restriction for it
# (``_alias_get_error`` returns a configuration error and every message is
# bounced). The alias is set to ``everyone`` so the shared inbox works, which
# means the alias itself is not an access control. The gate lives in code
# instead: by default only senders whose domain matches a registered, active
# ``news.source`` are processed, and every source is rate limited. Without this
# an unauthenticated sender could create sources/snapshots and trigger paid LLM
# calls without bound.
ALLOW_NEW_SOURCES_PARAM = "newsassistant_email.allow_new_sources"
MAX_PER_SOURCE_PER_HOUR_PARAM = (
    "newsassistant_email.max_messages_per_source_per_hour"
)
DEFAULT_MAX_MESSAGES_PER_SOURCE_PER_HOUR = 30

# Tags that can execute code or otherwise escape the intended markup. They are
# removed entirely from stored email HTML.
_DANGEROUS_TAGS = (
    "script", "style", "noscript", "iframe", "frame", "frameset",
    "object", "embed", "applet", "form", "input", "button", "select",
    "textarea", "meta", "link", "base", "svg", "math", "template",
)

# Attributes that must carry a safe URL scheme.
_URL_ATTRIBUTES = (
    "href", "src", "xlink:href", "formaction", "action", "background",
    "poster", "srcdoc", "data",
)


def extract_domain(email_from):
    """Extract the domain from an email address string.

    Handles formats like:
    - user@example.com
    - "Display Name" <user@example.com>
    - user@example.com, other@example.com (takes first)

    Args:
        email_from: The From header string.

    Returns:
        The domain string (e.g. 'example.com') or None if not parseable.
    """
    if not email_from:
        return None
    # Extract email address from angle brackets or plain
    match = re.search(r"[\w.+-]+@([\w.-]+\.[a-zA-Z]{2,})", email_from)
    if match:
        return match.group(1).lower()
    return None


def sanitize_email_html(html_content):
    """Sanitize inbound email HTML for storage.

    Removes:
    - Dangerous tags that can execute code (``<script>``, ``<iframe>``,
      ``<svg>`` with event handlers, form controls, …)
    - Event handler attributes (``on*``) and dangerous URL schemes
      (``javascript:``, ``vbscript:``, non-image ``data:`` URIs)
    - Tracking pixels (1x1 images) and common tracking-URL images
    - Hidden elements often used for tracking

    This is defence in depth: the stored value is only ever displayed as
    escaped text in the backend (see the ``raw_content`` field in the views).

    Args:
        html_content: Raw HTML from email body.

    Returns:
        Sanitized HTML string.
    """
    if not html_content:
        return ""

    soup = BeautifulSoup(html_content, "lxml")

    # Remove dangerous tags (and their content) entirely.
    for tag_name in _DANGEROUS_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    # Remove tracking pixels (1x1 images)
    for img in soup.find_all("img"):
        width = img.get("width", "")
        height = img.get("height", "")
        try:
            if int(width) <= 1 and int(height) <= 1:
                img.decompose()
                continue
        except (ValueError, TypeError):
            pass
        # Also remove by common tracking URL patterns
        src = img.get("src", "")
        if any(pattern in src.lower() for pattern in ["track", "pixel", "beacon", "open.gif"]):
            img.decompose()

    # Remove hidden elements often used for tracking
    for tag in soup.find_all(style=re.compile(r"display\s*:\s*none")):
        tag.decompose()

    # Strip event handlers and dangerous URL schemes from the remaining tags.
    for tag in soup.find_all(True):
        for attr in list(tag.attrs):
            name = attr.lower()
            value = tag.attrs[attr]
            if name.startswith("on"):
                del tag.attrs[attr]
                continue
            if name in _URL_ATTRIBUTES:
                joined = " ".join(value) if isinstance(value, list) else str(value)
                scheme = joined.strip().lower()
                if scheme.startswith(("javascript:", "vbscript:")) or (
                    scheme.startswith("data:") and not scheme.startswith("data:image/")
                ):
                    del tag.attrs[attr]

    return str(soup)


class NewsSnapshotEmail(models.Model):
    """Extends news.snapshot with inbound email handling via mail.alias.mixin."""

    _name = "news.snapshot"
    _inherit = ["news.snapshot", "mail.thread", "mail.alias.mixin.optional"]
    _description = "News Snapshot (Email)"

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        """Handle inbound email: create listing snapshot, auto-create source if needed.

        Called by Odoo's mail framework when a new email arrives at the alias.

        Creates a listing snapshot (``is_listing=True``) with the email body as
        raw content. The snapshot's ``_discover_articles()`` is then enqueued on
        the ``root.email_extraction`` channel to split the newsletter into
        individual article sections.

        Args:
            msg_dict: Dict with email metadata (email_from, body, subject, etc.)
            custom_values: Additional values to set on the created record.

        Returns:
            The created news.snapshot record.
        """
        email_from = msg_dict.get("email_from", "")
        body = msg_dict.get("body", "")
        subject = msg_dict.get("subject", "")

        _logger.info("Inbound email received from: %s, subject: %s", email_from, subject)

        # Authorise the sender before doing any work. The alias accepts mail from
        # anyone, so this is the access-control gate for the whole inbound
        # pipeline. On the mail-gateway path _alias_get_error() already bounces
        # rejected mail before it reaches here; raising as well covers direct
        # calls (RPC/tests) and keeps the guard in one place.
        reason = self._email_rejection_reason(msg_dict)
        if reason:
            _logger.warning(
                "Rejected inbound email from %s: %s", email_from, reason
            )
            raise UserError(reason)

        domain = extract_domain(email_from)

        # Lookup or auto-create the news.source for this domain
        source = self._get_or_create_email_source(domain)

        # Cap the stored size to avoid memory/storage exhaustion from
        # oversized (or malicious) messages.
        if body and len(body) > MAX_INBOUND_BODY_LENGTH:
            _logger.warning(
                "Inbound email body truncated from %d to %d chars (from %s)",
                len(body), MAX_INBOUND_BODY_LENGTH, email_from,
            )
            body = body[:MAX_INBOUND_BODY_LENGTH]

        # Sanitize email HTML body
        clean_body = sanitize_email_html(body) if body else ""

        # Create the listing snapshot — use skip_snapshot_extraction so the base
        # create() doesn't enqueue on the generic channel; we enqueue below
        # on the dedicated email sub-channel for immediate processing.
        create_vals = {
            "source_id": source.id,
            "raw_content": clean_body,
            "is_listing": True,
        }
        if custom_values:
            create_vals.update(custom_values)

        snapshot = self.env["news.snapshot"].with_context(
            skip_snapshot_extraction=True
        ).create(create_vals)

        # Enqueue discovery on the email-specific channel (higher priority,
        # separate from the website scraping backlog)
        snapshot.with_delay(
            channel="root.email_extraction",
            description=f"Email discovery: {snapshot.name}",
        )._discover_articles()

        # Create an email inbound log entry
        try:
            self.env["news.log"].create({
                "timestamp": fields.Datetime.now(),
                "level": "success",
                "category": "email",
                "message": f"Email received from {email_from}: {subject[:80]}",
                "source_id": source.id,
                "snapshot_id": snapshot.id,
            })
        except (KeyError, ValueError):
            _logger.exception("Failed to create email log")

        return snapshot

    # -------------------------------------------------------------------------
    # Inbound sender policy
    # -------------------------------------------------------------------------

    def _find_email_source_by_domain(self, domain):
        """Return the active email source registered for ``domain``, if any."""
        if not domain:
            return self.env["news.source"]
        return self.env["news.source"].sudo().search(
            [
                ("source_type", "=", "email"),
                ("sender_domain", "=", domain),
                ("active", "=", True),
            ],
            limit=1,
        )

    def _is_new_source_allowed(self):
        """Whether mail from an unregistered domain may create a new source.

        Disabled by default: an unauthenticated sender must not be able to
        create records and trigger AI calls at will. Enable with the
        ``newsassistant_email.allow_new_sources`` system parameter.
        """
        value = self.env["ir.config_parameter"].sudo().get_param(
            ALLOW_NEW_SOURCES_PARAM, default="False"
        )
        return str(value).strip().lower() in ("true", "1", "yes")

    def _get_max_messages_per_source_per_hour(self):
        """Per-source inbound rate limit (0 disables the limit)."""
        value = self.env["ir.config_parameter"].sudo().get_param(
            MAX_PER_SOURCE_PER_HOUR_PARAM,
            default=str(DEFAULT_MAX_MESSAGES_PER_SOURCE_PER_HOUR),
        )
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return DEFAULT_MAX_MESSAGES_PER_SOURCE_PER_HOUR

    def _is_source_rate_limited(self, source):
        """Whether ``source`` already received the hourly maximum of messages.

        Only inbound *listing* snapshots (one per received message) are
        counted. A single newsletter spawns an extra article (child) snapshot
        per extracted article, all carrying the same ``source_id``; counting
        those would let one message consume the whole hourly budget and bounce
        the source's next legitimate message.
        """
        limit = self._get_max_messages_per_source_per_hour()
        if limit <= 0:
            return False
        since = fields.Datetime.now() - timedelta(hours=1)
        recent = self.env["news.snapshot"].sudo().search_count(
            [
                ("source_id", "=", source.id),
                ("is_listing", "=", True),
                ("captured_at", ">=", since),
            ]
        )
        return recent >= limit

    def _email_rejection_reason(self, msg_dict):
        """Return a reason to reject an inbound message, or ``None`` to accept.

        The shared mailbox alias accepts mail from anyone, so this is the
        authorisation gate: an unknown sender domain is rejected unless
        new-source creation is explicitly enabled, and a per-source hourly cap
        bounds the work (and LLM cost) a single sender can trigger.
        """
        email_from = msg_dict.get("email_from") or ""
        domain = extract_domain(email_from)
        if not domain:
            return _(
                "The sender address could not be determined: %s", email_from[:120]
            )
        source = self._find_email_source_by_domain(domain)
        if not source:
            if not self._is_new_source_allowed():
                return _(
                    "The sender domain %(domain)s is not a registered news "
                    "source. An administrator must add it under News Assistant "
                    "→ Sources, or enable incoming mail from unknown senders in "
                    "the News Assistant settings.",
                    domain=domain,
                )
            return None
        if self._is_source_rate_limited(source):
            return _(
                "Rate limit reached for source %(name)s: at most %(limit)s "
                "message(s) per hour.",
                name=source.name,
                limit=self._get_max_messages_per_source_per_hour(),
            )
        return None

    def _alias_get_error(self, message, message_dict, alias):
        """Reject inbound mail that fails the sender policy (gateway path).

        Returning an ``AliasError`` makes the mail gateway bounce the message
        before any record is created, so the shared alias can no longer be used
        to create sources/snapshots or enqueue AI jobs at will.
        """
        error = super()._alias_get_error(message, message_dict, alias)
        if error:
            return error
        # Only guard the creation path; replies to an existing thread do not
        # reach the model through this alias.
        if self:
            return False
        reason = self._email_rejection_reason(message_dict)
        if reason:
            _logger.warning(
                "Bouncing inbound email from %s: %s",
                message_dict.get("email_from"),
                reason,
            )
            return AliasError("error_sender_not_allowed", reason)
        return False

    # -------------------------------------------------------------------------
    # Newsletter Article Discovery
    # -------------------------------------------------------------------------

    _NEWSLETTER_SPLIT_PROMPT = (
        "/no_think\n"
        "You are a newsletter extraction assistant. Given the text content of a newsletter, "
        "identify all individual news articles or stories within it.\n\n"
        "Each article typically has:\n"
        "- A headline or title (often in h1, h2, or a styled heading tag)\n"
        "- A body paragraph or summary\n"
        "- Possibly a date, author, or read-more link\n\n"
        "EXCLUDE:\n"
        "- Navigation links, footer sections, social media links\n"
        "- Unsubscribe links, advertisement banners, sponsored content\n"
        "- Repeated headers/footers of the newsletter itself\n\n"
        "INCLUDE the COMPLETE article body text for each article, not just the teaser.\n"
        "The 'content' field must contain the full body of the article including all HTML\n"
        "paragraphs, lists, and formatting — everything a reader would see as the article.\n\n"
        "Return a JSON object with a single field:\n"
        '- "articles": a JSON array of objects, each with:\n'
        '    - "title": the article headline (string)\n'
        '    - "content": the FULL article body text with all HTML markup (string)\n\n'
        'Return a single valid JSON object like {"articles": [{"title": "...", "content": "..."}, ...]}. '
        "No markdown formatting, no explanation, no code fences."
    )

    def _discover_articles_email(self):
        """Discover article sections from a newsletter listing snapshot.

        Sends the newsletter HTML to the AI to identify individual article
        sections. For each section found, creates a child snapshot with
        ``parent_id`` pointing to this listing snapshot. Each child snapshot
        auto-enqueues ``_extract_articles()`` for single-article extraction.
        """
        self.ensure_one()
        _logger.info("Discovering articles from newsletter listing: %s", self.name)

        start_time = time.time()
        log_entries = []
        job_id = self._resolve_job_id()

        self._add_discovery_log_entry(log_entries, "info", f"Starting newsletter article discovery: {self.name}")

        if not self.raw_content or not self.raw_content.strip():
            self._add_discovery_log_entry(log_entries,"warning", "Newsletter has no content — skipping discovery")
            self._create_discovery_log(
                level="warning",
                message="No content to discover",
                duration=time.time() - start_time,
                entries=log_entries,
                job_id=job_id,
            )
            _logger.warning("Newsletter snapshot %s has no raw_content", self.name)
            return

        self._add_discovery_log_entry(log_entries,"info", "Calling LLM for newsletter article splitting")
        # Extract plain text to reduce token count and avoid timeout
        content_soup = BeautifulSoup(self.raw_content, "lxml")
        for tag_name in ("script", "style", "nav", "footer", "aside", "noscript", "svg", "iframe"):
            for tag in content_soup.find_all(tag_name):
                tag.decompose()
        clean_text = content_soup.get_text(separator="\n", strip=True)
        # Truncate to avoid AI timeout on very large newsletters
        if len(clean_text) > 20000:
            clean_text = clean_text[:20000]
        self._add_discovery_log_entry(log_entries,"info", f"Text content: {len(clean_text)} chars (was {len(self.raw_content)} chars HTML)")
        try:
            ai_result = self.source_id._call_infomaniak_ai(
                self._NEWSLETTER_SPLIT_PROMPT, clean_text, temperature=0.1
            )
            ai_response = ai_result["content"]
            self._add_discovery_log_entry(log_entries,
                "info",
                f"LLM response received ({ai_result['usage']['total_tokens']} tokens)",
                duration=ai_result["duration_ms"] / 1000,
                metadata={
                    "request": ai_result["request"],
                    "response": ai_result["response"],
                    "usage": ai_result["usage"],
                    "timing": {"duration_ms": ai_result["duration_ms"]},
                },
            )
        except RetryableJobError:
            raise
        except Exception as e:
            _logger.exception("AI error discovering articles from newsletter %s", self.name)
            self._add_discovery_log_entry(log_entries,"error", f"AI newsletter splitting failed: {e}")
            self._create_discovery_log(
                level="error",
                message=f"AI newsletter splitting failed: {e}",
                duration=time.time() - start_time,
                entries=log_entries,
                job_id=job_id,
            )
            return

        # Parse AI response
        try:
            parsed = parse_ai_json(ai_response, expect_array=False)
            if isinstance(parsed, dict) and "articles" in parsed:
                articles_data = parsed["articles"]
            elif isinstance(parsed, list):
                articles_data = parsed
            else:
                raise ValueError("Expected a JSON object with 'articles' key")
            if not isinstance(articles_data, list):
                raise ValueError("'articles' must be a JSON array")
        except (ValueError, json.JSONDecodeError) as e:
            self._add_discovery_log_entry(log_entries,"error", f"Invalid AI response: {e}",
                      metadata={"raw_response_preview": ai_response[:500]})
            self._create_discovery_log(
                level="error",
                message=f"Invalid AI response: {e}",
                duration=time.time() - start_time,
                entries=log_entries,
                job_id=job_id,
            )
            return

        if not articles_data:
            self._add_discovery_log_entry(log_entries,"warning", "No articles identified in newsletter")
            self._create_discovery_log(
                level="warning",
                message="No articles found in newsletter",
                duration=time.time() - start_time,
                entries=log_entries,
                job_id=job_id,
            )
            return

        # Create articles directly from the newsletter split — the content is
        # already inline (no separate fetch needed), and the AI has already
        # extracted title + content. Child snapshots are created for audit
        # purposes but articles are created immediately to avoid the
        # single-article extraction prompt rejecting short teaser content.
        Article = self.env["news.article"]
        created_count = 0
        for article_item in articles_data:
            title = (article_item.get("title") or "").strip()
            content = (article_item.get("content") or "").strip()
            if not content:
                continue

            # Create a child snapshot for audit trail
            child = self.env["news.snapshot"].with_context(
                skip_snapshot_extraction=True
            ).create({
                "source_id": self.source_id.id,
                "parent_id": self.id,
                "raw_content": content,
                "is_listing": False,
            })

            # Create article directly from the newsletter split data
            now = fields.Datetime.now()
            article = Article.create({
                "snapshot_id": child.id,
                "title": title or "Untitled",
                "state": "scraped",
                "scrape_date": now,
                "date": fields.Date.today(),
                "summary": content[:200] if len(content) > 200 else content,
                "content": content,
            })
            created_count += 1
            self._add_discovery_log_entry(log_entries,"info", f"Article created: {title[:50]} (id={article.id})",
                      metadata={"article_id": article.id, "title": title, "child_id": child.id})

        self._add_discovery_log_entry(log_entries,"info", f"Discovery complete: {created_count} articles created")
        self._create_discovery_log(
            level="success",
            message=f"Discovered {created_count} articles from newsletter",
            duration=time.time() - start_time,
            entries=log_entries,
            job_id=job_id,
        )
        _logger.info("Newsletter %s: discovered %d articles", self.name, created_count)

    def _add_discovery_log_entry(self, log_entries, level, message, duration=None, metadata=None):
        log_entries.append({
            "timestamp": fields.Datetime.now(),
            "level": level,
            "message": message,
            "duration": duration,
            "metadata": metadata,
        })

    def _create_discovery_log(self, level, message, duration=None, entries=None, job_id=None, created_count=0):
        """Create a news.log record for a newsletter discovery operation.

        Args:
            level: Log severity level (e.g. 'info', 'warning', 'error').
            message: Human-readable description of the discovery operation.
            duration: Optional execution time in seconds.
            entries: Optional list of dicts with per-article log entry data.
                Each dict may contain 'timestamp', 'level', 'message', 'duration', 'metadata'.
            job_id: Optional ID of the associated queue job.
            created_count: Number of articles created during discovery.

        Returns:
            The newly created news.log record.
        """
        Log = self.env["news.log"]
        LogEntry = self.env["news.log.entry"]

        log = Log.create({
            "timestamp": fields.Datetime.now(),
            "level": level,
            "category": "email",
            "message": message,
            "duration": duration,
            "source_id": self.source_id.id,
            "snapshot_id": self.id,
            "job_id": job_id,
        })

        if entries:
            entry_vals = []
            for entry_data in entries:
                metadata = entry_data.get("metadata")
                if metadata and not isinstance(metadata, str):
                    metadata = json.dumps(metadata, ensure_ascii=False)
                entry_vals.append({
                    "log_id": log.id,
                    "timestamp": entry_data.get("timestamp", fields.Datetime.now()),
                    "level": entry_data.get("level", "info"),
                    "message": entry_data.get("message", ""),
                    "duration": entry_data.get("duration"),
                    "metadata": metadata,
                })
            LogEntry.create(entry_vals)

        return log

    def _get_or_create_email_source(self, domain):
        """Look up an email source by sender domain, or create one.

        Creation only happens for senders that passed ``_email_rejection_reason``
        (i.e. the domain was explicitly allowed). Callers must keep it that way
        — this method itself does not re-authorise.

        Args:
            domain: The sender's email domain (e.g. 'example.com').

        Returns:
            A news.source record.
        """
        # Look for existing email source with this domain
        source = self._find_email_source_by_domain(domain)
        if source:
            _logger.info("Found existing email source for domain %s: %s", domain, source.name)
            return source

        # Auto-create: the publication name is derived locally (the domain
        # itself) by default. Calling the external AI for an arbitrary
        # attacker-chosen domain is opt-in, to avoid turning inbound mail into
        # an unauthenticated, unbounded paid-API amplification vector.
        if self._is_ai_source_naming_enabled():
            name = self._ai_get_source_name(domain)
        else:
            name = domain

        _logger.info("Creating new email source for domain %s with name '%s'", domain, name)
        source = self.env["news.source"].sudo().create({
            "name": name,
            "source_type": "email",
            "sender_domain": domain,
            "active": True,
            "state": "ok",
        })
        return source

    def _is_ai_source_naming_enabled(self):
        """Whether auto-created sources may use an external AI call for naming.

        Disabled by default; enable with the
        ``newsassistant_email.ai_source_naming`` system parameter.
        """
        value = self.env["ir.config_parameter"].sudo().get_param(
            "newsassistant_email.ai_source_naming", default="False"
        )
        return str(value).strip().lower() in ("true", "1", "yes")

    def _ai_get_source_name(self, domain):
        """Use AI to determine the publication name for an email domain.

        Falls back to the domain name if AI call fails.

        Args:
            domain: The sender domain (e.g. 'morningbrew.com').

        Returns:
            A human-readable publication name string.
        """
        try:
            system_prompt = (
                "/no_think\n"
                "You are a knowledgeable assistant. Given an email domain, return ONLY the "
                "well-known publication or newsletter name associated with that domain. "
                "Return just the name, nothing else. If you don't know it, return the domain itself."
            )
            user_content = f"Email domain: {domain}"

            result = self.env["news.source"]._call_infomaniak_ai(system_prompt, user_content)
            name = result.get("content", "").strip()

            name = name.strip('"\'').strip()
            if name and len(name) <= 100:
                return name
        except RetryableJobError:
            raise
        except (KeyError, AttributeError) as e:
            _logger.warning("AI source naming failed for domain %s: %s", domain, e)

        # Fallback: use domain
        return domain
