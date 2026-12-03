# Setup

Tested on Windows 11 with PowerShell 7 and Python 3.13. Other platforms are untested, and installing from a completely clean machine has not been verified.

You need [Git](https://git-scm.com/), Python 3.13 and [uv](https://docs.astral.sh/uv/).

```powershell
git clone https://github.com/myroad2cloud/azure-ai-architect-os.git
cd azure-ai-architect-os
uv venv .venv --python 3.13
uv pip sync requirements.lock --require-hashes --python .venv\Scripts\python.exe
pwsh scripts/validate.ps1
```

The install downloads packages from PyPI. The last command runs lint, tests, workspace validation, a secret scan and a dependency audit.

## Troubleshooting

| Symptom | Action |
|---|---|
| `BLOCKED .venv is missing` | Run the two `uv` commands |
| A schema is reported out of date | Run `.venv\Scripts\python.exe -m engines.validation --export-schemas` and review the change |
| The dependency audit cannot connect | Use `-Offline`; the run is then reported as incomplete |

## Try the workbench

```powershell
.venv\Scripts\python.exe -m engines.workbench demo
.venv\Scripts\python.exe -m engines.workbench serve
```

Then open `http://127.0.0.1:8780/`. It runs only on your machine, with made-up data. Estimating inside it runs the same scheduler, so it takes minutes.

## Run the demo estimate

```powershell
.venv\Scripts\python.exe -m engines.pipeline estimate synthetic-demo
```

It can take about 30 minutes with all scenarios and writes an internal workbook to `engagements/synthetic-demo/outputs/internal/`. To calculate and check it with Microsoft Excel:

```powershell
$o = 'engagements/synthetic-demo/outputs/internal'
$name = 'estimate-v0002-xxxxxxxx'   # use the file name printed by the estimate
pwsh scripts/recalculate.ps1 $o/$name.xlsx $o/$name.calculated.xlsx
.venv\Scripts\python.exe -m engines.pipeline verify synthetic-demo $o/$name.calculated.xlsx
```

To change rates or margins, edit only the yellow cells on the Inputs sheet, save, run `engines.pipeline import synthetic-demo <file>`, then `estimate` again. An existing estimate is never overwritten; a changed version or input file gives a new file name.

To uninstall, delete the folder.
