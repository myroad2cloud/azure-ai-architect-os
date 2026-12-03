# 09 Solution deck

Code: `engines/deck/`. `python -m engines.pipeline deck synthetic-demo` writes `deck-v<version>-<input hash>-<profile hash>.pptx` into `outputs/internal/` with an artifact record. It never overwrites. python-pptx 1.0.2 (approved, APR-011) writes the file; there is no template file and no macro.

## Content rule

Every figure comes from the stored estimate and the same role profile as the RL workbook, so the deck, the RL and the estimate workbook agree. Content the data cannot supply (customer responsibilities, architecture, traceability) is shown as not yet defined, never invented. Effort only: no rates, prices or margins. Each slide carries a source note naming the estimate, engagement and canonical version.

## Slides (27 for the demo)

Cover, overview, executive summary, starting point, scope to outcome, scope boundary, execution method, delivery plan, schedule rationale, resource loading (chart and period grid), staffing reconciliation, level and location mix, what-if cases, assumptions, decisions, appendices (work breakdown in two parts, estimate basis, staffing rules and checks, provenance). The look follows the owner's four named Microsoft partner reference decks (Segoe UI, navy 1F3353 and Microsoft blue 0078D4, icon tiles, cards, chevrons), recorded in `engines/deck/style_profile.json`. No logos are used.

## Checks

A test builds the deck from a fixture and compares text with the estimate. `engines/deck/checks.py` also rejects off-slide or overlapping shapes, text under the size floor, missing alt text, slides over 100 words (deck median over 60), low contrast, oversized free ovals, and colours or fonts outside the reference profile; `scripts/hooks/deck_guard.py` and `scripts/render_deck.ps1` run them after every deck edit. The workbench bid pack decks (`engines/workbench/bidpack_build.py`) reuse the same engine and checks. Rendering through LibreOffice and a visual check of every slide are done by hand for the demo. PowerPoint itself has not been used to open the file.

## Not covered

Customer branding, speaker notes beyond sources, animations, a customer export, and any content that needs requirement tracing or architecture records (release 0.3).
