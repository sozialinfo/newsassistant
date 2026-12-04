# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
