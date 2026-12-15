# Contributing

Thanks for your interest in News Assistant! This project is an Odoo 16.0 addon
suite and follows the [Odoo Community Association (OCA)](https://odoo-community.org/)
conventions.

## Development setup

See the **Quick Start** section of [README.md](README.md). In short:

```bash
git clone --recurse-submodules https://github.com/sozialinfo/newsassistant
cd newsassistant
cp odoo.conf.example odoo.conf
cp .env.example .env        # fill in INFOMANIAK_AI_API_KEY if you need live AI calls
docker compose up -d
docker compose run --rm odoo odoo -d newsassistant \
  -i newsassistant,newsassistant_website,newsassistant_scraper_crawl4ai,newsassistant_email,newsassistant_blog,newsassistant_strategy,newsassistant_strategy_digest,newsassistant_strategy_watch \
  --stop-after-init
docker compose restart odoo
```

The OCA `queue_job` addon is a git submodule (`oca/queue`); if you cloned without
`--recurse-submodules`, run `git submodule update --init --recursive`.

## Running tests

```bash
docker compose run --rm odoo odoo \
  -d test_newsassistant_$(date +%s) \
  -i newsassistant,newsassistant_website,newsassistant_scraper_crawl4ai,newsassistant_scraper_jina,newsassistant_email,newsassistant_blog,newsassistant_strategy,newsassistant_strategy_digest,newsassistant_strategy_watch \
  --test-enable --workers=0 --stop-after-init
```

Tests mock the AI provider, so **no real API key is required**. `--workers=0`
avoids spurious failures in Odoo core HTTP tests.

## Coding standards

- Follow the OCA / Odoo 16 conventions for module structure, manifests, ORM
  usage, views, security and tests.
- Every Python file starts with the license header:
  ```python
  # Copyright <year> Verein sozialinfo.ch
  # License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)
  ```
- Keep one model class per file; see the addon `README.md` files for field
  references.

## Licensing

This repository is licensed under **AGPL-3.0** (see [LICENSE](LICENSE)).
Individual addons declare **LGPL-3**, following the OCA pattern. By contributing
you agree that your contributions are licensed under the same terms.

## Commits & pull requests

- Keep commits focused and describe the *why*, not just the *what*.
- Reference related issues in the PR description.
- Make sure the test suite passes and the addons still install.

## Reporting security issues

Please **do not** file public issues for vulnerabilities — see
[SECURITY.md](SECURITY.md).
