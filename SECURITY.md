# Security Policy

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report privately via GitHub's [private vulnerability reporting](../../security/advisories/new)
or email **security@sozialinfo.ch**. We aim to acknowledge reports within a few
working days.

Include, where possible:

- a description of the issue and its impact,
- steps to reproduce,
- affected version/commit,
- any suggested fix.

## Scope

News Assistant is an Odoo 18 addon system. Areas of interest include, but are not
limited to:

- credential/secret handling (`INFOMANIAK_AI_API_KEY`, Pixabay key, crawl4ai token),
- inbound email processing (`newsassistant_email`),
- outbound HTTP scraping and SSRF surface (`newsassistant_website`),
- publishing of AI-generated content and attachment/URL handling
  (`newsassistant_blog`),
- access rights and record rules,
- SQL / template injection.

## SSRF and DNS rebinding

Outbound scraping URLs are validated by `newsassistant_website` (`url_safety.py`):
only `http(s)` URLs resolving to public addresses are fetched, the guard fails
closed on unresolvable hosts, and image downloads re-validate every redirect
hop. Validation happens before the fetch, however, so a hostile hostname can
theoretically rebind its DNS between validation and fetch and reach internal
addresses from the Odoo or crawl4ai container. Complete mitigation is
infrastructure, not application code: restrict egress from the `odoo` and
`crawl4ai` containers at the Docker/firewall level so that even a rebinding
host cannot reach the internal network or cloud metadata endpoints. The
`newsassistant_website.allow_private_urls` parameter (News Assistant Admin
only) deliberately disables the guard for intranet-scraping deployments.

## Inbound email

The inbound alias (`newsassistant_email`) is a shared inbox: `mail.alias` has no
parent record, so Odoo cannot resolve the `followers` contact restriction for it
(`_alias_get_error` returns a configuration error and every message would be
bounced). The alias is configured as a catch-all and is therefore **not** an
access control. Authorisation happens in code
(`news.snapshot._alias_get_error` / `message_new`):

- By default only senders whose domain matches a registered, active
  `news.source` are processed; mail from any other domain is bounced before a
  record is created. Auto-creating sources from unknown domains is opt-in via
  the **Accept Mail from Unknown Senders** setting
  (`newsassistant_email.allow_new_sources`).
- Each source is rate limited
  (`newsassistant_email.max_messages_per_source_per_hour`, default 30) so a
  sender — or a spoofed sender address — cannot trigger unbounded AI
  processing. The cap counts **received messages** per source domain; the
  article snapshots a message spawns do not consume it.
- The stored body is capped (`MAX_INBOUND_BODY_LENGTH`) and sanitized.

If a deployment must accept mail from arbitrary senders, enable the setting and
keep the per-source rate limit low.

Two properties of this design are worth knowing:

- The quota is keyed on the **sender domain**, so a forged `From:` of a
  registered domain can spend that domain's hourly budget and deny *that
  source* for up to an hour. It cannot deny the site or escalate access.
- Rejected mail is bounced through Odoo's `mail.alias` bounce mechanism, which
  replies to the `From:` address — including forged ones. Rejections therefore
  produce some backscatter; that is standard alias behaviour and is bounded by
  the sender policy above.

## Secret handling

- Secrets are supplied through environment variables or Odoo system parameters
  and are never committed. `.env` is gitignored; `.env.example` documents the
  required variables with empty values.
- Provider credentials can be entered under **Settings → News Assistant → API
  Keys** (Infomaniak AI, Pixabay, Jina, crawl4ai). Values set there are stored
  as plaintext `ir.config_parameter` records and are readable by any user with
  access to system parameters; the form masks them (`password="True"`) and the
  whole News Assistant settings area is restricted to
  `newsassistant.newsassistant_group_admin`. A setting takes precedence over the
  matching environment variable, which is used as a fallback.
- If you believe a secret has been exposed, rotate it immediately at the provider
  and notify us.

## Supported versions

The `18.0` branch is the actively supported line. Security fixes are applied
there; backports to older tags are at our discretion.
