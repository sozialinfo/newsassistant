# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    newsassistant_new_article_stage_id = fields.Many2one(
        "news.article.stage",
        string="Default Stage for New Articles",
        config_parameter="newsassistant.new_article_stage_id",
        help="Stage assigned to newly created articles. Defaults to 'New' if not set.",
    )
    newsassistant_infomaniak_product_id = fields.Char(
        string="Infomaniak AI Product ID",
        config_parameter="newsassistant.infomaniak_product_id",
        help="Infomaniak AI product ID used for AI API calls. Default: 103794.",
    )
    newsassistant_infomaniak_ai_api_key = fields.Char(
        string="Infomaniak AI API Key",
        config_parameter="newsassistant.infomaniak_ai_api_key",
        help="Infomaniak AI Services API key used for all AI calls (article "
             "extraction, triage, digest, strategy evaluation). When left empty "
             "the INFOMANIAK_AI_API_KEY environment variable is used. Obtain at "
             "https://manager.infomaniak.com/v3/products/ai-services.",
    )
