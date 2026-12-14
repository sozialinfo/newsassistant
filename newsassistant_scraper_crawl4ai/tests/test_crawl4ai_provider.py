# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Tests for the crawl4ai scraping provider model."""
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCrawl4aiProvider(TransactionCase):
    """The crawl4ai provider must read its configuration from settings/env."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.env["news.scraper.provider.crawl4ai"]

    def test_provider_is_registered(self):
        """crawl4ai is advertised by the provider registry."""
        providers = self.env["news.scraper.provider"]._get_provider_models()
        self.assertIn("crawl4ai", providers)

    def test_fetch_page_uses_configured_url_and_token(self):
        """fetch_page forwards the configured URL and token to the utility."""
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param("newsassistant_scraper_crawl4ai.url", "http://example.test:9999")
        ICP.set_param("newsassistant_scraper_crawl4ai.api_token", "secret-token")

        with patch(
            "odoo.addons.newsassistant_scraper_crawl4ai.models."
            "news_scraper_provider_crawl4ai.fetch_page",
            return_value=("markdown", {}),
        ) as mock_fetch:
            self.provider.fetch_page("https://example.com/article/1")

        mock_fetch.assert_called_once_with(
            "https://example.com/article/1",
            crawl4ai_url="http://example.test:9999",
            crawl4ai_api_token="secret-token",
        )

    def test_fetch_page_falls_back_to_env_token(self):
        """An empty setting falls back to the CRAWL4AI_API_TOKEN env var."""
        self.env["ir.config_parameter"].sudo().set_param(
            "newsassistant_scraper_crawl4ai.api_token", ""
        )
        with patch.dict("os.environ", {"CRAWL4AI_API_TOKEN": "env-token"}):
            self.assertEqual(
                self.provider._get_crawl4ai_api_token(), "env-token"
            )


@tagged("post_install", "-at_install")
class TestCrawl4aiUninstallHook(TransactionCase):
    """The uninstall hook must not leave a dangling provider reference."""

    PARAM = "newsassistant_website.scraper_provider"

    def test_clears_when_it_is_the_active_provider(self):
        from odoo.addons.newsassistant_scraper_crawl4ai.hooks import uninstall_hook

        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(self.PARAM, "crawl4ai")
        uninstall_hook(self.env.cr, self.env.registry)
        self.assertFalse(ICP.get_param(self.PARAM))

    def test_keeps_a_different_provider(self):
        from odoo.addons.newsassistant_scraper_crawl4ai.hooks import uninstall_hook

        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(self.PARAM, "jina")
        uninstall_hook(self.env.cr, self.env.registry)
        self.assertEqual(ICP.get_param(self.PARAM), "jina")
