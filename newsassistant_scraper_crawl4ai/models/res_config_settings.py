# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Settings for the crawl4ai scraping provider."""
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    newsassistant_crawl4ai_url = fields.Char(
        string="crawl4ai Server URL",
        config_parameter="newsassistant_scraper_crawl4ai.url",
        default="http://crawl4ai:11235",
        help="URL of the self-hosted crawl4ai server. Default: http://crawl4ai:11235",
    )
    newsassistant_crawl4ai_api_token = fields.Char(
        string="crawl4ai API Token",
        config_parameter="newsassistant_scraper_crawl4ai.api_token",
        help="Bearer token for crawl4ai server authentication. When left empty "
             "the CRAWL4AI_API_TOKEN environment variable is used. Set the same "
             "value as the crawl4ai service in docker-compose.",
    )
