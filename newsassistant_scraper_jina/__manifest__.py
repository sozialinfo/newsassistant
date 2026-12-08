# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

{
    "name": "News Assistant — Scraper: Jina Reader",
    "version": "18.0.1.0.0",
    "category": "Marketing",
    "summary": "Jina Reader scraping provider for News Assistant",
    "description": """
        Jina Reader (r.jina.ai) scraping provider for News Assistant.

        Fetches web pages through the hosted Jina Reader API, which renders
        JavaScript and returns clean Markdown content plus the images found on
        the page. Install this module, enter a Jina API key and select "Jina
        Reader" as the scraping provider in the News Assistant settings.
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
    "uninstall_hook": "uninstall_hook",
    "external_dependencies": {"python": ["requests"]},
}
