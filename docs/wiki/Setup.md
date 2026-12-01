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

To uninstall, delete the folder.
