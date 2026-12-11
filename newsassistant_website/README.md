# News Assistant — Website

Website scraping extension for News Assistant.

## Overview

This addon adds website scraping to the News Assistant pipeline. It fetches listing pages daily,
uses AI to discover article URLs, then fetches each article page and stores the raw content as a
`news.snapshot` for extraction. It handles JavaScript-rendered pages, bot protection (Cloudflare),
PDFs, and validates header images automatically.

Page fetching is **pluggable**: this module contains the pipeline and a provider interface, while
the actual HTTP transport lives in a separate provider module. Install one (or both) and select it
in the settings:

| Provider module | Transport |
|---|---|
| `newsassistant_scraper_crawl4ai` | Self-hosted [crawl4ai](https://github.com/unclecode/crawl4ai) server (default) |
| `newsassistant_scraper_jina` | Hosted [Jina Reader](https://jina.ai/reader/) (`r.jina.ai`) |

Requires `newsassistant` (base module).

## Features

- AI-powered article URL discovery from listing pages
- Pluggable scraping providers (crawl4ai, Jina Reader) — each in its own module
- Header image selection with validation: landscape orientation (min 800×400 px), JPEG/PNG/WebP only; accepted images are re-encoded to a canonical format (stripping appended payloads and metadata) before storage
- Deduplication by normalized URL — known articles are never re-fetched
- Daily cron job for all active website sources
- Manual "Scrape Now" button on the source form view

## Pipeline

```
ir.cron (daily)
    └─▶ news.source._cron_scrape_all()
            └─▶ [per active website source]
                    └─▶ source.with_delay()._scrape_listing()        [Stage 1]
                            └─▶ [per new article URL]
                                    └─▶ source.with_delay()._fetch_and_create_snapshot()  [Stage 2]
                                            └─▶ snapshot.with_delay()._extract_articles_website()
```

**Stage 1 — Listing discovery**: Fetches the source listing page through the active scraping
provider, pre-cleans the content, and asks the AI to return a JSON array of `{title, url}` objects.
Known URLs are filtered out before Stage 2 jobs are queued.

**Stage 2 — Snapshot creation**: Fetches each article page through the active scraping provider.
The raw content is stored as a `news.snapshot`. A queue job on the base module then extracts the
structured article (`news.article`) from the snapshot.

Both stages call `news.source._fetch_page()`, which applies the SSRF guard and then dispatches to
the provider selected in the settings.

## Configuration

### Scraping provider

Go to **Settings → News Assistant → Scraping**. Install a provider module via its toggle, then
pick it under **Scraping Provider**. Every installed provider shows its own settings (crawl4ai
URL/token, Jina API key) whether or not it is the selected one.

If only one provider is installed it is selected automatically; uninstalling the selected provider
clears the setting instead of leaving a stale reference.

**Allow Scraping Private Networks** is off by default (SSRF protection).

### Environment variables

| Variable | Required | Description |
|---|---|---|
| `INFOMANIAK_AI_API_KEY` | Yes | Infomaniak AI key for URL discovery and extraction (or set it in Settings → News Assistant → API Keys) |
| `CRAWL4AI_API_TOKEN` | Provider-specific | Fallback token for the crawl4ai provider |
| `JINA_API_KEY` | Provider-specific | Fallback key for the Jina Reader provider |

### Adding website sources

1. Go to **News Assistant → Sources**.
2. Click **New**.
3. Set **Type** to `Website`.
4. Enter the **Name** and the **URL** of the listing/news page.
5. Leave **Active** enabled to include it in the daily scrape.

### Scraping schedule

The daily cron job is registered at installation. Adjust timing at
**Settings → Technical → Automation → Scheduled Actions** →
"News Assistant: Scrape All Website Sources".

## Usage

### Trigger a scrape manually

Open a source record and click **Scrape Now**. A queue job is enqueued immediately.
Monitor progress at **Settings → Technical → Queue → Jobs**.

### Monitor sources

**News Assistant → Sources** shows:

- Last scrape date per source
- Error state (`ok` / `error`) with error detail
- Snapshot and article counts

### Check for errors

If a source shows `error` state, open the source record and read the **Error Message** field.
For more detail, click the **Logs** smart button to see the full LLM request/response trace.

## Error Handling

| Condition | Behaviour |
|---|---|
| Provider server unreachable | `RetryableJobError` — retried up to 3 times with escalating delay |
| Non-200 response from provider | `RetryableJobError` — retried up to 3 times with escalating delay |
| Provider returns a permanent error | Error logged on source; no retry |
| Unsafe/private URL | Error logged on source; no retry (SSRF guard) |
| Provider not installed | `UserError` with a clear message when saving settings / scraping |
| PDF extraction failure | Error logged on snapshot; article marked as `error` |
| Header image fails validation | Image discarded silently; article saved without header image |
| AI returns no URLs | Empty result logged; no snapshots created for this run |
| Malformed AI JSON | Robust parser retries with relaxed parsing before failing |

## Security

| Group | Access |
|---|---|
| `newsassistant.newsassistant_group_user` | Trigger manual scrapes, view sources and articles |
| `newsassistant.newsassistant_group_admin` | Full access |

No additional models or access rules beyond the base module.

## Dependencies

- `newsassistant` — base module (required)
- `queue_job` — OCA background job processing
- At least one scraping provider module (e.g. `newsassistant_scraper_crawl4ai`)
- `INFOMANIAK_AI_API_KEY` — environment variable (required)

## Testing

```bash
docker compose run --rm odoo odoo \
    -d test_newsassistant_$(date +%s) \
    -i newsassistant_website,newsassistant_scraper_crawl4ai,newsassistant_scraper_jina \
    --test-enable \
    --test-tags=/newsassistant_website,/newsassistant_scraper_crawl4ai,/newsassistant_scraper_jina \
    --stop-after-init
```

## License

LGPL-3
