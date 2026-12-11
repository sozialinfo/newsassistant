# News Assistant — Scraper: crawl4ai

Self-hosted [crawl4ai](https://github.com/unclecode/crawl4ai) scraping provider for
News Assistant.

This module registers crawl4ai as a **scraping provider** for
`newsassistant_website`. It renders pages with a headless Chromium instance and
returns clean Markdown plus the page's images.

## Installation

Install this module from **Apps**, or include it in your build:

```
-i newsassistant_website,newsassistant_scraper_crawl4ai
```

Then choose **crawl4ai** as the *Scraping Provider* under
**Settings → News Assistant → Scraping**.

## Configuration

| Setting | Description |
|---|---|
| crawl4ai Server URL | URL of the crawl4ai REST server. Default: `http://crawl4ai:11235` |
| crawl4ai API Token | Optional Bearer token, set under **Settings → News Assistant → API Keys**. When empty, the `CRAWL4AI_API_TOKEN` environment variable is used. |

The crawl4ai service is provided by the project's `docker-compose.yml`. The
same `CRAWL4AI_API_TOKEN` value must be shared by the Odoo and crawl4ai
containers.

## Error handling

| Condition | Behaviour |
|---|---|
| Server unreachable / timeout | `RetryableJobError` — retried with escalating delay |
| Non-200 response | `RetryableJobError` — retried with escalating delay |
| `success: false` or no results | `ValueError` — logged on the source, no retry |

The SSRF guard is applied by the core `newsassistant_website` module before the
provider is called, so every provider benefits from the same protection.

## License

LGPL-3
