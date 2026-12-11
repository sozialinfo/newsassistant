# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Settings for the Jina Reader scraping provider."""
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    newsassistant_jina_api_key = fields.Char(
        string="Jina API Key",
        config_parameter="newsassistant_scraper_jina.api_key",
        groups="newsassistant.newsassistant_group_admin",
        password=True,
        help="Jina Reader API key (https://jina.ai/). When left empty the "
             "JINA_API_KEY environment variable is used. A key is required to "
             "fetch pages with the Jina provider.",
    )
    newsassistant_jina_reader_url = fields.Char(
        string="Jina Reader URL",
        config_parameter="newsassistant_scraper_jina.reader_url",
        help="Base URL of the Jina Reader API. Leave empty for the hosted "
             "service at https://r.jina.ai.",
    )
