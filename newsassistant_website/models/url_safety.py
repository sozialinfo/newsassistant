# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Outbound URL safety checks used to mitigate SSRF.

Website scraping follows URLs that ultimately derive from untrusted input
(scraped pages and, via AI output, from arbitrary listing content). Before any
URL is fetched by the server (either directly or through the active scraping
provider) it must be validated: only ``http(s)`` URLs pointing at public
addresses are
allowed. This blocks reaching the internal Docker network, loopback, cloud
metadata endpoints (169.254.169.254) and similar targets.
"""
import ipaddress
import logging
import socket
from urllib.parse import urlparse

_logger = logging.getLogger(__name__)

_ALLOWED_SCHEMES = ("http", "https")

# Hostnames that resolve to the local machine without needing DNS.
_BLOCKED_HOSTNAMES = frozenset({
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
})


def _is_blocked_ip(ip):
    """Return True for any address that is not a routable public address."""
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def is_safe_outbound_url(url, allow_private=False):
    """Return whether ``url`` may be fetched from the server.

    Args:
        url: The URL to validate.
        allow_private: When True, only the scheme/host shape is validated and
            private addresses are permitted. Used as an escape hatch for
            deployments that intentionally scrape intranet sources.

    Returns:
        bool: True when the URL is safe to fetch.
    """
    if not url:
        return False

    try:
        parsed = urlparse(url)
    except ValueError:
        return False

    if parsed.scheme not in _ALLOWED_SCHEMES:
        return False

    host = parsed.hostname
    if not host:
        return False

    if allow_private:
        return True

    host = host.strip().rstrip(".").lower()
    if host in _BLOCKED_HOSTNAMES:
        _logger.warning("Blocked outbound URL to local hostname: %s", url)
        return False

    # Literal IP address (IPv4 or IPv6).
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            # Fail closed: an unresolvable (or transiently unresolvable) name
            # cannot be validated, so it must not be fetched. A scrape job
            # treats this as a permanent fetch error; the next cron run /
            # manual scrape retries it anyway.
            _logger.warning(
                "Blocked outbound URL to unresolvable host: %s", url
            )
            return False
        except OSError:
            # Other resolver failures (network down, …): fail closed as well.
            _logger.warning(
                "Blocked outbound URL after resolver failure: %s", url
            )
            return False
        addresses = []
        for info in infos:
            try:
                addresses.append(ipaddress.ip_address(info[4][0]))
            except ValueError:
                continue

    for ip in addresses:
        if _is_blocked_ip(ip):
            _logger.warning(
                "Blocked outbound URL to non-public address %s (%s)", host, url
            )
            return False

    return True
