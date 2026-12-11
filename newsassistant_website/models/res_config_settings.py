# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Core News Assistant settings.

Scraping is pluggable: this module owns the provider selection and the
install toggles for the provider modules, while each provider contributes its
own configuration fields.
"""
from odoo import api, fields, models

# Keep in sync with newsassistant_website.models.scraper_provider.DEFAULT_PROVIDER.
DEFAULT_PROVIDER = "crawl4ai"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    newsassistant_scraper_provider = fields.Selection(
        selection="_selection_scraper_provider",
        string="Scraping Provider",
        config_parameter="newsassistant_website.scraper_provider",
        default=DEFAULT_PROVIDER,
        help="Provider used to fetch web pages. The options are contributed by "
             "the installed scraping provider modules (crawl4ai, Jina Reader, …).",
    )
    newsassistant_allow_private_urls = fields.Boolean(
        string="Allow Scraping Private Networks",
        config_parameter="newsassistant_website.allow_private_urls",
        default=False,
        groups="newsassistant.newsassistant_group_admin",
        help="⚠ Security-sensitive. Disabled by default: the scraper refuses "
             "to fetch URLs that resolve to private, loopback or link-local "
             "addresses (SSRF protection). Enabling this disables that guard "
             "cluster-wide and exposes the Odoo server and the internal Docker "
             "network to SSRF via attacker-influenced URLs. Enable only if you "
             "intentionally scrape intranet sources and the network is otherwise "
             "segmented.",
    )
    module_newsassistant_scraper_crawl4ai = fields.Boolean(
        string="crawl4ai Provider",
        help="Install the self-hosted crawl4ai scraping provider module.",
    )
    module_newsassistant_scraper_jina = fields.Boolean(
        string="Jina Reader Provider",
        help="Install the hosted Jina Reader scraping provider module.",
    )

    @api.model
    def _selection_scraper_provider(self):
        """Build the provider dropdown from the installed provider modules."""
        return self.env["news.scraper.provider"]._selection_scraper_provider()

    @api.model
    def get_values(self):
        res = super().get_values()
        # If the stored provider is no longer installed, show the effective
        # provider instead of leaving the dropdown blank. The active provider
        # resolution applies the same single-provider fallback.
        providers = self.env["news.scraper.provider"]._get_provider_models()
        if res.get("newsassistant_scraper_provider") not in providers:
            if DEFAULT_PROVIDER in providers:
                res["newsassistant_scraper_provider"] = DEFAULT_PROVIDER
            elif providers:
                res["newsassistant_scraper_provider"] = next(iter(sorted(providers)))
            else:
                res["newsassistant_scraper_provider"] = False
        return res
