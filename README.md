# News Assistant

Automated news monitoring for Odoo, AI extraction, and content curation.

News Assistant monitors websites and email newsletters, uses AI to extract clean structured content,
and presents articles in a kanban board for triage. Optional extensions add AI-powered relevance
scoring, automatic blog publishing, and strategic intelligence briefs.

---

## Addons

| Addon | Description | Required? |
|---|---|---|
| `newsassistant` | Base: shared models, kanban UI, logging, security groups | Yes |
| `newsassistant_website` | Website scraping pipeline: AI article discovery + extraction | Optional |
| `newsassistant_scraper_crawl4ai` | Scraping provider: self-hosted crawl4ai server | Optional (default) |
| `newsassistant_scraper_jina` | Scraping provider: hosted Jina Reader (r.jina.ai) | Optional |
| `newsassistant_email` | Captures inbound email newsletters via mail alias | Optional |
| `newsassistant_blog` | AI triage (relevant/uncertain/discard) + blog publishing | Optional |
| `newsassistant_strategy` | Strategy Base: shared strategy model for strategy ecosystem | Optional |
| `newsassistant_strategy_digest` | Strategy labels, article evaluation, executive PDF briefs | Optional |
| `newsassistant_strategy_watch` | Strategy Watch: flag articles with strategic watch relevance | Optional |

Each addon has its own `README.md` with detailed field references, configuration tables, and
technical notes.

---

## Prerequisites

- **Docker** and **Docker Compose**
- **API keys** (see Environment below)

---

## Quick Start — Local Development

```bash
git clone --recurse-submodules https://github.com/sozialinfo/newsassistant
cd newsassistant
cp odoo.conf.example odoo.conf
cp .env.example .env
# Edit .env with your INFOMANIAK_AI_API_KEY (other defaults are fine for local dev)
docker compose up -d
# Initialize the database with all modules
docker compose run --rm odoo odoo -d newsassistant \
  -i newsassistant,newsassistant_website,newsassistant_scraper_crawl4ai,newsassistant_email,newsassistant_blog,newsassistant_strategy,newsassistant_strategy_digest,newsassistant_strategy_watch \
  --stop-after-init
docker compose restart odoo
```

> **Submodules:** the OCA `queue_job` addon is vendored as a git submodule under
> `oca/queue`. If you cloned without `--recurse-submodules`, run
> `git submodule update --init --recursive` before starting the stack.

After the container starts, Odoo is available at **http://localhost:8069**.

> **Note for the impatient:** The `-i` command above installs all addons. If you only want the base
> module, use `-i newsassistant,newsassistant_website` instead.

### Environment

```ini
# .env
INFOMANIAK_AI_API_KEY=your-infomaniak-key   # required — all AI calls (or set it in Settings → News Assistant → API Keys)
PIXABAY_API_KEY=your-pixabay-key            # optional — blog header images
CRAWL4AI_API_TOKEN=dev-token                # optional in dev — shared by Odoo and crawl4ai
JINA_API_KEY=your-jina-key                  # optional — only for the Jina Reader provider
```

| Variable | Required | Purpose |
|---|---|---|
| `INFOMANIAK_AI_API_KEY` | Yes¹ | AI extraction, triage, digest, strategy evaluation |
| `POSTGRES_PASSWORD` | Yes | Postgres connection (default: `odoo`) |
| `PIXABAY_API_KEY` | No | Fallback blog header images (also settable via Odoo Settings UI) |
| `CRAWL4AI_API_TOKEN` | No (dev) / Yes (prod) | Token for crawl4ai auth. Docker-compose gives both Odoo and crawl4ai the same value; Odoo also falls back to this env var when the token is not set in Settings. Set a secure value in production. |
| `JINA_API_KEY` | No | Jina Reader API key, used only when the **Jina Reader** scraping provider is selected (also settable via Odoo Settings UI). |

¹ Or set **Infomaniak AI API Key** under **Settings → News Assistant → API Keys**. Settings take precedence over the environment variable; the environment variable is the fallback.

---

## Production Deployment

Two patterns depending on whether you are setting up everything from scratch or adding
a scraping provider to an existing Odoo server.

### Pattern 1: Full stack (Odoo + crawl4ai together)

Run the full stack on a single host. Use a dedicated Postgres instance (container or managed).
Adapt `docker-compose.yml` as needed — typical adjustments:

- Use your own Postgres connection details (host, port, user, password).
- Pin specific image tags instead of `:latest`.
- Set `CRAWL4AI_API_TOKEN` to secure the crawl4ai endpoint.

### Pattern 2: crawl4ai as a standalone service

If you already have an Odoo server (or want to share one crawl4ai instance across multiple
services), deploy crawl4ai behind a reverse proxy with token authentication:

```yaml
# docker-compose.crawl4ai.yml
services:
  crawl4ai:
    image: unclecode/crawl4ai:latest
    container_name: crawl4ai
    shm_size: 1g
    restart: unless-stopped
    expose:
      - "11235"
    environment:
      - CRAWL4AI_API_TOKEN=${CRAWL4AI_API_TOKEN}
    networks:
      - crawl4ai-net

  caddy:
    image: caddy:latest
    container_name: caddy
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile
      - caddy_data:/data
    networks:
      - crawl4ai-net

volumes:
  caddy_data:

networks:
  crawl4ai-net:
```

Example `Caddyfile` — requires an `Authorization` header with the token:

```
crawl4ai.example.com {
    @health path /health
    handle @health {
        reverse_proxy crawl4ai:11235
    }
    @noauth not header Authorization *
    handle @noauth {
        respond 401
    }
    reverse_proxy crawl4ai:11235
}
```

The token is set via `CRAWL4AI_API_TOKEN`. Clients must send it as a Bearer token in the
`Authorization` header. In Odoo, install `newsassistant_scraper_crawl4ai`, select **crawl4ai**
as the *Scraping Provider* under **Settings → News Assistant → Scraping**, and set the endpoint
URL and token there, or directly in **Settings → Technical → System Parameters**:

| Key | Value |
|---|---|
| `newsassistant_scraper_crawl4ai.url` | `https://crawl4ai.example.com` |
| `newsassistant_scraper_crawl4ai.api_token` | `<your-token>` |

The scraper refuses to fetch URLs that resolve to private, loopback, link-local or
metadata addresses (SSRF protection). If you intentionally scrape intranet sources, set
`newsassistant_website.allow_private_urls` to `True`.

### Pattern 3: Behind a shared reverse proxy

The base `docker-compose.yml` is portable: it only creates its own
`newsassistant-net` and can run anywhere (including CI). If the deployment must
join a network owned by an external reverse proxy (e.g. a shared Caddy stack
that publishes `caddy.conf`), do **not** edit the base file — add a host-specific
overlay instead.

Copy the shipped template and adjust the network name:

```bash
cp docker-compose.override.example.yml docker-compose.override.yml
```

```yaml
# docker-compose.override.yml  (git-ignored)
services:
  odoo:
    networks:
      - proxy        # name of the external proxy network

networks:
  proxy:
    external: true
```

Compose merges `docker-compose.override.yml` automatically, so `docker compose up -d`
attaches Odoo to both `newsassistant-net` and `proxy` with no extra flags. Create the
external network once on the host (`docker network create proxy`) before starting the
stack. Deployments without this overlay are unaffected.

---

## Common Tasks

All commands use native Docker / Docker Compose — no `make` needed.

| Task | Command |
|---|---|
| Start services | `docker compose up -d` |
| Stop services | `docker compose down` |
| Restart Odoo | `docker compose restart odoo` |
| Follow Odoo logs | `docker compose logs -f odoo` |
| Open a shell | `docker compose exec odoo odoo shell -d newsassistant` |
| Init modules in a fresh DB | `docker compose run --rm odoo odoo -d newsassistant -i <modules> --stop-after-init` |
| Run all tests | `docker compose run --rm odoo odoo -d test_newsassistant_\`date +%s\` -i newsassistant,newsassistant_website,newsassistant_scraper_crawl4ai,newsassistant_scraper_jina,newsassistant_email,newsassistant_blog,newsassistant_strategy,newsassistant_strategy_digest,newsassistant_strategy_watch --test-enable --test-tags=/newsassistant,/newsassistant_website,/newsassistant_scraper_crawl4ai,/newsassistant_scraper_jina,/newsassistant_email,/newsassistant_blog,/newsassistant_strategy,/newsassistant_strategy_digest,/newsassistant_strategy_watch --workers=0 --stop-after-init` |
| Run single module tests | `docker compose run --rm odoo odoo -d test_newsassistant_\`date +%s\` -i <module> --test-enable --test-tags=/<module> --workers=0 --stop-after-init` |
| Export translations | `docker compose exec odoo odoo -d newsassistant --modules=<module> --i18n-export=/tmp/<module>.pot --stop-after-init` |
| Send test email | `python scripts/sendmail.py editor@skos.ch newsassistant` (the sender domain must be a registered email source, or enable *Accept Mail from Unknown Senders*) |

**Rebuild from scratch** (drop DB → init → start):

```bash
docker compose down
docker compose exec postgres psql -U odoo -d postgres -c 'DROP DATABASE IF EXISTS "newsassistant";'
docker compose run --rm odoo odoo -d newsassistant -i newsassistant,newsassistant_website,newsassistant_scraper_crawl4ai,newsassistant_email,newsassistant_blog,newsassistant_strategy,newsassistant_strategy_digest,newsassistant_strategy_watch --stop-after-init
docker compose up -d
```

---

## Upgrading after code changes

After any model, view, or data change, upgrade the affected module(s):

```bash
docker compose run --rm odoo odoo -u newsassistant -d newsassistant --stop-after-init

docker compose restart odoo
```

Replace `newsassistant` with the addon you changed (e.g. `newsassistant_blog`). Upgrading an
addon automatically upgrades its dependencies.

---

## Configuration

After a fresh install, most defaults work out of the box. The following require manual setup:

### Blog publishing (`newsassistant_blog`)

Go to **News Assistant → Configuration → Settings**:

| Setting | Description |
|---|---|
| Content Strategy | Prompt defining what is "relevant" vs. "uncertain" vs. "discard" |
| Teaser Prompt | Style and length instructions for AI-generated teasers |
| Target Blog | Odoo blog where curated articles are published |
| Pixabay API Key | Fallback image source when articles have no header image |
| Stage mappings | Which kanban stages map to Shortlist / Published / Discard |

### Email capture (`newsassistant_email`)

Go to **News Assistant → Configuration → Settings**:

| Setting | Description |
|---|---|
| Email Alias | Alias name for the inbound address (e.g. `newsassistant` → `newsassistant@yourdomain.com`) |
| Accept Mail from Unknown Senders | Off by default. When off, only senders whose domain matches a registered email source are processed; all other mail is bounced. |
| Max Messages per Source per Hour | Per-source inbound rate limit (default 30; `0` disables it). |

The alias requires a valid Odoo mail domain configured in Settings → Technical → Email → Outgoing.

The alias is a shared inbox that accepts mail from anyone, so ingestion is authorised in
code, not by the alias itself. By default you must **register each newsletter** as an email
source first — create a source under **News Assistant → Sources**, set **Type** to *E-Mail* and
fill in its **Sender Domain** (e.g. `skos.ch`). Mail from an unregistered domain is bounced.
Enable **Accept Mail from Unknown Senders** only if you deliberately want any sender to be able
to create a source and trigger AI extraction (this exposes the mailbox to spam and paid-API abuse).
The per-source rate limit bounds how much processing a sender — or a spoofed sender address — can
trigger per hour.

### Strategy digest (`newsassistant_strategy_digest`)

Go to **Strategy Digest → Configuration → Strategies**:

1. Create a strategy, upload PDF documents or add a description.
2. Click **Distill Prompt** to generate labels and an AI evaluation prompt.
3. Set the strategy state to **Active** — the hourly cron will then label new articles automatically.

### API Keys & Infomaniak AI Product ID

All provider credentials can be set in the Odoo UI under **Settings → News Assistant → API Keys**:
**Infomaniak AI API Key**, **Pixabay API Key**, **Jina API Key** and **crawl4ai API Token**
(the last two appear only when their scraping provider module is installed). Each setting takes
precedence over its environment variable (`INFOMANIAK_AI_API_KEY`, `PIXABAY_API_KEY`,
`JINA_API_KEY`, `CRAWL4AI_API_TOKEN`), which is used as a fallback when the setting is empty.

The Infomaniak AI product ID defaults to `103794`. Change it in **Settings → News Assistant →
AI Configuration** or at Settings → Technical → Parameters → System Parameters, key
`newsassistant.infomaniak_product_id`.

---

## Troubleshooting

### Jobs stuck in "enqueued" state

**Cause:** The queue runner is not starting.

**Fix:** Ensure `odoo.conf` has:
```ini
server_wide_modules = web,queue_job
workers = 2
```
Then `docker compose restart odoo`.

### Scraping cron not running

**Cause:** The scraping cron may be inactive after the initial install.

**Fix:** Activate it via **Settings → Technical → Scheduled Actions**, find
**"News Assistant: Scrape All Website Sources"** and check **Active**.
Or run from the CLI:
```bash
docker compose exec odoo odoo shell -d newsassistant --no-http \
  -c "env['ir.cron'].browse(19).write({'active': True})"
```

### crawl4ai jobs fail with "HTTP 401" or "crawl4ai connection refused"

**Cause (connection refused):** the `crawl4ai` container is not running. Its
`restart: unless-stopped` policy keeps it down after an explicit stop, so a
partial `docker compose up odoo` used to leave crawling broken. The source now
turns **Error** with `Fetch failed, retry scheduled: …` while the job retries.

**Fix:** start it (a full `docker compose up -d` now starts it too, thanks to the
`odoo` → `crawl4ai` dependency):
```bash
docker compose up -d crawl4ai
docker compose ps crawl4ai   # expect: Up ... (healthy)
```

**Cause (HTTP 401):** the crawl4ai container binds to loopback only when no
`CRAWL4AI_API_TOKEN` is set, making it unreachable from the Odoo container.

**Fix:** Ensure `CRAWL4AI_API_TOKEN` is set in `.env` and recreate the container:
```bash
docker compose up -d crawl4ai --force-recreate
```
Then restart Odoo so it picks up the token (Odoo reads it from the environment when the
Settings token is empty):
```bash
docker compose restart odoo
```

### "Infomaniak AI API key not configured"

**Cause:** Neither the **Infomaniak AI API Key** setting (Settings → News Assistant → API Keys)
nor the `INFOMANIAK_AI_API_KEY` environment variable is set.

**Fix:** Enter the key under **Settings → News Assistant → API Keys**, or add it to `.env`
and ensure `docker-compose.yml` passes it via `--env-file`. Verify with:
`docker compose exec odoo env | grep INFOMANIAK`

### Source shows "Error" after scraping

Open the source record and read the `error_message` field. Common causes:

| Error | Cause |
|---|---|
| HTTP 404 | Source URL has changed — update the URL |
| AI parse error | Page returned unexpected structure — check the log entries |
| Timeout | Website is slow or blocking — crawl4ai retry may help |

### Articles not appearing after scraping

1. Check the source's `last_scrape_date` — if not updated, Stage 1 failed (see log).
2. Check Settings → Technical → Queue → Jobs for failed Stage 2 jobs.
3. Check the article record's `state` field and `news.log` for error details.

### Articles not being digested / blog posts not created

1. Confirm **Content Strategy** and **Target Blog** are set in Blog Settings.
2. Check Settings → Technical → Queue → Jobs for failed digest jobs.
3. Check News Assistant → Logs, category "digest", for AI response details.

### Pixabay images not appearing on blog posts

1. Check that the Pixabay API key is set (Settings → News Assistant → API Keys, or the `PIXABAY_API_KEY` environment variable).
2. Check the article's `header_image` field — if it is populated, Pixabay is not used (article image takes priority).

---

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the
development setup, test and coding conventions, and
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for community expectations.

For security issues, **do not** open a public ticket — see [SECURITY.md](SECURITY.md).

---

## License

The project is licensed under **AGPL-3.0** (see [`LICENSE`](LICENSE)).
Following the [Odoo Community Association](https://odoo-community.org/) pattern,
individual addons declare **LGPL-3** in their `__manifest__.py`, and every
Python file carries a `# License LGPL-3.0 or later` header.