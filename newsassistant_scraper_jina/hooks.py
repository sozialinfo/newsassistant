# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Uninstall hook for the Jina Reader scraping provider."""

from odoo import SUPERUSER_ID, api

PROVIDER_CODE = "jina"
PROVIDER_PARAM = "newsassistant_website.scraper_provider"


def uninstall_hook(cr, registry):
    """Stop pointing at Jina once its module is removed.

    The "Scraping Provider" setting is a plain ``ir.config_parameter``, which a
    module uninstall does not touch. If it still names this provider, clear it
    so the active-provider fallback can resolve an installed provider instead
    of leaving a dangling reference. (Clearing removes the parameter, so the
    default is used again.)
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    ICP = env["ir.config_parameter"].sudo()
    if ICP.get_param(PROVIDER_PARAM) == PROVIDER_CODE:
        ICP.set_param(PROVIDER_PARAM, "")
