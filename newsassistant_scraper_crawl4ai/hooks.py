# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Install/uninstall hooks for the crawl4ai scraping provider."""

from odoo import SUPERUSER_ID, api

PROVIDER_CODE = "crawl4ai"
PROVIDER_PARAM = "newsassistant_website.scraper_provider"


def post_init_hook(cr, registry):
    """Migrate legacy crawl4ai settings and select the provider by default.

    Before the scraping providers were split into their own modules, the
    crawl4ai URL and token lived under the ``newsassistant_website.*``
    namespace. Preserve those values on upgrade and make crawl4ai the default
    provider the first time this module is installed.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    ICP = env["ir.config_parameter"].sudo()

    legacy_url = ICP.get_param("newsassistant_website.crawl4ai_url")
    if legacy_url and not ICP.get_param("newsassistant_scraper_crawl4ai.url"):
        ICP.set_param("newsassistant_scraper_crawl4ai.url", legacy_url)

    legacy_token = ICP.get_param("newsassistant_website.crawl4ai_api_token")
    if legacy_token and not ICP.get_param("newsassistant_scraper_crawl4ai.api_token"):
        ICP.set_param("newsassistant_scraper_crawl4ai.api_token", legacy_token)

    if not ICP.get_param(PROVIDER_PARAM):
        ICP.set_param(PROVIDER_PARAM, PROVIDER_CODE)


def uninstall_hook(cr, registry):
    """Stop pointing at crawl4ai once its module is removed.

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
