# Known limitations (release 0.1, and 0.2 in progress)

- No sandbox or enforceable client separation. See [SECURITY.md](../SECURITY.md).
- Command and read permission rules are not behaviour-tested.
- The Playwright MCP is allowed in this project and is a route for network access (APR-003).
- No workflows, subagents, estimation, scheduler, commercials, Excel or document generation.
- The staffing validator does not check skills coverage, availability, named-person overlap, dependencies, change windows or minimum duration.
- It checks the form of an exception's approval ID, not that the approval exists.
- Repository audit was a static keyword scan of selected files. Not a code review; no transitive dependency scan; no third-party code run; Windows compatibility untested (so no compatibility matrix yet). Presentation and estimation terms were read only in part.
- Registry statements are a snapshot dated 2026-12-01.
- Approval records are plain files. Nothing authenticates the approver or prevents editing.
- Engagement versions are protected by hashes against accidental change, not against someone who can rewrite both file and manifest.
- Loading checks the current version and its evidence files only; it does not walk the parent hash chain of older versions.
- Storage assumes a local file system with hard-link support (NTFS here). Network and cloud-synced folders are untested.
- The junction escape test runs on Windows only. Concurrent writers are handled by exclusive file creation but not load-tested.
- Python is the Microsoft Store build; the virtual environment depends on it.
- Claude Code CLI is behind the latest release; no upgrade was authorised.
- Model token use and cost for this release are not measured.
