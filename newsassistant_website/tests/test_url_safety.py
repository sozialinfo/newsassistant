# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Tests for the outbound URL safety (SSRF) guard."""
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged

from odoo.addons.newsassistant_website.models.url_safety import (
    is_safe_outbound_url,
)


@tagged("post_install", "-at_install")
class TestIsSafeOutboundUrl(TransactionCase):
    """Tests for is_safe_outbound_url()."""

    def test_rejects_public_non_http_schemes(self):
        self.assertFalse(is_safe_outbound_url("ftp://example.com/file"))
        self.assertFalse(is_safe_outbound_url("file:///etc/passwd"))
        self.assertFalse(is_safe_outbound_url("gopher://example.com"))
        self.assertFalse(is_safe_outbound_url(""))

    def test_rejects_loopback_and_private_literals(self):
        for url in (
            "http://127.0.0.1/",
            "http://localhost/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/",
            "http://192.168.1.1/",
            "http://172.16.0.1/",
            "http://[::1]/",
        ):
            with self.subTest(url=url):
                self.assertFalse(is_safe_outbound_url(url))

    def test_rejects_hostname_resolving_to_private_ip(self):
        with patch(
            "odoo.addons.newsassistant_website.models.url_safety.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("10.1.2.3", 0))],
        ):
            self.assertFalse(is_safe_outbound_url("http://internal.example.com/"))

    def test_allows_public_literal_ip(self):
        self.assertTrue(is_safe_outbound_url("https://93.184.216.34/article"))

    def test_allows_public_hostname(self):
        with patch(
            "odoo.addons.newsassistant_website.models.url_safety.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("93.184.216.34", 0))],
        ):
            self.assertTrue(is_safe_outbound_url("https://example.com/article"))

    def test_allow_private_escape_hatch(self):
        self.assertTrue(
            is_safe_outbound_url("http://10.0.0.5/", allow_private=True)
        )

    def test_unresolvable_host_is_blocked_by_guard(self):
        """A name that cannot be resolved cannot be validated: fail closed."""
        import socket

        with patch(
            "odoo.addons.newsassistant_website.models.url_safety.socket.getaddrinfo",
            side_effect=socket.gaierror,
        ):
            self.assertFalse(is_safe_outbound_url("http://does-not-exist.invalid/"))

    def test_resolver_oserror_is_blocked_by_guard(self):
        """Other resolver failures (network down, …) must also fail closed."""
        import socket

        with patch(
            "odoo.addons.newsassistant_website.models.url_safety.socket.getaddrinfo",
            side_effect=socket.herror,
        ):
            self.assertFalse(is_safe_outbound_url("http://example.com/"))
