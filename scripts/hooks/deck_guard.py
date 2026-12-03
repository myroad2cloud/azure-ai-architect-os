"""Claude Code hooks for deck work. Reads the hook JSON on stdin; exit 2 blocks and sends stderr back to Claude.

post: after a command, run every deck check (layout, quality, reference style) on decks written in the last 10 minutes.
stop: before finishing, block if a recent deck has no render newer than it (render with scripts/render_deck.ps1).
Rendering existing is enforced here; actually looking at the renders is still the reviewer's duty.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RECENT = 600


def recent_decks() -> list[Path]:
    now = time.time()
    return [
        p
        for p in ROOT.glob("engagements/*/outputs/**/deck-*.pptx")
        if "earlier" not in p.parts and now - p.stat().st_mtime < RECENT
    ]


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    payload = json.loads(sys.stdin.read() or "{}")
    decks = recent_decks()
    if mode == "post":
        from engines.deck.checks import check_all

        problems = [f"{d.name}: {f}" for d in decks for f in check_all(d)]
        if problems:
            print(
                "Deck checks FAILED. Fix the builder, rebuild, then render and look:\n" + "\n".join(problems[:30]),
                file=sys.stderr,
            )
            return 2
    elif mode == "stop" and not payload.get("stop_hook_active"):
        for deck in decks:
            shots = list((deck.parent / "renders").glob(f"{deck.stem}-*.png"))
            if not shots or min(s.stat().st_mtime for s in shots) < deck.stat().st_mtime:
                print(
                    f"{deck.name} was built but not rendered. Run: pwsh scripts/render_deck.ps1 -Deck <path>, "
                    "look at the PNGs, and report anything wrong. LibreOffice is not PowerPoint.",
                    file=sys.stderr,
                )
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
