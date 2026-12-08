# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Provider-agnostic helpers for the website scraping pipeline."""
from markupsafe import escape


def markdown_to_html(markdown_text):
    """Convert Markdown text to HTML.

    Uses the markdown library if available, falls back to basic conversion.

    Args:
        markdown_text: Markdown string to convert.

    Returns:
        HTML string.
    """
    if not markdown_text:
        return ""
    try:
        import markdown
        return markdown.markdown(
            markdown_text,
            extensions=["tables", "fenced_code"],
        )
    except ImportError:
        # Escape the input: this fallback builds HTML by string formatting, so
        # unescaped text would inject markup.
        paragraphs = markdown_text.split("\n\n")
        return "".join(f"<p>{escape(p.strip())}</p>" for p in paragraphs if p.strip())
