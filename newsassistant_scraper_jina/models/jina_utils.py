# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Jina Reader API utilities for website content fetching."""
import logging
import os

import requests

from odoo.addons.queue_job.exception import RetryableJobError

_logger = logging.getLogger(__name__)

HTTP_TIMEOUT = 30
MAX_CONTENT_LENGTH = 30000
TRANSIENT_HTTP_CODES = {408, 429, 500, 502, 503, 504}
DEFAULT_JINA_READER_URL = "https://r.jina.ai"


def fetch_page(url, api_key=None, reader_url=None):
    """Fetch a page using the Jina Reader API.

    Jina renders JavaScript and returns clean markdown content along with
    images found on the page. A Jina API key is required.

    The caller (``news.source._fetch_page``) validates the URL against the SSRF
    guard before dispatching here, so this function only performs the request.

    Args:
        url: The URL to fetch.
        api_key: Jina API key. Falls back to the ``JINA_API_KEY`` environment
            variable when not provided.
        reader_url: Optional Jina Reader base URL. Defaults to
            ``https://r.jina.ai``.

    Returns:
        Tuple of (content, images_dict):
            - content: Markdown content from the page (truncated to MAX_CONTENT_LENGTH)
            - images_dict: Dictionary of {label: image_url} for images on the page

    Raises:
        ValueError: If no API key is configured or on permanent API errors.
        RetryableJobError: On transient failures (timeout, 5xx, rate limit).
    """
    if not api_key:
        api_key = os.environ.get("JINA_API_KEY")
    if not api_key:
        raise ValueError(
            "Jina API key not configured. Set the Jina API Key in the News "
            "Assistant settings or the JINA_API_KEY environment variable."
        )

    reader_url = (reader_url or DEFAULT_JINA_READER_URL).rstrip("/")
    jina_url = f"{reader_url}/{url}"
    try:
        response = requests.get(
            jina_url,
            timeout=HTTP_TIMEOUT * 2,  # 60 seconds - Jina may take longer
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "X-With-Images-Summary": "all",
            },
        )
    except requests.exceptions.Timeout:
        raise RetryableJobError(
            f"Timeout fetching via Jina: {url}",
            seconds=300,
            ignore_retry=False,
        )
    except requests.exceptions.ConnectionError as e:
        raise RetryableJobError(
            f"Connection error fetching via Jina: {e}",
            seconds=300,
            ignore_retry=False,
        )

    if response.status_code in TRANSIENT_HTTP_CODES:
        raise RetryableJobError(
            f"Jina API returned {response.status_code}",
            seconds=300,
            ignore_retry=False,
        )

    if response.status_code != 200:
        raise ValueError(
            f"Jina API error {response.status_code}: {response.text[:200]}"
        )

    try:
        data = response.json()
        jina_data = data.get("data", {})
        content = jina_data.get("content", "") or ""
        images_dict = jina_data.get("images", {}) or {}
    except (ValueError, KeyError) as e:
        raise ValueError(f"Failed to parse Jina JSON response: {e}")

    if len(content) > MAX_CONTENT_LENGTH:
        content = content[:MAX_CONTENT_LENGTH]

    return content, images_dict
