# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Website scraping extension for news.source."""
import base64
import json
import logging
import time
from urllib.parse import urljoin, urlparse

from odoo import _, api, fields, models

from odoo.addons.queue_job.exception import RetryableJobError
from odoo.addons.newsassistant.models.news_source import normalize_url, parse_ai_json

from .image_utils import select_header_image
from .markdown_utils import markdown_to_html
from .url_safety import is_safe_outbound_url

_logger = logging.getLogger(__name__)


class NewsSourceWebsite(models.Model):
    """Extends news.source with website scraping capabilities."""

    _inherit = "news.source"

    _LISTING_AI_PROMPT = (
        "/no_think\n"
        "You are a news extraction assistant. Given markdown content from a news listing page, "
        "extract all news article links from the MAIN CONTENT AREA (not navigation menus).\n\n"
        "INCLUDE: Individual article links that typically have:\n"
        "- Specific, descriptive titles (not just 'News' or category names)\n"
        "- Publication dates near them\n"
        "- URLs containing patterns like /artikel/, /article/, /post/, /blog/, or date segments\n\n"
        "EXCLUDE:\n"
        "- Navigation menu links\n"
        "- Category/topic index pages (URLs often ending in /news or /category/)\n"
        "- Links with generic titles like 'News', 'Aktuell', 'Blog' that lead to listing pages\n"
        "- Pagination, social media, and footer links\n\n"
        "Return ONLY a JSON object with two fields:\n"
        '- "language": the ISO 639-1 language code of the page content (e.g. "de", "fr", "en")\n'
        '- "articles": a JSON array of objects, each with "title" (string) and "url" (string) fields\n\n'
        "Extract URLs exactly as they appear in the markdown links [text](url). "
        'Return a single valid JSON object like {"language": "de", "articles": [{...}, {...}]}. '
        "No markdown formatting, no explanation, no code fences."
    )

    def action_scrape_now(self):
        """Manual trigger: queue a scrape job for this source."""
        self.ensure_one()
        self.with_delay(
            channel="root.newsassistant",
            description=f"Manual scrape: {self.name}",
        )._scrape_listing()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Scrape Started"),
                "message": _("Scraping source in background..."),
                "type": "info",
                "sticky": False,
            },
        }

    @api.model
    def _cron_scrape_all(self):
        """Cron entry point: enqueue a scrape job for each active website source."""
        sources = self.search([("active", "=", True), ("source_type", "=", "website")])
        for source in sources:
            source.with_delay(
                channel="root.newsassistant",
                description=f"Scrape listing: {source.name}",
            )._scrape_listing()

    def _create_listing_log(self, level, message, duration=None, entries=None, job_id=None):
        """Create a news.log record for a listing scrape operation."""
        Log = self.env["news.log"]
        LogEntry = self.env["news.log.entry"]

        log_vals = {
            "timestamp": fields.Datetime.now(),
            "level": level,
            "category": "listing",
            "message": message,
            "duration": duration,
            "source_id": self.id,
            "job_id": job_id,
        }

        log = Log.create(log_vals)

        if entries:
            for entry_data in entries:
                metadata = entry_data.get("metadata")
                if metadata and not isinstance(metadata, str):
                    metadata = json.dumps(metadata, ensure_ascii=False)
                LogEntry.create({
                    "log_id": log.id,
                    "timestamp": entry_data.get("timestamp", fields.Datetime.now()),
                    "level": entry_data.get("level", "info"),
                    "message": entry_data.get("message", ""),
                    "duration": entry_data.get("duration"),
                    "metadata": metadata,
                })

        return log

    def _record_fetch_failure(self, message, entries=None, job_id=None, duration=None):
        """Record a transient listing-fetch failure so it survives a retry.

        ``queue_job`` rolls back the job's own transaction when it reschedules a
        ``RetryableJobError`` and forbids commits from inside the job, so a
        failure written on the job's cursor is discarded before the retry — and
        the source keeps showing its previous, stale state (its ``state`` stays
        ``ok`` even though crawling is broken). When running inside a queue job
        we therefore persist the failure on a separate, immediately committed
        transaction, so the source visibly reports the problem in the UI while
        retries continue. Outside a queue job the current cursor is committed at
        the end of the request anyway, so the write happens on it directly.
        """
        def record(source):
            # Only log the first occurrence of a given failure, not once per retry.
            if source.state == "error" and source.error_message == message:
                return
            source.write({"state": "error", "error_message": message})
            source._create_listing_log(
                level="warning",
                message=message,
                duration=duration,
                entries=entries or [],
                job_id=job_id,
            )

        if job_id:
            with self.env.registry.cursor() as cr:
                env = api.Environment(cr, self.env.uid, self.env.context)
                record(self.with_env(env))
        else:
            record(self)

    def _fetch_page(self, url):
        """Fetch ``url`` through the scraping provider selected in settings.

        Centralises the SSRF guard so every installed provider benefits from the
        same protection: only ``http(s)`` URLs pointing at public addresses are
        allowed (unless private networks are explicitly permitted).

        Returns:
            Tuple of ``(markdown_content, images_dict)``.

        Raises:
            ValueError: if the URL is unsafe or the provider reports a permanent
                error.
            RetryableJobError: on transient provider failures.
        """
        allow_private = self._get_allow_private_urls()
        if not is_safe_outbound_url(url, allow_private=allow_private):
            raise ValueError(f"Refusing to fetch unsafe or non-public URL: {url}")
        provider = self.env["news.scraper.provider"]._get_active_provider()
        return provider.fetch_page(url)

    def _get_allow_private_urls(self):
        """Whether scraping may target private/internal addresses.

        Disabled by default (SSRF protection). Enable with the
        ``newsassistant_website.allow_private_urls`` system parameter.
        """
        value = self.env["ir.config_parameter"].sudo().get_param(
            "newsassistant_website.allow_private_urls", default="False"
        )
        return str(value).strip().lower() in ("true", "1", "yes")

    def _scrape_listing(self):
        """Queue job: fetch the listing page, create a listing snapshot.

        Stage 1: Fetches the listing page through the active scraping provider,
        creates a listing ``news.snapshot`` with the fetched content. The
        snapshot's ``_discover_articles()`` is auto-enqueued to find article
        URLs and create child snapshots.
        """
        self.ensure_one()
        _logger.info("Scraping listing for source: %s (%s)", self.name, self.url)

        start_time = time.time()
        log_entries = []

        job_id_ctx = self.env.context.get("job_uuid")
        job_id = None

        if job_id_ctx:
            job = self.env["queue.job"].search([("uuid", "=", job_id_ctx)], limit=1)
            job_id = job.id if job else None

        def add_entry(level, message, duration=None, metadata=None):
            log_entries.append({
                "timestamp": fields.Datetime.now(),
                "level": level,
                "message": message,
                "duration": duration,
                "metadata": metadata,
            })

        add_entry("info", f"Starting listing scrape for {self.name}", metadata={"url": self.url})

        # Fetch listing page via the configured scraping provider
        fetch_start = time.time()
        try:
            content, _ = self._fetch_page(self.url)
            fetch_duration = time.time() - fetch_start
            add_entry(
                "info",
                f"Page fetch complete ({len(content)} chars)",
                duration=fetch_duration,
                metadata={"url": self.url, "content_length": len(content)},
            )
        except RetryableJobError as e:
            fetch_duration = time.time() - fetch_start
            add_entry("warning", f"Page fetch failed, will retry: {e}", duration=fetch_duration)
            _logger.warning("Transient fetch error for source %s: %s", self.name, e)
            self._record_fetch_failure(
                message=f"Fetch failed, retry scheduled: {e}",
                entries=log_entries,
                job_id=job_id,
                duration=time.time() - start_time,
            )
            raise
        except ValueError as e:
            fetch_duration = time.time() - fetch_start
            add_entry("error", f"Page fetch failed: {e}", duration=fetch_duration)
            self.write({"state": "error", "error_message": str(e)})
            self._create_listing_log(
                level="error",
                message=f"Fetch failed: {e}",
                duration=time.time() - start_time,
                entries=log_entries,
                job_id=job_id,
            )
            _logger.warning("Fetch error for source %s: %s", self.name, e)
            return

        # Create listing snapshot (auto-enqueues _discover_articles)
        listing_snapshot = self.env["news.snapshot"].create({
            "source_id": self.id,
            "raw_content": content,
            "url": self.url,
            "is_listing": True,
        })

        # Update source state
        total_duration = time.time() - start_time
        self.write({
            "state": "ok",
            "error_message": False,
            "last_scrape_date": fields.Datetime.now(),
        })

        add_entry("info", f"Listing snapshot created (id={listing_snapshot.id}) — discovery will follow")
        self._create_listing_log(
            level="success",
            message=f"Listing snapshot created, discovery enqueued",
            duration=total_duration,
            entries=log_entries,
            job_id=job_id,
        )
        _logger.info("Source %s: listing snapshot %d created", self.name, listing_snapshot.id)

    def _fetch_and_create_snapshot(self, article_url, title="", parent_listing_id=None):
        """Queue job: fetch an article page and create a child snapshot.

        The page is fetched through the active scraping provider. The child
        snapshot is created with ``skip_snapshot_extraction=True`` to
        prevent the base create() from enqueuing a separate extraction job.
        Instead, ``_extract_articles_website()`` is called synchronously to
        handle extraction and header image selection.

        Args:
            article_url: The canonical article URL to fetch.
            title: Optional title hint from the listing page.
            parent_listing_id: Optional ID of the listing snapshot to link as parent.
        """
        self.ensure_one()
        _logger.info("Fetching article page for snapshot: %s", article_url)

        try:
            markdown_content, images_dict = self._fetch_page(article_url)
        except RetryableJobError:
            raise
        except ValueError as e:
            _logger.warning("Page fetch failed for %s: %s", article_url, e)
            return

        if not markdown_content or not markdown_content.strip():
            _logger.warning("No content returned for %s", article_url)
            return

        # Convert Markdown → HTML (canonical format for snapshots)
        html_content = markdown_to_html(markdown_content)

        # Create the child snapshot — skip auto-enqueue, we handle extraction inline
        create_vals = {
            "source_id": self.id,
            "raw_content": html_content,
            "url": article_url,
        }
        if parent_listing_id:
            create_vals["parent_id"] = parent_listing_id

        snapshot = self.env["news.snapshot"].with_context(
            skip_snapshot_extraction=True
        ).create(create_vals)

        # Run website-specific extraction inline (extraction + header image + URL)
        snapshot.with_context(
            website_article_url=article_url,
            website_article_title=title,
            website_images_dict=images_dict,
        )._extract_articles_website()

        _logger.info("Snapshot created for %s (id=%d)", article_url, snapshot.id)


class NewsSnapshotWebsite(models.Model):
    """Website-specific article extraction from snapshots."""

    _inherit = "news.snapshot"

    def _discover_articles_website(self):
        """Discover article URLs from a website listing snapshot and enqueue per-article fetch jobs.

        Reads the listing snapshot's raw content (markdown), sends it to AI to
        extract article URLs, then enqueues one ``_fetch_and_create_snapshot``
        job per discovered URL.
        """
        self.ensure_one()
        _logger.info("Discovering articles from website listing snapshot: %s", self.name)

        start_time = time.time()
        log_entries = []
        job_id = self._resolve_job_id()

        def add_entry(level, message, duration=None, metadata=None):
            log_entries.append({
                "timestamp": fields.Datetime.now(),
                "level": level,
                "message": message,
                "duration": duration,
                "metadata": metadata,
            })

        add_entry("info", f"Starting article discovery for listing: {self.name}")

        if not self.raw_content or not self.raw_content.strip():
            add_entry("warning", "Listing snapshot has no raw content — skipping discovery")
            _logger.warning("Listing snapshot %s has no raw_content", self.name)
            return

        # AI: discover article URLs from listing content
        system_prompt = NewsSourceWebsite._LISTING_AI_PROMPT
        add_entry("info", "Calling LLM for article URL extraction")
        try:
            ai_result = self.source_id._call_infomaniak_ai(system_prompt, self.raw_content)
            ai_response = ai_result["content"]
            add_entry(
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
            add_entry("error", f"AI URL extraction failed: {e}")
            _logger.exception("AI error discovering articles from listing %s", self.name)
            self._create_discovery_log("error", f"AI extraction failed: {e}",
                                       time.time() - start_time, log_entries, job_id)
            return

        # Parse AI response
        source_url = self.url or ""
        try:
            parsed = parse_ai_json(ai_response, expect_array=False)
            if isinstance(parsed, dict) and "articles" in parsed:
                articles_data = parsed.get("articles", [])
            elif isinstance(parsed, list):
                articles_data = parsed
            else:
                raise ValueError("Expected a JSON object with 'articles' key or a JSON array")
            if not isinstance(articles_data, list):
                raise ValueError("'articles' must be a JSON array")
            add_entry("info", f"Parsed {len(articles_data)} article links from response",
                      metadata={"count": len(articles_data)})
        except (json.JSONDecodeError, ValueError) as e:
            add_entry("error", f"Invalid AI response: {e}")
            self._create_discovery_log("error", f"Invalid AI response: {e}",
                                       time.time() - start_time, log_entries, job_id)
            return

        # For each discovered URL: enqueue fetch job
        new_count = 0
        for item in articles_data:
            title = item.get("title", "").strip()
            url = item.get("url", "").strip()
            if not url:
                continue

            # Resolve relative and protocol-relative URLs
            if url.startswith("//"):
                url = urlparse(source_url).scheme + ":" + url
            elif not url.startswith(("http://", "https://")):
                url = urljoin(source_url, url)

            normalized = normalize_url(url)

            # Skip listing page URL itself
            if source_url and normalized == normalize_url(source_url):
                continue

            # Skip non-http URLs
            if not normalized.startswith(("http://", "https://")):
                continue

            # Skip URLs that would fetch from the internal network / metadata
            # endpoints (SSRF protection). The final fetch re-checks this too.
            if not is_safe_outbound_url(
                normalized, allow_private=self.source_id._get_allow_private_urls()
            ):
                add_entry("warning", f"Skipped unsafe URL: {normalized[:120]}")
                continue

            # Skip binary resources
            path_lower = urlparse(normalized).path.lower()
            skip_extensions = (
                ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
                ".zip", ".rar", ".gz", ".tar",
                ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp",
                ".mp3", ".mp4", ".avi", ".mov",
            )
            if path_lower.endswith(skip_extensions):
                continue

            # Dedup: skip if article with this URL already exists
            existing = self.env["news.article"].with_context(active_test=False).search(
                [("url", "=", normalized)], limit=1
            )
            if existing:
                continue

            # Enqueue per-article fetch job
            self.source_id.with_delay(
                channel="root.newsassistant",
                description=f"Fetch article: {(title or normalized)[:50]}",
            )._fetch_and_create_snapshot(normalized, title, parent_listing_id=self.id)
            new_count += 1

        add_entry("info", f"Discovery complete: {new_count} new articles enqueued")
        self._create_discovery_log("success",
            f"Found {len(articles_data)} articles, {new_count} new enqueued",
            time.time() - start_time, log_entries, job_id)
        _logger.info("Listing %s: discovered %d articles, %d new",
                     self.name, len(articles_data), new_count)

    def _create_discovery_log(self, level, message, duration, entries, job_id):
        """Create a news.log record for a discovery operation."""
        Log = self.env["news.log"]
        LogEntry = self.env["news.log.entry"]

        log = Log.create({
            "timestamp": fields.Datetime.now(),
            "level": level,
            "category": "listing",
            "message": message,
            "duration": duration,
            "source_id": self.source_id.id,
            "snapshot_id": self.id,
            "job_id": job_id,
        })

        if entries:
            for entry_data in entries:
                metadata = entry_data.get("metadata")
                if metadata and not isinstance(metadata, str):
                    metadata = json.dumps(metadata, ensure_ascii=False)
                LogEntry.create({
                    "log_id": log.id,
                    "timestamp": entry_data.get("timestamp", fields.Datetime.now()),
                    "level": entry_data.get("level", "info"),
                    "message": entry_data.get("message", ""),
                    "duration": entry_data.get("duration"),
                    "metadata": metadata,
                })

        return log

    def _extract_articles_website(self):
        """Website-specific extraction: calls base extraction then adds header image, URL, and language.

        This is called instead of the base _extract_articles() for website-sourced snapshots,
        to add header image selection, URL tracking, and language detection.
        """
        self.ensure_one()
        article_url = self.env.context.get("website_article_url", "")
        article_title = self.env.context.get("website_article_title", "")
        images_dict = self.env.context.get("website_images_dict", {})

        # Run base extraction
        self._extract_articles()

        # Find the article just created
        article = self.env["news.article"].search(
            [("snapshot_id", "=", self.id)], limit=1
        )
        if not article:
            return

        vals = {}

        # Store the article URL (needed for dedup)
        if article_url and not article.url:
            vals["url"] = normalize_url(article_url)

        # Select header image
        if images_dict:
            image_data, filename = select_header_image(
                images_dict,
                base_url=article_url,
                allow_private=self.source_id._get_allow_private_urls(),
            )
            if image_data:
                vals["header_image"] = base64.b64encode(image_data).decode("utf-8")
                vals["header_image_filename"] = filename

        # Use title hint if AI didn't extract one
        if article_title and (not article.title or article.title == "Untitled"):
            vals["title"] = article_title

        if vals:
            try:
                with self.env.cr.savepoint():
                    article.write(vals)
            except Exception as e:
                err_str = str(e)
                if vals.get("url") and ("unique constraint" in err_str.lower() or "UniqueViolation" in err_str):
                    existing = self.env["news.article"].search(
                        [("url", "=", vals["url"])], limit=1
                    )
                    if existing:
                        _logger.info("Duplicate URL %s — removing duplicate article %d, keeping %d",
                                     vals["url"], article.id, existing.id)
                        article.unlink()
                        article = existing
                    else:
                        raise
                else:
                    raise
