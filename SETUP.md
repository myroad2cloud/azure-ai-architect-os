# Setup (Windows, PowerShell 7, VS Code)

Synthetic data only. This guide gets you from a clean clone to a first bid on made-up files.

## 1. What you need

- Windows with PowerShell 7 and Git.
- Python 3.13.
- [Claude Code](https://claude.com/claude-code), if you want to use the slash commands. The Python verbs work without it.
- Optional, for checking Word and PowerPoint output: LibreOffice. Without it, some render checks are skipped.

## 2. Install

```powershell
git clone https://github.com/myroad2cloud/azure-ai-architect-os
cd azure-ai-architect-os
uv venv .venv --python 3.13
uv pip sync requirements.lock --require-hashes --python .venv\Scripts\python.exe
```

Use only `.venv`. The lock file carries hashes. Do not install anything else without a reason.

## 3. Put your files in `inputs/`

Copy your **synthetic** files into `inputs/rfp` and `inputs/supporting`. Git ignores everything in `inputs/` except its README.
Allowed types: txt, md, docx, pdf, xlsx, csv, pptx. Do not put real customer or personal material here.

To try it without your own files, the synthetic bundle is built by `engines/workbench/fixtures.py` (see `docs/workbench/README.md`).

## 4. Run the workflow

In Claude Code, open the repository folder and run the commands in order:

| Command | What it does |
|---|---|
| `/start` | Optional first run: made-up files through intake, estimate and export in a throwaway engagement `first-run` (about a minute) |
| `/setup` | Creates the folders and a local engagement; lists your files |
| `/intake` | Reads the files; lists suggested requirements, conflicts and open questions; you accept or reject each |
| `/estimate` | Runs the scheduler and pricing; reports the solver status honestly. Can take many minutes |
| `/export` | Saves a snapshot and builds the draft pack with release checks |
| `/review` | Shows the blockers and claim verdicts, with a second opinion from a fresh AI reviewer (advice only) |
| `/outcome` | Records the result of a bid against its snapshot |
| `/reset` | Clears `inputs/` or one engagement, after you type a confirmation phrase |

The same steps work without Claude Code:

```powershell
.venv\Scripts\python.exe -m engines.workbench setup --id my-bid
.venv\Scripts\python.exe -m engines.workbench intake --id my-bid
.venv\Scripts\python.exe -m engines.workbench estimate --id my-bid
.venv\Scripts\python.exe -m engines.workbench export --id my-bid
```

The design step (decisions, drivers, scope) is in the web app: `python -m engines.workbench serve` opens
`http://127.0.0.1:8780/`, local only. Do not run `python -m engines.workbench demo` in a working copy you care about: it
rewrites tracked files in `fixtures/workbench`.

## 5. Check your work

```powershell
pwsh scripts/validate.ps1
```

About 10 to 13 minutes. Run nothing else at the same time.

## 6. If something goes wrong

- "No engagement": run `/setup` first.
- `/start` says the engagement already exists: clear it with `/reset` (you type a phrase), then run `/start` again.
- "type .xyz is not supported": convert the file to one of the allowed types.
- The estimate says "no solution found within the limits": give it more time (`--time-limit 300`). Earlier results are kept.
- A scanned PDF is reported as needing OCR: there is no OCR. Use a text version.
- Start over: `/reset`.
