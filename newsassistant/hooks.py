# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def post_init_hook(cr, registry):
    """Set the default new article stage to 'New' on install."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    stage = env["news.article.stage"].search([("name", "=", "New")], limit=1)
    if stage:
        env["ir.config_parameter"].sudo().set_param(
            "newsassistant.new_article_stage_id", str(stage.id)
        )
        _logger.info(
            "newsassistant post_init_hook: default new article stage set to '%s' (id=%s)",
            stage.name, stage.id,
        )
    else:
        _logger.warning(
            "newsassistant post_init_hook: 'New' stage not found, default stage not set"
        )
