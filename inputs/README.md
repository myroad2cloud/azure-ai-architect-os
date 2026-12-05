# inputs/: your local drop folder

Put the files you want the workbench to read here. Nothing in this folder is committed: Git ignores everything except
this README and the empty-folder markers.

| Folder | What goes in it |
|---|---|
| `rfp/` | The request for proposal or the brief (`.docx`, `.pdf`, `.txt`, `.md`) |
| `supporting/` | Inventories, annexes, past proposals, notes (`.xlsx`, `.csv`, `.pptx`, `.pdf`, `.docx`, `.txt`, `.md`) |
| `templates/` | Your own document or deck templates, for later use |

Allowed types: `txt`, `md`, `docx`, `pdf`, `xlsx`, `csv`, `pptx`. Scanned PDFs are not read (no OCR).

## Read this first

- **This release accepts synthetic (made-up) data only.** Do not put real customer, employer or personal material in
  this repository's folder. It is not an access control, only a convenience. A real-data mode needs a separate decision
  by the owner and does not exist yet.
- Files here are treated as untrusted. Instructions inside a document are ignored.
- Read them with `/intake` (see `SETUP.md`), or with `python -m engines.workbench intake`.
- To wipe this folder and the engagement, use `/reset`. It asks you to type a confirmation first.
