# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Image selection and validation utilities for website article header images."""
import logging
import re
from io import BytesIO
from urllib.parse import urljoin, urlparse

import requests

from .url_safety import is_safe_outbound_url

_logger = logging.getLogger(__name__)

MIN_IMAGE_WIDTH = 800
MIN_IMAGE_HEIGHT = 400
# Hard cap on either dimension; bounds memory use on pathological inputs
# (on top of Pillow's own decompression-bomb protection).
MAX_IMAGE_DIMENSION = 8000
SKIP_URL_PATTERNS = (".svg", "logo", "icon", "footer", "avatar", "sprite", "button")
ACCEPTED_IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
USER_AGENT = "NewsAssistant/1.0"


def _reencode_image(img):
    """Re-encode a validated Pillow image to a canonical, safe format.

    Returns a tuple ``(image_data, extension)``. This drops any payload appended
    after the image data (polyglots), embedded metadata/EXIF, and the original
    container, so the returned bytes are a plain JPEG (opaque images) or PNG
    (images with transparency).

    Returns:
        tuple: ``(bytes, ".jpg"|".png")``, or ``(None, None)`` on failure.
    """
    from PIL import Image
    try:
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            out = img.convert("RGBA")
            fmt, ext = "PNG", ".png"
            save_kwargs = {"optimize": True}
        else:
            out = img.convert("RGB")
            fmt, ext = "JPEG", ".jpg"
            save_kwargs = {"quality": 85, "optimize": True}
        buffer = BytesIO()
        out.save(buffer, format=fmt, **save_kwargs)
        return buffer.getvalue(), ext
    except Exception as e:  # pragma: no cover - defensive
        _logger.debug("Image re-encode failed: %s", e)
        return None, None


def _safe_image_filename(url, ext):
    """Derive a safe display filename (basename + canonical extension) from a URL."""
    path = urlparse(url).path
    base = path.rsplit("/", 1)[-1] or "header_image"
    root = base.rsplit(".", 1)[0] if "." in base else base
    root = re.sub(r"[^A-Za-z0-9._-]", "_", root).strip("._-") or "header_image"
    return f"{root[:100]}{ext}"


# Maximum number of redirects to follow when downloading an image. Each hop is
# re-validated against the SSRF guard.
MAX_REDIRECTS = 5
_REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})


def should_skip_image_url(url):
    """Check if an image URL should be skipped based on patterns.

    Skips likely non-content images like logos, icons, SVGs, etc.

    Args:
        url: The image URL to check.

    Returns:
        True if the URL should be skipped, False otherwise.
    """
    url_lower = url.lower()
    return any(pattern in url_lower for pattern in SKIP_URL_PATTERNS)


def validate_and_download_image(url, base_url=None, timeout=15, allow_private=False):
    """Download an image and validate it for use as a header image.

    Validates:
    - The URL is http(s) and resolves to a public address (SSRF protection),
      including every redirect hop.
    - Format: JPEG, PNG, or WebP
    - Dimensions: minimum 800x400 pixels
    - Orientation: landscape (width > height)

    Args:
        url: The image URL to download.
        base_url: Optional base URL for resolving relative URLs.
        timeout: Request timeout in seconds.
        allow_private: Allow downloading from private/internal addresses.

    Returns:
        Tuple of (image_data, filename) if valid, or (None, None) if invalid.
    """
    try:
        from PIL import Image
    except ImportError:
        _logger.warning("Pillow not available; skipping image validation")
        return None, None

    # Resolve relative URLs
    if base_url and not url.startswith("http"):
        url = urljoin(base_url, url)

    if not is_safe_outbound_url(url, allow_private=allow_private):
        _logger.warning("Image download blocked (unsafe URL): %s", url)
        return None, None

    try:
        headers = {"User-Agent": USER_AGENT}
        response = None
        current_url = url
        for _ in range(MAX_REDIRECTS + 1):
            if not is_safe_outbound_url(current_url, allow_private=allow_private):
                _logger.warning("Image download blocked (unsafe redirect): %s", current_url)
                return None, None
            response = requests.get(
                current_url,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
            )
            if response.status_code in _REDIRECT_CODES:
                location = response.headers.get("Location")
                if not location:
                    return None, None
                current_url = urljoin(current_url, location)
                continue
            break
        else:
            _logger.debug("Image download exceeded max redirects for %s", url)
            return None, None

        if response.status_code != 200:
            _logger.debug("Image fetch failed: HTTP %s for %s", response.status_code, url)
            return None, None

        content_type = response.headers.get("Content-Type", "").lower()
        if not any(t in content_type for t in ACCEPTED_IMAGE_TYPES):
            _logger.debug("Image rejected: unsupported format %s for %s", content_type, url)
            return None, None

        img = Image.open(BytesIO(response.content))
        width, height = img.size

        if width <= height:
            _logger.debug("Image rejected: not landscape (%dx%d) for %s", width, height, url)
            return None, None

        if width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT:
            _logger.debug("Image rejected: too small (%dx%d) for %s", width, height, url)
            return None, None

        if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
            _logger.debug(
                "Image rejected: dimensions too large (%dx%d) for %s", width, height, url
            )
            return None, None

        # Re-encode to a canonical format: strips appended payloads (polyglots),
        # metadata/EXIF and the original container, and makes the stored filename
        # and mimetype independent of the source page.
        image_data, ext = _reencode_image(img)
        if not image_data:
            _logger.debug("Image rejected: could not be normalised for %s", url)
            return None, None

        filename = _safe_image_filename(url, ext)

        _logger.debug("Image accepted: %dx%d from %s", width, height, url)
        return image_data, filename

    except requests.exceptions.Timeout:
        _logger.debug("Image fetch timeout for %s", url)
        return None, None
    except requests.exceptions.RequestException as e:
        _logger.debug("Image fetch error for %s: %s", url, e)
        return None, None
    except Exception as e:
        _logger.debug("Image validation error for %s: %s", url, e)
        return None, None


def select_header_image(images_dict, base_url=None, allow_private=False):
    """Select the first suitable header image from a dictionary of images.

    Args:
        images_dict: Dictionary of {label: url} from the scraping provider.
        base_url: Optional base URL for resolving relative URLs.
        allow_private: Allow downloading from private/internal addresses.

    Returns:
        Tuple of (image_data, filename) if found, or (None, None) if no suitable image.
    """
    if not images_dict:
        return None, None

    for label, url in images_dict.items():
        if not url:
            continue
        if should_skip_image_url(url):
            _logger.debug("Skipping image by URL pattern: %s", url[:80])
            continue
        image_data, filename = validate_and_download_image(
            url, base_url, allow_private=allow_private
        )
        if image_data:
            _logger.info("Selected header image: %s (%s)", filename, label)
            return image_data, filename

    _logger.debug("No suitable header image found in %d candidates", len(images_dict))
    return None, None
