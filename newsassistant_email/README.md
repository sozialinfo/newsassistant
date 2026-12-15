# News Assistant — Email

Inbound email / newsletter capture for News Assistant.

## Overview

This addon lets News Assistant receive email newsletters directly. Configure a mail alias
(e.g. `newsassistant@yourdomain.com`), register the senders you want to follow, and subscribe
the alias to their mailing lists. Each incoming email is sanitised, stored as a `news.snapshot`,
and queued for AI article extraction — exactly like website-scraped content, so articles from
newsletters appear in the same kanban board alongside website articles.

Requires `newsassistant` (base module).

## Features

- Configurable mail alias (e.g. `newsassistant@yourdomain.com`)
- **Sender allow-list**: by default only senders whose domain matches a registered, active
  `news.source` are processed; everything else is bounced before a record is created
- Optional auto-creation of a `news.source` from an unknown sender's domain, with AI-powered
  publication name lookup (off by default — see [Sender policy](#sender-policy))
- Per-source inbound rate limit so a sender cannot trigger unbounded AI processing
- HTML sanitisation of inbound emails (removes tracking pixels, scripts, hidden elements,
  `display:none` content)
- One listing `news.snapshot` created per received email, automatically queued for extraction
- Dedicated `root.email_extraction` queue job channel for priority processing

## Pipeline

```
Inbound email → Odoo mail router
    └─▶ _alias_get_error_message()          [sender policy: bounce unknown/over-quota senders]
    └─▶ news.snapshot.message_new()
            ├─▶ _email_rejection_reason()    [same gate, guards direct/RPC calls]
            ├─▶ _get_or_create_email_source()    [find the registered news.source by domain]
            │       └─▶ _ai_get_source_name()    [AI lookup, only when auto-creating]
            ├─▶ Sanitise email HTML
            ├─▶ Create news.snapshot (raw_content = sanitised HTML)
            └─▶ snapshot.with_delay()._discover_articles()   [email extraction queue job]
```

The extraction job sends the sanitised email HTML to the AI and creates `news.article` records,
which appear in the kanban board under the **New** stage.

## Configuration

### Mail alias

1. Go to **News Assistant → Configuration → Settings**.
2. Set **Email Alias** to the local part of the address you want to use
   (e.g. `newsassistant` for `newsassistant@yourdomain.com`).
3. Ensure Odoo's outgoing mail server has a valid domain configured
   (**Settings → Technical → Email → Outgoing Mail Servers**).

### Sender policy

The alias is a shared inbox with no parent record, so Odoo cannot resolve the `followers`
contact restriction for it; it is configured as a catch-all that accepts mail from anyone. The alias is
therefore **not** an access control — ingestion is authorised in code instead.

By default, a message is only processed when its sender's domain matches a registered, active
`news.source`. Register each newsletter you want to follow **before** subscribing the alias:

1. Go to **News Assistant → Sources** and create a source.
2. Set **Type** to *E-Mail* and fill in **Sender Domain** (e.g. `skos.ch`).
3. Keep the source **active**.

Mail from an unregistered domain is bounced, and archiving a source stops accepting its mail
again.

Two settings control the policy (**Settings → News Assistant → Email Capture**):

| Setting | Default | Description |
|---|---|---|
| Accept Mail from Unknown Senders | Off | Off: only registered senders are processed. On: any sender can create a source and trigger AI extraction. Enable only if you deliberately want to accept mail from arbitrary senders — it exposes the mailbox to spam, storage abuse and paid-API abuse. |
| Max Messages per Source per Hour | 30 | Per-source inbound rate limit, counted per received message. Bounds how much AI processing a sender (or a spoofed sender address) can trigger. Set to 0 to disable. |

### Verify the alias is working

Register a source for the sender's domain first, then send a test newsletter:

```bash
python scripts/sendmail.py editor@skos.ch newsassistant
```

This injects a realistic HTML newsletter from `editor@skos.ch` via XMLRPC and triggers the full
inbound pipeline. Check **News Assistant → Articles** after a few seconds. Sending from an
unregistered domain will be bounced unless **Accept Mail from Unknown Senders** is enabled.

### API key

This module uses the Infomaniak AI API key. Set it under **Settings → News Assistant → API Keys**
or via the `INFOMANIAK_AI_API_KEY` environment variable (the setting takes precedence). If neither
is set, AI-powered features (source name lookup, article extraction) will log an error and fall
back gracefully.

### Subscription

Subscribe the alias to any registered sender's newsletter or mailing list. New emails
are processed automatically — no further configuration needed per sender.

## Usage

### Monitor captured emails

Each received email becomes a `news.snapshot`. View snapshots from the source record's
**Snapshots** smart button, or browse all snapshots at
**News Assistant → Sources → [source record] → Snapshots**.

### Check for errors

If an email is not producing articles:

1. Go to **Settings → Technical → Queue → Jobs** and filter by channel `root.email_extraction`.
2. Open a failed job to see the error traceback.
3. Check **News Assistant → Logs** for the snapshot's extraction log and LLM response detail.

A rejected message never reaches the queue: the sender receives a bounce, and the reason is
logged as a warning on the `odoo.addons.newsassistant_email.models.news_snapshot_email` logger.

### Auto-created sender domains

With **Accept Mail from Unknown Senders** enabled, an email from a domain not yet in the
database makes this addon:

1. Create a new `news.source` of type `email` with the sender's domain.
2. Call the AI to look up the publication name from the domain (e.g. `skos.ch` → `SKOS`),
   unless `newsassistant_email.ai_source_naming` is disabled.
3. Use that name as the source's display name.

Review and rename auto-created sources at **News Assistant → Sources**.

## Error Handling

| Condition | Behaviour |
|---|---|
| Unregistered sender domain (default) | Message bounced; no source or snapshot is created |
| Unregistered sender domain, auto-create enabled | New `news.source` created via AI name lookup |
| Source over its hourly rate limit | Message bounced for up to an hour |
| Inactive/archived source | Message bounced |
| Malformed email HTML | Sanitiser strips invalid markup; extraction continues on remaining content |
| AI name lookup fails | Source created with domain as fallback name |
| Extraction job fails (transient) | `RetryableJobError` — retried with escalating delay |
| Duplicate email content | URL-based deduplication prevents duplicate articles |

## Security

The sender policy above is the access-control gate for the whole inbound pipeline. See
[`SECURITY.md`](../SECURITY.md) for the threat model, including the per-domain rate limit
(a forged `From:` can deny a single source for an hour) and the alias bounce backscatter.

| Group | Access |
|---|---|
| `newsassistant.newsassistant_group_user` | Read email-sourced snapshots and articles |
| `newsassistant.newsassistant_group_admin` | Full access |

No additional record rules beyond the base module.

## Dependencies

- `newsassistant` — base module (required)
- `mail` — Odoo mail system (required)
- `INFOMANIAK_AI_API_KEY` — environment variable (required, or set in Settings → News Assistant → API Keys)

## Testing

```bash
docker compose run --rm odoo odoo \
  -d test_newsassistant_$(date +%s) \
  -i newsassistant_email --test-enable --test-tags=/newsassistant_email \
  --workers=0 --stop-after-init
```

To test the end-to-end inbound flow manually, register a source for the sender's domain or
enable **Accept Mail from Unknown Senders**, then:

```bash
python scripts/sendmail.py editor@skos.ch newsassistant
```

## License

LGPL-3
