# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""crawl4ai implementation of the News Assistant scraping provider."""
import os

from odoo import models

from .crawl4ai_utils import DEFAULT_CRAWL4AI_URL, fetch_page


class NewsScraperProviderCrawl4ai(models.AbstractModel):
    """Self-hosted crawl4ai scraping provider."""

    _name = "news.scraper.provider.crawl4ai"
    _inherit = "news.scraper.provider"
    _description = "crawl4ai Scraper Provider"

    _provider_code = "crawl4ai"
    _provider_name = "crawl4ai (self-hosted)"

    def _get_crawl4ai_url(self):
        """Configured crawl4ai server URL (falls back to the default)."""
        return self.env["ir.config_parameter"].sudo().get_param(
            "newsassistant_scraper_crawl4ai.url",
            default=DEFAULT_CRAWL4AI_URL,
        )

    def _get_crawl4ai_api_token(self):
        """Configured crawl4ai API token.

        Falls back to the ``CRAWL4AI_API_TOKEN`` environment variable (shared
        with the crawl4ai container by docker-compose). There is intentionally
        no hardcoded default secret.
        """
        token = self.env["ir.config_parameter"].sudo().get_param(
            "newsassistant_scraper_crawl4ai.api_token", default=""
        )
        if not token:
            token = os.environ.get("CRAWL4AI_API_TOKEN", "")
        return token

    def fetch_page(self, url):
        """Fetch ``url`` through the crawl4ai server."""
        return fetch_page(
            url,
            crawl4ai_url=self._get_crawl4ai_url(),
            crawl4ai_api_token=self._get_crawl4ai_api_token(),
        )
