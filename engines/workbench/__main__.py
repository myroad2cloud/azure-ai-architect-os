"""Workbench command line.

    python -m engines.workbench serve [--port 8780]     start the local web application
    python -m engines.workbench demo [--id lz-migration-demo]   create a synthetic engagement and write the input bundle
    python -m engines.workbench hooks                   list the lifecycle hooks and whether they are built
    python -m engines.workbench status|setup|intake|estimate|export|outcome|reset   the verbs behind the slash commands
                                                        (see engines/workbench/cli.py and .claude/commands)

The existing estimate commands stay in `python -m engines.pipeline`.
"""

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from engines.workbench import cli, fixtures
from engines.workbench.server import App, make_server
from engines.workbench.service import Workbench, create_engagement
from engines.workbench.workspace import REPO_ROOT

BUNDLE = REPO_ROOT / "fixtures" / "workbench"


def main(argv: list[str] | None = None) -> int:
    first = (sys.argv[1:] if argv is None else argv)[:1]
    if first and first[0] in cli.VERBS:
        return cli.main(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("serve", "demo", "hooks"))
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--id", default="lz-migration-demo")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "demo":
        files = fixtures.build(BUNDLE)
        print(f"synthetic input bundle written to {BUNDLE}")
        for role, path in files.items():
            print(f"  {role:10} {path.name}")
        try:
            create_engagement(args.id, "Synthetic Azure landing zone and migration (demo)")
            print(f"created engagement {args.id}")
        except Exception as error:
            print(f"engagement {args.id} not created: {error}")
        return 0
    if args.command == "hooks":
        print(json.dumps(Workbench(args.id).hook_inventory(), indent=2))
        return 0
    app = App(port=args.port)
    server = make_server(app)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Azure Pre-Sales Workbench: {url}  (local only, synthetic data only; Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
    _ = Path
