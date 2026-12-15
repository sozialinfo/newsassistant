# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Settings extension for newsassistant_email: email alias configuration."""
from odoo import api, fields, models

from .news_snapshot_email import (
    ALLOW_NEW_SOURCES_PARAM,
    DEFAULT_MAX_MESSAGES_PER_SOURCE_PER_HOUR,
    MAX_PER_SOURCE_PER_HOUR_PARAM,
)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    newsassistant_email_alias_name = fields.Char(
        string="Email Alias",
        help="The alias name for inbound newsletters (e.g. 'newsassistant' → newsassistant@yourdomain.com)",
        config_parameter="newsassistant_email.alias_name",
    )
    newsassistant_email_allow_new_sources = fields.Boolean(
        string="Accept Mail from Unknown Senders",
        config_parameter=ALLOW_NEW_SOURCES_PARAM,
        default=False,
        help="Security-sensitive. When off (recommended), only senders whose "
             "domain matches a registered email source are processed; mail from "
             "any other domain is bounced. When on, any sender can create a new "
             "source and trigger AI extraction, which exposes the mailbox to "
             "spam, storage abuse and paid-API abuse.",
    )
    newsassistant_email_max_messages_per_source_per_hour = fields.Integer(
        string="Max Messages per Source per Hour",
        config_parameter=MAX_PER_SOURCE_PER_HOUR_PARAM,
        default=DEFAULT_MAX_MESSAGES_PER_SOURCE_PER_HOUR,
        help="Per-source inbound rate limit. Bounds how much AI processing a "
             "sender (or a spoofed sender address) can trigger per hour. "
             "Set to 0 to disable the limit.",
    )

    def set_values(self):
        super().set_values()
        alias_name = self.newsassistant_email_alias_name
        model = self.env["ir.model"]._get("news.snapshot")
        alias = self.env["mail.alias"].search(
            [("alias_model_id", "=", model.id)], limit=1
        )
        if alias and alias_name:
            alias.write({"alias_name": alias_name})

    @api.model
    def get_values(self):
        res = super().get_values()
        # Sync from the actual alias record if it exists
        model = self.env["ir.model"]._get("news.snapshot")
        if model:
            alias = self.env["mail.alias"].search(
                [("alias_model_id", "=", model.id)], limit=1
            )
            if alias and alias.alias_name:
                res["newsassistant_email_alias_name"] = alias.alias_name
        return res
