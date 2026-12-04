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
- access rights and record rules,
- SQL / template injection.

## Secret handling

- Secrets are supplied through environment variables or Odoo system parameters
  and are never committed. `.env` is gitignored; `.env.example` documents the
  required variables with empty values.
- If you believe a secret has been exposed, rotate it immediately at the provider
  and notify us.

## Supported versions

The `main` branch is the actively supported line. Security fixes are applied
there; backports to older tags are at our discretion.
