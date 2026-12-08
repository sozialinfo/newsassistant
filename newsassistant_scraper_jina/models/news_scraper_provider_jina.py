# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Jina Reader implementation of the News Assistant scraping provider."""
import os

from odoo import models

from .jina_utils import fetch_page


class NewsScraperProviderJina(models.AbstractModel):
    """Hosted Jina Reader scraping provider."""

    _name = "news.scraper.provider.jina"
    _inherit = "news.scraper.provider"
    _description = "Jina Reader Scraper Provider"

    _provider_code = "jina"
    _provider_name = "Jina Reader (r.jina.ai)"

    def _get_jina_api_key(self):
        """Configured Jina API key, falling back to the environment."""
        key = self.env["ir.config_parameter"].sudo().get_param(
            "newsassistant_scraper_jina.api_key", default=""
        )
        if not key:
            key = os.environ.get("JINA_API_KEY", "")
        return key

    def _get_jina_reader_url(self):
        """Configured Jina Reader base URL (falls back to r.jina.ai)."""
        return self.env["ir.config_parameter"].sudo().get_param(
            "newsassistant_scraper_jina.reader_url", default=""
        ) or None

    def fetch_page(self, url):
        """Fetch ``url`` through the Jina Reader API."""
        return fetch_page(
            url,
            api_key=self._get_jina_api_key(),
            reader_url=self._get_jina_reader_url(),
        )
