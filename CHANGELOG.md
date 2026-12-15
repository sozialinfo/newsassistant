# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [16.0.1.0.0] - 2026-12-15

### Added

- **API Keys in Settings** (`newsassistant`): a consolidated **Settings → News
  Assistant → API Keys** block to configure provider credentials in the UI.
  - **Infomaniak AI API Key** (new) — previously environment-only; now settable
    in Settings as `newsassistant.infomaniak_ai_api_key`.
  - **Pixabay**, **Jina** and **crawl4ai** keys are gathered into the same block
    (contributed by their own addons when installed).
  - Settings take precedence over the matching environment variable
    (`INFOMANIAK_AI_API_KEY`, `PIXABAY_API_KEY`, `JINA_API_KEY`,
    `CRAWL4AI_API_TOKEN`), which is used as a fallback.
  - `newsassistant_blog`: the Pixabay API key now falls back to the
    `PIXABAY_API_KEY` environment variable (previously ignored).
- **Pluggable scraping providers**: website page fetching is now provider-based.
  `newsassistant_website` holds the pipeline and a `news.scraper.provider`
  interface; the transports live in their own modules:
  - `newsassistant_scraper_crawl4ai` — self-hosted crawl4ai server (default)
  - `newsassistant_scraper_jina` — hosted Jina Reader (`r.jina.ai`)
  Install a provider module and pick it under **Settings → News Assistant →
  Scraping**. The old `newsassistant_website.crawl4ai_*` parameters are
  migrated to the provider namespace on install.
- **Draft publishing gate** (`newsassistant_blog`): a new **Publish as Draft**
  setting creates blog posts as drafts (`is_published = False`) for review
  instead of publishing them immediately. Off by default (auto-publish).

### Security

- **Stored XSS (`newsassistant`)**: `news.snapshot.raw_content` holds untrusted
  captured HTML (inbound email / scraped pages) and was rendered with the HTML
  widget. It is now displayed as escaped text, and `sanitize_email_html()`
  additionally strips event handlers, dangerous URL schemes and active tags.
- **SSRF (`newsassistant_website`)**: outbound page and header-image fetches now
  reject URLs resolving to private, loopback, link-local or metadata addresses,
  including every redirect hop. Enabled per deployment with
  `newsassistant_website.allow_private_urls` when intranet scraping is intended.
- **Privilege escalation (`newsassistant_strategy`)**: the distill confirmation
  wizard no longer dispatches to arbitrary methods; `method_name` is validated
  against a whitelist.
- **Access control (`newsassistant_email`)**: users are no longer granted write
  access to `news.snapshot` (matching the base module's read-only intent).
- Inbound email bodies are capped in size and no longer trigger an external AI
  call per unknown sender domain by default (`newsassistant_email.ai_source_naming`).
- **Unauthenticated inbound email abuse (`newsassistant_email`)**: the mailbox
  alias is a shared inbox that accepts mail from anyone (Odoo 16 cannot resolve
  the `followers` restriction for an alias without a parent record), so
  ingestion is now authorised in code rather than by the alias. By default only
  senders whose domain matches a registered, active email source are processed;
  mail from any other domain is bounced before a source/snapshot is created or
  an AI job is enqueued. Auto-creating sources from unknown domains is now
  opt-in via **Accept Mail from Unknown Senders**
  (`newsassistant_email.allow_new_sources`), and every source is rate limited
  (`newsassistant_email.max_messages_per_source_per_hour`, default 30) so a
  sender — or a spoofed sender address — cannot trigger unbounded AI
  processing.
- **Stored XSS via published blog content (`newsassistant_blog`)**: the blog body
  is assembled from AI-generated teaser/read_more text and attacker-controlled
  article URLs, while `blog.post.content` is declared `sanitize=False` in Odoo
  (stored and rendered unescaped). The teaser and link text are now escaped as
  plain text, the source URL is only linked when it is an absolute `http(s)` URL,
  and the assembled HTML is passed through Odoo's `html_sanitize` as a backstop.
- **Image mimetype spoofing (`newsassistant_website`, `newsassistant_blog`)**:
  downloaded header images are re-encoded to a canonical JPEG/PNG and the
  attachment mimetype is derived from the image bytes, never the source-controlled
  filename, so an image URL ending in `.html` can no longer be served as
  `text/html`; oversized dimensions are rejected.

### Changed

- `newsassistant_website`: the crawl4ai token no longer has a hardcoded default;
  Odoo reads `CRAWL4AI_API_TOKEN` from the environment when the Settings value
  is empty. docker-compose binds Odoo to `127.0.0.1` and shares the token.
- CI pins `actions/checkout` to a commit SHA; `scripts/sendmail.py` reads
  credentials from the environment.
- CI bumped `actions/checkout` to v7.0.1 (Node.js 24), removing the Node.js 20
  deprecation warning.
- `docker-compose.yml` no longer references the external `opencode` proxy
  network, so the base file runs anywhere (including CI). The network is now
  attached through a host-specific `docker-compose.override.yml`; see
  `docker-compose.override.example.yml` and the README.
- Documentation aligned with the 16.0 line: `SECURITY.md` (scope and supported
  versions) and `CONTRIBUTING.md` no longer describe the project as an Odoo 18
  suite, and `SECURITY.md` records the per-domain rate limit's denial-of-one-
  source behaviour and the alias bounce backscatter.
- `newsassistant_email/README.md` rewritten for the sender policy: it documents
  registering sources, **Accept Mail from Unknown Senders**, the rate limit and
  the bounce-on-rejection behaviour instead of the old unconditional
  auto-creation.

### Fixed

- CI: `docker compose run` failed with `network opencode declared as external,
  but could not be found` because the base compose file joined a network that
  only exists on the production host. CI now uses a portable compose file.
- `newsassistant_website` + `docker-compose.yml`: website crawling no longer
  fails silently. `odoo` now declares `crawl4ai` in `depends_on` (with
  `required: false`), so `docker compose up odoo` also starts the scraper, and
  `crawl4ai` has a `/health` healthcheck. A transient fetch failure now marks
  the source as **Error** with its message and writes a warning `news.log`,
  instead of leaving the source looking healthy while the job retried. Because
  `queue_job` rolls back the job's own transaction on a `RetryableJobError` and
  forbids commits inside a job, the failure is persisted on a separate,
  immediately committed transaction.
- `newsassistant`: the `news.article` kanban card no longer renders broken and
  now opens the record on click (both Odoo 16 regressions). Odoo 16 lays
  `.o_kanban_record` out as a flex row and styles every direct child div as a
  full-width card face, so the `kanban-box` template's two top-level divs sat
  side by side and overflowed the column; the card is now wrapped in a single
  root div (Odoo 17+ stacks the children via CSS; 16 does not). The card also
  lacked `oe_kanban_global_click`, which Odoo 16 needs to open the form on a
  card click (Odoo 17+ defaults `can_open` to true).
- `newsassistant` settings: the **Settings → News Assistant** page rendered
  empty. The settings views of `newsassistant`, `newsassistant_website`,
  `newsassistant_blog`, `newsassistant_email`,
  `newsassistant_scraper_crawl4ai` and `newsassistant_scraper_jina` still used
  the Odoo 17 `<app>`/`<block>`/`<setting>` markup, which Odoo 16's settings
  renderer does not know: the app block was dropped from the compiled template,
  so none of the settings (API keys, scraping provider, blog target, stages,
  email alias, provider install toggles) could be reached from the UI. They are
  now written in the Odoo 16 `div.app_settings_block` / `<h2>` /
  `div.o_setting_box` markup, and the inter-view anchors follow
  (`//div[@data-key='newsassistant']`, `//div[@id='…']`).
- `newsassistant_email`: the snapshot form's chatter was missing. The view used
  the Odoo 18 `<chatter/>` element, which Odoo 16 ignores; it is replaced by the
  `div.oe_chatter` block holding the `mail.thread` fields.
- `newsassistant_strategy`: `test_distill_prompt_no_sisters_raises_user_error`
  failed in the standard full-stack test run. The test asserts the "no
  distillation target" `UserError`, but that run installs the sister modules
  (`strategy_digest`, `strategy_watch`), where distillation succeeds. It now
  skips when a sister module is installed.
- `newsassistant_strategy_digest`: the module had no `description` in its
  manifest, so Odoo fell back to parsing its Markdown `README.md` as
  reStructuredText for the Apps description, emitting 27 docutils errors. It now
  carries a manifest description like its sister modules and the README is no
  longer parsed.

## [16.0] - 2026-12-14

Backport of the addon suite to Odoo 16.0 — branch `16.0`.

### Changed

- Retargeted the stack to Odoo 16.0: `odoo:16.0` image, the OCA `queue_job`
  submodule on its `16.0` branch, and CI on the `16.0` branch.
- Converted the view XML to Odoo 16 syntax: `<list>` → `<tree>`, the `list`
  view type → `tree`, and inline `invisible`/`required` expressions →
  `attrs` domains.
- Adapted module hooks to the Odoo 16 `(cr, registry)` signature.
- Adapted the `queue_job` readers to 16.0, where `queue.job.records` is a text
  column rather than `jsonb`.
- Replaced the 18-only `self.env._()` translation call and restored the
  `order` argument of `_read_group_stage_ids`.
- Used the `kanban-box` kanban template name and set `numbercall=-1` on the
  crons (both still significant on 16).
- Ported the strategy-watch OWL field to 16's `BooleanFavoriteField`.

## [1.0.0] - 2026-12-04

First public release.

### Addons

- `newsassistant` — base: sources, snapshots, articles, kanban triage, unified logging, security groups.
- `newsassistant_website` — website scraping via a self-hosted crawl4ai server + AI extraction.
- `newsassistant_email` — inbound newsletter capture through an Odoo mail alias.
- `newsassistant_blog` — AI relevance triage and automatic blog publishing.
- `newsassistant_strategy` — shared strategy model and AI distillation mixin.
- `newsassistant_strategy_digest` — strategy labels, article evaluation, executive PDF briefs.
- `newsassistant_strategy_watch` — flag articles with strategic-watch relevance.

### Changed

- Packaging now uses the official `odoo:18.0` Docker image with the OCA
  `queue_job` addon vendored as an `oca/queue` git submodule; the custom
  `Dockerfile` was removed. Clone with `--recurse-submodules`.
- Dropped the unused `OCA/web` dependency.

### Fixed

- `newsassistant_website`: the `post_init_hook` is now reachable and uses the
  Odoo 17+ `env` signature, so the module installs on a fresh database.
- Base `news_snapshot._discover_articles()` no longer references methods from the
  optional website/email addons, so minimal installs work.
- `odoo.conf.example` no longer pins `db_*` values that broke the Docker quick
  start.
- Views expose the admin-only strategy reasoning fields to the matching group.
- Test suite is self-contained (no real API key required) and the strategy-watch
  distillation tests match the current wizard-based flow.

### Security

- Removed a leaked API key from the repository history; `.env` is gitignored and
  `.env.example` ships empty values.
