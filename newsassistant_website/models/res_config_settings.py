# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    newsassistant_crawl4ai_url = fields.Char(
        string="crawl4ai Server URL",
        default="http://crawl4ai:11235",
        help="URL of the self-hosted crawl4ai server. Default: http://crawl4ai:11235",
    )
    newsassistant_crawl4ai_api_token = fields.Char(
        string="crawl4ai API Token",
        default="",
        help="Bearer token for crawl4ai server authentication. When left empty "
             "the CRAWL4AI_API_TOKEN environment variable is used. Set the same "
             "value as the crawl4ai service in docker-compose.",
    )
    newsassistant_allow_private_urls = fields.Boolean(
        string="Allow Scraping Private Networks",
        default=False,
        help="Disabled by default: the scraper refuses to fetch URLs that "
             "resolve to private, loopback or link-local addresses (SSRF "
             "protection). Enable only if you intentionally scrape intranet "
             "sources.",
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        ICP = self.env["ir.config_parameter"].sudo()
        res["newsassistant_crawl4ai_url"] = ICP.get_param(
            "newsassistant_website.crawl4ai_url",
            default="http://crawl4ai:11235",
        )
        res["newsassistant_crawl4ai_api_token"] = ICP.get_param(
            "newsassistant_website.crawl4ai_api_token",
            default="",
        )
        res["newsassistant_allow_private_urls"] = ICP.get_param(
            "newsassistant_website.allow_private_urls", default="False"
        ) in ("True", "true", "1")
        return res

    def set_values(self):
        super().set_values()
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(
            "newsassistant_website.crawl4ai_url",
            self.newsassistant_crawl4ai_url or "http://crawl4ai:11235",
        )
        ICP.set_param(
            "newsassistant_website.crawl4ai_api_token",
            self.newsassistant_crawl4ai_api_token or "",
        )
        ICP.set_param(
            "newsassistant_website.allow_private_urls",
            "True" if self.newsassistant_allow_private_urls else "False",
        )
