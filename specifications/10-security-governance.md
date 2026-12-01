# 10 Security and governance

Controls and known gaps are in [SECURITY.md](../SECURITY.md).

## Approvals

Two separate things:

- **Technical authorisation** to change this project or run something. Recorded in `docs/approvals/`.
- **Business approval** of engagement content (requirements, architecture, delivery, security, commercial, legal, release). Recorded in the engagement's `approvals/`.

A record needs: ID, type, decision, approver, scope, timestamp, conditions and evidence. Business approvals also bind to a canonical version and its SHA-256, so any new version makes them stale. Only a human decision may be recorded. An approval for one scope never extends to another.

## Requires explicit authorisation

Third-party installers; global packages or settings; executable hooks; MCP connections; external models or data transfer; template purchases; remote Git changes; cloud deployment or `terraform apply`; publication; proposal release; commercial commitment; destructive or overwrite actions.

## Third-party components

Candidate, then reviewed at a commit, then approved, then pinned, then installed. The registry rejects "installed" without "approved". Approval of a version does not cover its next release.

## Conflict order

Platform and organisational security; approved requirements and staffing rules; engagement baseline; technical and commercial standards; workflow; specialist skill; style. Style tools must not remove essential detail.
