# config

Reference data and definitions that the code reads. Synthetic data only.

| Folder | Holds |
|---|---|
| [registry/](registry/) | Sources, approved versions, role bands, assumptions, synthetic WBS and RL profile |
| [schemas/](schemas/) | JSON Schemas exported from the canonical model (`python -m engines.validation --export-schemas`) |
| [workflows/](workflows/) | Slash-command routing table (`routing.yaml`) |
| [packs/](packs/) | Versioned solution packs, copied into each engagement |

`registry/illustrative-assumptions.yaml` is made up. Never calculate with it unless its status is `confirmed`. Do not edit `schemas/` by hand.
