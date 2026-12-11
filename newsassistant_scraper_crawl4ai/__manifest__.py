# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

{
    "name": "News Assistant — Scraper: crawl4ai",
    "version": "18.0.1.1.0",
    "category": "Marketing",
    "summary": "crawl4ai scraping provider for News Assistant",
    "description": """
        Self-hosted crawl4ai scraping provider for News Assistant.

        Fetches web pages through a crawl4ai REST server (Chromium rendering)
        and returns clean Markdown content plus the images found on the page.
        Install this module and select "crawl4ai" as the scraping provider in
        the News Assistant settings.
    """,
    "author": "Verein sozialinfo.ch",
    "website": "https://sozialinfo.ch",
    "license": "LGPL-3",
    "depends": [
        "newsassistant_website",
    ],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "external_dependencies": {"python": ["requests"]},
}
