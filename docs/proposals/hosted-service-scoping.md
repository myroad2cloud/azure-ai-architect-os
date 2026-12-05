# Scoping: letting real users upload their own files

Status: a proposal for the owner. Nothing here is built, approved or started. Today the project is synthetic-data only (APR-001), local-only, single-user, and release 0.4 and later is not approved. Everything below needs the owner's decision first.

## 1. What "real users upload their own files" changes

| Today | What it would become |
|---|---|
| Synthetic data only. The canonical model rejects anything else. | Real customer RFPs, inventories and rate information. These are confidential and often under NDA. |
| One user, one PC, `127.0.0.1`. No identity. | Many users, each seeing only their own work. Needs sign-in. |
| "No enforced security boundary between engagements." | A hard boundary between users and teams, enforced by the server. |
| A person is trusted to click "attested". | Approvals tied to a verified identity. |
| Files read by rules in the same process as the app. | Untrusted files from outside, read in isolation. |
| The solver runs on your own CPU for minutes. | Queued background jobs that cost real compute. |

This is a change of product and of policy, not a feature. APR-001 would have to be replaced by a new approval record written by the owner. I must not write that approval.

## 2. Two ways to do it (recommended: do them in this order)

**Path A: ship the local app to users (smallest step, least risk).** Users install the workbench on their own PC and load their own files. The files never leave their machine, so there is no hosting, no custody of customer data and a much smaller legal exposure. Work: a packaged installer or a one-command setup, a clear "real data stays on this PC" mode replacing the synthetic-only guard, a user guide, upgrade and removal steps, and signed releases. The existing app already does intake, design, estimate, research, review and export.

**Path B: a hosted service (what "upload" usually means).** Users sign in on a website, upload files, and get results. The workbench becomes a multi-user cloud application.

Recommended Azure shape for Path B, as a starting design to confirm, not a decision:

| Need | Proposed building block |
|---|---|
| Web app and API | Azure Container Apps |
| Sign-in | Microsoft Entra ID (work accounts, optional guest access) |
| Uploads and outputs | Private Blob Storage, one container or prefix per tenant, no public access, encryption at rest |
| Engagement records | Keep the immutable hash-chained store, backed by Blob or a database per tenant |
| Solver and file reading | Queue plus isolated worker jobs (Container Apps jobs), with time and memory limits |
| Upload safety | Size limits, file type allowlist (already `txt md docx pdf xlsx csv pptx`), malware scanning (Defender for Storage), zip-bomb and macro checks |
| Secrets | Key Vault. No keys in code or config files |
| Monitoring | Application Insights with no file content in logs |
| Network | Private endpoints where the plan allows, a region chosen with the customer (data residency) |

## 3. What must change in the code (Path B)

1. **Data policy.** Replace the "synthetic only" guard with a data-classification setting per engagement. Keep synthetic mode for demos and tests.
2. **Tenancy.** Every storage path, query and download checks the signed-in user and tenant on the server. The current "no boundary between engagements" must be removed, and tested with cross-user attempts.
3. **Identity for approvals.** Today a client can send `attested: true`. With real users, approvals and review records must bind to the signed-in person, and the AI must still never create one.
4. **Hardened intake.** Read uploads in an isolated worker with no network, strict time and memory limits, and delete temporary files. Keep the existing rule that instructions inside documents are ignored.
5. **Background jobs.** Estimate and scenario runs become queued jobs with progress, cancel and quotas per user.
6. **Retention and deletion.** A user can export and delete their engagement. Retention periods are defined. Audit records keep metadata, not content.
7. **Learn research.** The current lookups use public terms only. For real customer text, the sanitiser must be proven to strip customer names and figures before any outside query, or the feature stays off.
8. **Public-site boundary.** The static site stays static and public. The hosted app lives on its own address and never reuses the site's data files.
9. **Tests.** Isolation tests, upload abuse tests, load and cost tests, backup and restore, and an external security review before the first outside user.

## 4. Decisions the owner must make first

| # | Decision | Why it matters | My recommendation |
|---|---|---|---|
| 1 | Who are the users: you only, your colleagues, or outside customers? | Sets security, support and legal scope | Start with a small named pilot group |
| 2 | Is the data real customer or employer data? | NDAs, employer policy, GDPR roles (controller or processor), liability | **Check first** that your employer or the customers' contracts allow it. The site says the project is personal and not affiliated with any employer |
| 3 | Path A, Path B, or A then B | Cost, risk and time | A first, then a limited B pilot |
| 4 | Where is it hosted, and who pays | New hosted services are not approved today | A separate budgeted Azure subscription, in a region matching the users' data residency |
| 5 | Sign-in method | Entra ID work accounts are the simplest and most trusted | Entra ID, no self-made passwords |
| 6 | May any model read customer text? | Sending text to an AI model is third-party processing | No. Keep rules-only extraction. If a model is added later, use one inside the same Azure tenant |
| 7 | Licence and terms | No licence is chosen, so nobody else may legally use the code | Pick a licence and write terms of use and a privacy notice before outside users |
| 8 | Support and liability | Who answers a data incident | Name an owner and write an incident plan |

## 5. Suggested stages (rough sizes are my judgment, not measured)

| Stage | Content | Size |
|---|---|---|
| 0. Decide | Answer section 4, write the new approval record (owner only), check employer and NDA position | Days, mostly the owner's time |
| 1. Path A | Packaging, real-data mode, user guide, release process | Small to medium |
| 2. Hosted foundation | Infrastructure as code, sign-in, tenancy, storage, CI deployment, monitoring | Medium to large |
| 3. Hosted workbench | Move intake, design, estimate, export onto jobs and tenant storage, isolated file reading | Large |
| 4. Hardening | Security review, penetration test, load and cost test, backup and restore, privacy notice | Medium |
| 5. Pilot | A few named users, support, feedback, then decide on more | Ongoing |

Cost drivers to estimate before stage 2: solver compute per run, storage and egress, Defender and monitoring, and the support time. I have not estimated money, because there are no volumes yet.

## 6. What this would not include

No payments, no public self-signup, no marketplace, no AI model reading customer text, no sharing between tenants, and no change to the rule that AI review is not approval.

## 7. Approvals needed (each separate, in writing in the chat)

1. Replace the synthetic-only policy (a new approval record, written by the owner).
2. New hosted services and spend.
3. External data transfer, and any model connection.
4. Remote Git changes, deployment and publication for each stage.
