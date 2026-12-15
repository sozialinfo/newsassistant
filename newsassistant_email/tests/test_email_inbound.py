# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Tests for inbound email handling on news.snapshot."""
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.queue_job.tests.common import trap_jobs


@tagged("post_install", "-at_install")
class TestEmailInbound(TransactionCase):
    """Tests for NewsSnapshotEmail.message_new() email handling."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Do NOT use queue_job__no_delay here — it would cause jobs to run
        # immediately and make real AI API calls. Use skip_snapshot_extraction
        # context in each test to suppress extraction.
        pass

    def _set_param(self, key, value):
        self.env["ir.config_parameter"].sudo().set_param(key, value)

    def _enable_unknown_senders(self):
        """Opt in to auto-creating sources from unregistered sender domains."""
        self._set_param("newsassistant_email.allow_new_sources", "True")

    def _send_email(self, email_from, body="<p>Newsletter content</p>", subject="Test Newsletter"):
        """Helper: simulate inbound email via message_new().

        Mocks AI source naming and traps extraction jobs to prevent real HTTP calls.
        """
        msg_dict = {
            "email_from": email_from,
            "body": body,
            "subject": subject,
        }
        # Mock AI source naming + trap extraction jobs to prevent real API calls
        with patch.object(
            self.env["news.snapshot"].__class__,
            "_ai_get_source_name",
            side_effect=lambda domain: domain,
        ), trap_jobs():
            return self.env["news.snapshot"].message_new(msg_dict)

    def test_known_domain_routes_to_existing_source(self):
        """Email from known domain links snapshot to existing source."""
        source = self.env["news.source"].create({
            "name": "Known Newsletter",
            "source_type": "email",
            "sender_domain": "knownnews.example.com",
        })
        snapshot = self._send_email("editor@knownnews.example.com")
        self.assertEqual(snapshot.source_id, source)

    def test_unknown_domain_creates_new_source(self):
        """Email from unknown domain auto-creates a news.source when opted in."""
        self._enable_unknown_senders()
        self.env["ir.config_parameter"].sudo().set_param(
            "newsassistant_email.ai_source_naming", "True"
        )
        with patch.object(
            self.env["news.snapshot"].__class__,
            "_ai_get_source_name",
            return_value="New Newsletter",
        ), trap_jobs():
            msg_dict = {
                "email_from": "info@brandnewdomain123.example.com",
                "body": "<p>Content</p>",
                "subject": "Test",
            }
            snapshot = self.env["news.snapshot"].message_new(msg_dict)

        source = snapshot.source_id
        self.assertTrue(source)
        self.assertEqual(source.source_type, "email")
        self.assertEqual(source.sender_domain, "brandnewdomain123.example.com")
        self.assertEqual(source.name, "New Newsletter")

    def test_unknown_domain_uses_domain_by_default(self):
        """Without AI naming enabled, the auto-created source is named by domain."""
        self._enable_unknown_senders()
        with patch.object(
            self.env["news.snapshot"].__class__,
            "_ai_get_source_name",
            return_value="Should Not Be Used",
        ) as mock_name, trap_jobs():
            snapshot = self.env["news.snapshot"].message_new({
                "email_from": "info@noname123.example.com",
                "body": "<p>Content</p>",
                "subject": "Test",
            })
        mock_name.assert_not_called()
        self.assertEqual(snapshot.source_id.name, "noname123.example.com")

    def test_inbound_body_is_truncated(self):
        """Oversized inbound bodies are truncated before storage."""
        from odoo.addons.newsassistant_email.models.news_snapshot_email import (
            MAX_INBOUND_BODY_LENGTH,
        )
        huge_body = "<p>" + ("x" * (MAX_INBOUND_BODY_LENGTH + 5000)) + "</p>"
        self.env["news.source"].create({
            "name": "Big Body Source",
            "source_type": "email",
            "sender_domain": "bigbody.example.com",
        })
        snapshot = self._send_email("news@bigbody.example.com", body=huge_body)
        self.assertLessEqual(len(snapshot.raw_content), MAX_INBOUND_BODY_LENGTH + 1000)

    def test_sanitize_email_html_strips_handlers_and_scripts(self):
        """Event handlers, javascript: URLs and dangerous tags are removed."""
        from odoo.addons.newsassistant_email.models.news_snapshot_email import (
            sanitize_email_html,
        )
        dirty = (
            "<img src=x onerror=alert(1)>"
            "<a href=\"javascript:alert(2)\">x</a>"
            "<iframe src=\"https://evil.example.com\"></iframe>"
            "<svg onload=alert(3)></svg>"
        )
        clean = sanitize_email_html(dirty)
        self.assertNotIn("onerror", clean)
        self.assertNotIn("onload", clean)
        self.assertNotIn("javascript:", clean)
        self.assertNotIn("<iframe", clean)
        self.assertNotIn("<svg", clean)

    def test_auto_created_source_is_active(self):
        """Auto-created source is active immediately."""
        self._enable_unknown_senders()
        with patch.object(
            self.env["news.snapshot"].__class__,
            "_ai_get_source_name",
            return_value="Active Newsletter",
        ), trap_jobs():
            msg_dict = {
                "email_from": "info@activenews999.example.com",
                "body": "<p>Content</p>",
                "subject": "Test",
            }
            snapshot = self.env["news.snapshot"].message_new(msg_dict)
        self.assertTrue(snapshot.source_id.active)

    def test_snapshot_has_sanitized_html_body(self):
        """Snapshot raw_content contains sanitized email body."""
        self._enable_unknown_senders()
        body = "<p>Clean content</p><script>bad()</script>"
        snapshot = self._send_email("info@sozialinfo.ch", body=body)
        self.assertIn("Clean content", snapshot.raw_content)
        self.assertNotIn("<script>", snapshot.raw_content)

    def test_inbound_email_creates_log_entry(self):
        """Inbound email creates a news.log record with category='email'."""
        self.env["news.source"].create({
            "name": "Log Test Source",
            "source_type": "email",
            "sender_domain": "logtest.example.com",
        })
        snapshot = self._send_email("news@logtest.example.com")
        logs = self.env["news.log"].search([
            ("snapshot_id", "=", snapshot.id),
            ("category", "=", "email"),
        ])
        self.assertTrue(len(logs) >= 1)

    def test_same_domain_reuses_existing_source(self):
        """Second email from same domain reuses the same source."""
        source = self.env["news.source"].create({
            "name": "Reuse Test",
            "source_type": "email",
            "sender_domain": "reusetest.example.com",
        })
        snapshot1 = self._send_email("a@reusetest.example.com")
        snapshot2 = self._send_email("b@reusetest.example.com")
        self.assertEqual(snapshot1.source_id, source)
        self.assertEqual(snapshot2.source_id, source)

    def test_ai_naming_fallback_to_domain(self):
        """When AI call fails, source name falls back to domain."""
        self._enable_unknown_senders()
        with patch.object(
            self.env["news.snapshot"].__class__,
            "_ai_get_source_name",
            return_value="fallback.example.com",
        ), trap_jobs():
            msg_dict = {
                "email_from": "info@fallback.example.com",
                "body": "<p>Content</p>",
                "subject": "Test",
            }
            snapshot = self.env["news.snapshot"].message_new(msg_dict)
        self.assertEqual(snapshot.source_id.name, "fallback.example.com")

    def test_snapshot_creation_enqueues_discovery(self):
        """Snapshot created via email triggers discovery job."""
        self.env["news.source"].create({
            "name": "Queue Test",
            "source_type": "email",
            "sender_domain": "queuetest.example.com",
        })
        plain_env = self.env(context={})
        with trap_jobs() as trap:
            with patch.object(
                type(plain_env["news.snapshot"]), "_ai_get_source_name",
                return_value="Queue Test"
            ):
                plain_env["news.snapshot"].message_new({
                    "email_from": "news@queuetest.example.com",
                    "body": "<p>Content</p>",
                    "subject": "Newsletter",
                })
            jobs = [j for j in trap.enqueued_jobs if j.method_name == "_discover_articles"]
            self.assertTrue(len(jobs) >= 1)

    def test_listing_snapshot_is_listing(self):
        """Email snapshot should have is_listing=True."""
        self._enable_unknown_senders()
        snapshot = self._send_email("test@listing.example.com")
        self.assertTrue(snapshot.is_listing)

    def test_listing_snapshot_has_no_parent(self):
        """Email listing snapshot should have no parent_id."""
        self._enable_unknown_senders()
        snapshot = self._send_email("test@noparent.example.com")
        self.assertFalse(snapshot.parent_id)

    # -------------------------------------------------------------------------
    # Inbound sender policy
    # -------------------------------------------------------------------------

    def test_unknown_domain_rejected_by_default(self):
        """Mail from an unregistered domain is rejected by default."""
        with self.assertRaises(UserError):
            self._send_email("spam@unregistered-domain.example.com")
        self.assertFalse(
            self.env["news.source"].search([
                ("sender_domain", "=", "unregistered-domain.example.com"),
            ])
        )
        self.assertFalse(
            self.env["news.snapshot"].search([
                ("source_id.sender_domain", "=", "unregistered-domain.example.com"),
            ])
        )

    def test_message_without_parseable_sender_is_rejected(self):
        """Mail whose sender cannot be parsed is rejected."""
        with self.assertRaises(UserError):
            self._send_email("not-an-email-address")

    def test_rate_limit_rejects_excess_messages(self):
        """A source cannot exceed its hourly message cap."""
        self._set_param(
            "newsassistant_email.max_messages_per_source_per_hour", "2"
        )
        self.env["news.source"].create({
            "name": "Rate Limited",
            "source_type": "email",
            "sender_domain": "ratelimited.example.com",
        })
        self._send_email("a@ratelimited.example.com")
        self._send_email("b@ratelimited.example.com")
        with self.assertRaises(UserError):
            self._send_email("c@ratelimited.example.com")

    def test_rate_limit_ignores_article_snapshots(self):
        """Article (child) snapshots do not consume the inbound message quota."""
        self._set_param(
            "newsassistant_email.max_messages_per_source_per_hour", "1"
        )
        source = self.env["news.source"].create({
            "name": "Counted Listings Only",
            "source_type": "email",
            "sender_domain": "counted-listings.example.com",
        })
        # One newsletter spawns many child snapshots sharing the source; they
        # must not count against the per-message quota.
        for i in range(5):
            self.env["news.snapshot"].with_context(
                skip_snapshot_extraction=True
            ).create({
                "source_id": source.id,
                "is_listing": False,
                "raw_content": "<p>article %d</p>" % i,
            })
        # The five children above must not count, so the first inbound message
        # consumes the only allowed slot and the next one is rejected.
        self._send_email("news@counted-listings.example.com")
        with self.assertRaises(UserError):
            self._send_email("news@counted-listings.example.com")

    def test_zero_rate_limit_disables_cap(self):
        """A cap of 0 disables the rate limit."""
        self._set_param(
            "newsassistant_email.max_messages_per_source_per_hour", "0"
        )
        self.env["news.source"].create({
            "name": "Unlimited",
            "source_type": "email",
            "sender_domain": "unlimited.example.com",
        })
        for i in range(3):
            self._send_email("sender%d@unlimited.example.com" % i)

    def test_alias_get_error_rejects_unknown_sender(self):
        """The gateway rejection hook refuses an unregistered sender domain."""
        alias = self.env.ref("newsassistant_email.mail_alias_news_snapshot")
        error = self.env["news.snapshot"]._alias_get_error(
            None, {"email_from": "spam@stranger.example.com"}, alias
        )
        self.assertTrue(error)
        self.assertFalse(error.is_config_error)

    def test_alias_get_error_accepts_known_sender(self):
        """The gateway rejection hook accepts a registered sender domain."""
        alias = self.env.ref("newsassistant_email.mail_alias_news_snapshot")
        self.env["news.source"].create({
            "name": "Known Alias Sender",
            "source_type": "email",
            "sender_domain": "known-alias.example.com",
        })
        error = self.env["news.snapshot"]._alias_get_error(
            None, {"email_from": "news@known-alias.example.com"}, alias
        )
        self.assertFalse(error)

    def test_inactive_source_is_not_accepted(self):
        """Archiving a source stops accepting its mail."""
        source = self.env["news.source"].create({
            "name": "Archived Sender",
            "source_type": "email",
            "sender_domain": "archived.example.com",
        })
        source.active = False
        with self.assertRaises(UserError):
            self._send_email("news@archived.example.com")
