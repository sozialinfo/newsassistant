# News Assistant — Scraper: Jina Reader

Hosted [Jina Reader](https://jina.ai/reader/) scraping provider for News
Assistant.

This module registers Jina Reader as a **scraping provider** for
`newsassistant_website`. It fetches pages through `r.jina.ai`, which renders
JavaScript and returns clean Markdown plus the page's images.

## Installation

Install this module from **Apps**, then choose **Jina Reader** as the *Scraping
Provider* under **Settings → News Assistant → Scraping**.

## Configuration

| Setting | Description |
|---|---|
| Jina API Key | Jina Reader API key, set under **Settings → News Assistant → API Keys**. When empty, the `JINA_API_KEY` environment variable is used. A key is required. |
| Jina Reader URL | Base URL of the Jina Reader API. Leave empty for `https://r.jina.ai`. |

You can also provide the key through the environment:

```
JINA_API_KEY=your-jina-key
```

## Error handling

| Condition | Behaviour |
|---|---|
| Missing API key | `ValueError` — logged on the source, no retry |
| Timeout / connection error | `RetryableJobError` — retried with escalating delay |
| HTTP 408/429/5xx | `RetryableJobError` — retried with escalating delay |
| Other non-200 response | `ValueError` — logged on the source, no retry |

The SSRF guard is applied by the core `newsassistant_website` module before the
provider is called, so every provider benefits from the same protection.

## License

LGPL-3
