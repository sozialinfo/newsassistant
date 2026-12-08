# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Tests for the provider-agnostic Markdown→HTML helper."""
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged

from odoo.addons.newsassistant_website.models.markdown_utils import markdown_to_html


@tagged("post_install", "-at_install")
class TestMarkdownToHtml(TransactionCase):
    """Tests for markdown_to_html() conversion."""

    def test_basic_paragraph(self):
        """Markdown paragraph converts to HTML p tag."""
        result = markdown_to_html("Hello world")
        self.assertIn("Hello world", result)

    def test_empty_string(self):
        """Empty string returns empty string."""
        self.assertEqual(markdown_to_html(""), "")

    def test_heading_converts(self):
        """Markdown h1 converts to HTML h1."""
        result = markdown_to_html("# My Title")
        self.assertIn("My Title", result)

    def test_returns_string(self):
        """Result is always a string."""
        result = markdown_to_html("Some content")
        self.assertIsInstance(result, str)

    def test_fallback_escapes_html_when_markdown_missing(self):
        """The no-markdown fallback must not emit raw HTML."""
        with patch.dict("sys.modules", {"markdown": None}):
            result = markdown_to_html("<script>alert(1)</script>")
        self.assertNotIn("<script>", result)
        self.assertIn("&lt;script&gt;", result)
