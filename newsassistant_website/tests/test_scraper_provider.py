# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Tests for the pluggable scraping provider interface."""
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestScraperProviderRegistry(TransactionCase):
    """The provider registry and settings dropdown are built from modules."""

    def test_provider_models_exclude_base(self):
        """The abstract base is never advertised as a provider."""
        providers = self.env["news.scraper.provider"]._get_provider_models()
        self.assertNotIn(None, providers)
        for code, model_name in providers.items():
            self.assertTrue(code)
            self.assertIn(model_name, self.env.registry)

    def test_selection_matches_registry(self):
        """The settings dropdown mirrors the installed providers."""
        provider_model = self.env["news.scraper.provider"]
        selection = dict(provider_model._selection_scraper_provider())
        self.assertEqual(set(selection), set(provider_model._get_provider_models()))

    def test_active_provider_unavailable_raises(self):
        """An unusable provider raises a clear UserError."""
        provider_model = self.env["news.scraper.provider"]
        with patch.object(
            type(provider_model), "_get_provider_models", return_value={}
        ):
            with self.assertRaises(UserError):
                provider_model._get_active_provider()

    def test_active_provider_resolves_configured_code(self):
        """The configured provider is resolved from the registry."""
        providers = self.env["news.scraper.provider"]._get_provider_models()
        code = next(iter(providers), None)
        if not code:
            self.skipTest("No scraping provider module installed")
        self.env["ir.config_parameter"].sudo().set_param(
            "newsassistant_website.scraper_provider", code
        )
        provider = self.env["news.scraper.provider"]._get_active_provider()
        self.assertEqual(provider._provider_code, code)

    def test_settings_get_values_falls_back_when_provider_missing(self):
        """A stored provider that is not installed is replaced in the settings."""
        self.env["ir.config_parameter"].sudo().set_param(
            "newsassistant_website.scraper_provider", "does-not-exist"
        )
        values = self.env["res.config.settings"].get_values()
        providers = self.env["news.scraper.provider"]._get_provider_models()
        if providers:
            self.assertIn(values["newsassistant_scraper_provider"], providers)
        else:
            self.assertFalse(values["newsassistant_scraper_provider"])


@tagged("post_install", "-at_install")
class TestFetchPageSsrf(TransactionCase):
    """news.source._fetch_page must reject unsafe targets before dispatching."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source = cls.env["news.source"].create({
            "name": "SSRF Test Source",
            "source_type": "website",
            "url": "https://example.com/news",
        })

    def test_fetch_page_rejects_private_url(self):
        with self.assertRaises(ValueError) as ctx:
            self.source._fetch_page("http://169.254.169.254/latest/meta-data/")
        self.assertIn("unsafe", str(ctx.exception).lower())

    def test_fetch_page_rejects_localhost(self):
        with self.assertRaises(ValueError):
            self.source._fetch_page("http://localhost:8069/web/database/manager")
