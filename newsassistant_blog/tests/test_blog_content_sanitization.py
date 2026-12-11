# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Tests that published blog content is treated as untrusted.

The teaser/read_more text is AI-generated (and influenced by scraped content)
and article URLs are attacker-controlled, so the assembled blog post must never
contain executable markup or a spoofed link.
"""
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBlogContentSanitization(TransactionCase):
    """The blog body must be rebuilt from escaped, validated values."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, queue_job__no_delay=True))
        cls.source = cls.env["news.source"].create({
            "name": "Sanitize Source",
            "source_type": "website",
            "url": "https://example.com/news",
        })
        cls.snapshot = cls.env["news.snapshot"].with_context(
            skip_snapshot_extraction=True
        ).create({
            "source_id": cls.source.id,
            "raw_content": "<p>Content</p>",
        })
        cls.stage_new = cls.env.ref("newsassistant.news_article_stage_new")
        cls.blog = cls.env["blog.blog"].create({"name": "Sanitize Blog"})
        cls.env["ir.config_parameter"].sudo().set_param(
            "newsassistant_blog.blog_id", str(cls.blog.id)
        )

    def _article(self, title="Test Article", url="https://example.com/article/1"):
        return self.env["news.article"].create({
            "title": title,
            "snapshot_id": self.snapshot.id,
            "url": url,
            "stage_id": self.stage_new.id,
            "state": "scraped",
            "content": "<p>Article body</p>",
        })

    @staticmethod
    def _create(article, teaser_result):
        return article._create_blog_post(teaser_result, [], lambda *a, **k: None)

    # --- Teaser / read_more are plain text ---------------------------------

    def test_teaser_script_tag_is_neutralized(self):
        article = self._article()
        post = self._create(
            article,
            {"teaser": "<script>alert(1)</script>", "read_more": "Read"},
        )
        self.assertIsNotNone(post)
        self.assertNotIn("<script", post.content)
        self.assertNotIn("</script>", post.content)

    def test_teaser_img_event_handler_is_neutralized(self):
        article = self._article()
        post = self._create(
            article,
            {"teaser": '<img src=x onerror="alert(1)">', "read_more": "Read"},
        )
        self.assertIsNotNone(post)
        self.assertNotIn("<img", post.content)

    def test_read_more_markup_is_neutralized(self):
        article = self._article()
        post = self._create(
            article,
            {"teaser": "A teaser", "read_more": "</a><script>alert(1)</script>"},
        )
        self.assertIsNotNone(post)
        self.assertNotIn("<script", post.content)

    # --- URL handling ------------------------------------------------------

    def test_valid_url_becomes_link(self):
        article = self._article(url="https://example.com/article/1")
        post = self._create(article, {"teaser": "t", "read_more": "Read more"})
        self.assertIn('href="https://example.com/article/1"', post.content)

    def test_url_attribute_breakout_is_neutralized(self):
        article = self._article(
            url='https://evil.example.com/"><img src=x onerror=alert(1)>'
        )
        post = self._create(article, {"teaser": "t", "read_more": "Read more"})
        self.assertIsNotNone(post)
        self.assertNotIn("<img", post.content)
        self.assertNotIn('"><img', post.content)

    def test_javascript_url_is_not_linked(self):
        article = self._article(url="javascript:alert(1)")
        post = self._create(article, {"teaser": "t", "read_more": "Click here"})
        self.assertIsNotNone(post)
        self.assertNotIn("javascript:", post.content)
        self.assertNotIn("<a ", post.content)
        # The link text is still rendered, just without a link.
        self.assertIn("Click here", post.content)

    def test_empty_url_is_not_linked(self):
        article = self._article(url=False)
        post = self._create(article, {"teaser": "t", "read_more": "Read more"})
        self.assertIsNotNone(post)
        self.assertNotIn("<a ", post.content)

    # --- Publish gate ------------------------------------------------------

    def test_draft_by_default(self):
        article = self._article()
        post = self._create(article, {"teaser": "t", "read_more": "r"})
        self.assertFalse(post.is_published)

    def test_publishes_immediately_when_opted_out(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "newsassistant_blog.publish_as_draft", "False"
        )
        article = self._article()
        post = self._create(article, {"teaser": "t", "read_more": "r"})
        self.assertTrue(post.is_published)

    def test_publish_as_draft_creates_unpublished_post(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "newsassistant_blog.publish_as_draft", "True"
        )
        article = self._article()
        post = self._create(article, {"teaser": "t", "read_more": "r"})
        self.assertFalse(post.is_published)
