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
        default="dev-token",
        help="Bearer token for crawl4ai server authentication. "
             "Defaults to 'dev-token' in docker-compose. Set to empty for no auth.",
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
            default="dev-token",
        )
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
