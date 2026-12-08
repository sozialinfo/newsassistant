# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Pluggable scraping provider interface.

Website sources fetch pages through a *scraping provider*. This abstract model
defines the contract and resolves the provider selected in the settings.
Concrete providers (crawl4ai, Jina Reader, …) live in their own modules and
register themselves by extending this model with a ``_provider_code``.
"""
import logging

from odoo import _, api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

#: Provider used when the setting has not been changed. Kept in sync with the
#: ``newsassistant_scraper_provider`` field default in ``res.config.settings``.
DEFAULT_PROVIDER = "crawl4ai"
#: System parameter holding the active provider code.
PROVIDER_PARAM = "newsassistant_website.scraper_provider"


class NewsScraperProvider(models.AbstractModel):
    """Abstract base class for pluggable page-fetching providers."""

    _name = "news.scraper.provider"
    _description = "News Scraper Provider"

    #: Stable technical identifier stored in the settings.
    _provider_code = None
    #: Human-readable label shown in the settings dropdown.
    _provider_name = None

    @api.model
    def _get_provider_models(self):
        """Return the installed providers as ``{code: model_name}``.

        A provider is any concrete model that inherits this abstract model and
        defines a non-empty ``_provider_code``.
        """
        base = self.env.registry["news.scraper.provider"]
        providers = {}
        for name, model_class in self.env.registry.items():
            code = getattr(model_class, "_provider_code", None)
            if code and issubclass(model_class, base):
                providers[code] = name
        return providers

    @api.model
    def _selection_scraper_provider(self):
        """Selection options for the "Scraping Provider" setting."""
        return [
            (code, getattr(self.env[name], "_provider_name", None) or code)
            for code, name in sorted(self._get_provider_models().items())
        ]

    @api.model
    def _get_active_provider(self):
        """Return the provider recordset selected in the settings.

        When the configured provider is not installed but exactly one provider
        is, that provider is used instead — this keeps single-provider
        deployments working after a provider module is swapped out.

        Raises:
            UserError: when no usable provider is installed.
        """
        code = self.env["ir.config_parameter"].sudo().get_param(
            PROVIDER_PARAM, default=DEFAULT_PROVIDER
        )
        providers = self._get_provider_models()
        if code not in providers:
            if len(providers) == 1:
                code = next(iter(providers))
            else:
                raise UserError(_(
                    "The scraping provider “%(code)s” is not installed.\n\n"
                    "Install it or select an installed provider under "
                    "Settings → News Assistant → Scraping.",
                    code=code,
                ))
        return self.env[providers[code]]

    def fetch_page(self, url):
        """Fetch ``url`` and return ``(markdown_content, images_dict)``.

        Must be implemented by concrete providers. The URL is validated by the
        caller against the SSRF guard, so implementations only perform the
        request.

        Args:
            url: The URL to fetch.

        Returns:
            Tuple of (markdown content, ``{label: image_url}`` dict).

        Raises:
            ValueError: on permanent failures.
            RetryableJobError: on transient failures.
        """
        raise NotImplementedError(
            "Scraping providers must implement fetch_page()"
        )
