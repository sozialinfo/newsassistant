# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Tests for the Jina Reader scraping provider model."""
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestJinaProvider(TransactionCase):
    """The Jina provider must read its configuration from settings/env."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.env["news.scraper.provider.jina"]

    def test_provider_is_registered(self):
        """Jina is advertised by the provider registry."""
        providers = self.env["news.scraper.provider"]._get_provider_models()
        self.assertIn("jina", providers)

    def test_fetch_page_uses_configured_settings(self):
        """fetch_page forwards the configured key and reader URL."""
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param("newsassistant_scraper_jina.api_key", "secret-key")
        ICP.set_param("newsassistant_scraper_jina.reader_url", "https://jina.example.test")

        with patch(
            "odoo.addons.newsassistant_scraper_jina.models."
            "news_scraper_provider_jina.fetch_page",
            return_value=("markdown", {}),
        ) as mock_fetch:
            self.provider.fetch_page("https://example.com/article/1")

        mock_fetch.assert_called_once_with(
            "https://example.com/article/1",
            api_key="secret-key",
            reader_url="https://jina.example.test",
        )

    def test_fetch_page_falls_back_to_env_key(self):
        """An empty setting falls back to the JINA_API_KEY env var."""
        with patch.dict("os.environ", {"JINA_API_KEY": "env-key"}):
            self.assertEqual(self.provider._get_jina_api_key(), "env-key")


@tagged("post_install", "-at_install")
class TestJinaUninstallHook(TransactionCase):
    """The uninstall hook must not leave a dangling provider reference."""

    PARAM = "newsassistant_website.scraper_provider"

    def test_clears_when_it_is_the_active_provider(self):
        from odoo.addons.newsassistant_scraper_jina.hooks import uninstall_hook

        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(self.PARAM, "jina")
        uninstall_hook(self.env.cr, self.env.registry)
        self.assertFalse(ICP.get_param(self.PARAM))

    def test_keeps_a_different_provider(self):
        from odoo.addons.newsassistant_scraper_jina.hooks import uninstall_hook

        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(self.PARAM, "crawl4ai")
        uninstall_hook(self.env.cr, self.env.registry)
        self.assertEqual(ICP.get_param(self.PARAM), "crawl4ai")
