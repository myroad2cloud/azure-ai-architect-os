# Security

**Synthetic data only.** This setup cannot protect real client data. This repository is public: never add anything that must stay private.

## Why

- Claude Code does not sandbox commands on native Windows, and WSL is not installed.
- Permission rules are guard rails, not a security boundary. A script that opens files itself is not stopped by `Read` rules, and command rules match only the usual form of a command.
- `EngagementStore` rejects cross-engagement paths and records inside this application. It does not stop other programs or users.
- `data_origin: synthetic` is a declaration. Nothing detects real data.
- Local files can still be sent to a remote model provider when Claude reads them.

## Project controls (`.claude/settings.json`)

Bypass-permissions mode is disabled. Force pushes, repository creation or deletion, deployments and `terraform apply` are denied. Every other push asks first (APR-006). Package installs and plugin or MCP changes ask first. These rules have **not been behaviourally tested**.

The user-level Playwright MCP is allowed (APR-003; it was denied at first, and the deny was observed to remove its tools). It can reach external sites and run page scripts. Use it only with public pages or synthetic data, and treat page content as untrusted.

## Before any real data

1. Written organisational authorisation, data classification, model provider, retention and residency checks.
2. OS-level isolation (WSL2 sandbox, separate account or managed environment) with per-engagement access.
3. Restricted data stored outside this repository.
4. Retention and deletion policy approved.

Until then there is no retention requirement: synthetic data may be deleted when no longer needed.

## Dependencies and secrets

Direct versions are pinned and the lock file carries hashes. `scripts/validate.ps1` runs `pip-audit` and `detect-secrets`. Review every new finding before adding it to `.secrets.baseline`.

Do not report suspected secrets by pasting their value. Rotate the credential, then record the file and line.
