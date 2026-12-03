"""Local web application: one engagement workspace in the browser. Standard library only.

Binds to 127.0.0.1. Every API call needs the per-run token, the Host header must be the loopback address, and a
browser Origin must match it, which also blocks DNS rebinding and cross-site requests. This is a control for a single
local user; it is not multi-user access control (see SECURITY.md).
"""

import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from engines.workbench import pack as packs
from engines.workbench import review
from engines.workbench.estimate import precheck
from engines.workbench.export import OUTPUTS
from engines.workbench.hooks import HookBlocked
from engines.workbench.service import Workbench, create_engagement
from engines.workbench.workspace import REPO_ROOT

STATIC = Path(__file__).with_name("static")
MAX_BODY = 25 * 1024 * 1024
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
CONTENT = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}
ENGAGEMENT = r"([a-z0-9][a-z0-9-]{2,63})"


class _Binary:
    """A file download: the handler returns the bytes and the name, the server sets the headers."""

    def __init__(self, name: str, content: bytes) -> None:
        self.name, self.content = name, content


DOWNLOAD_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".svg": "image/svg+xml",
    ".zip": "application/zip",
    ".json": "application/json",
    ".md": "text/markdown; charset=utf-8",
    ".yaml": "text/yaml; charset=utf-8",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


class App:
    def __init__(self, repo_root: Path = REPO_ROOT, token: str | None = None, port: int = 8780) -> None:
        self.repo_root, self.port = Path(repo_root), port
        self.token = token or secrets.token_urlsafe(24)
        self._benches: dict[str, Workbench] = {}
        self._lock = threading.Lock()
        self.routes = self._routes()

    # ----- helpers -----
    def bench(self, engagement_id: str) -> Workbench:
        with self._lock:
            if engagement_id not in self._benches:
                if not (
                    self.repo_root / "engagements" / engagement_id / "workspace" / "snapshot" / "snapshot.json"
                ).is_file():
                    raise ApiError(404, "no workbench engagement with that id")
                self._benches[engagement_id] = Workbench(engagement_id, self.repo_root)
            return self._benches[engagement_id]

    def engagements(self) -> list[dict]:
        root = self.repo_root / "engagements"
        out = []
        for folder in sorted(root.iterdir()) if root.is_dir() else []:
            if (folder / "workspace" / "snapshot" / "snapshot.json").is_file():
                out.append({"id": folder.name})
        return out

    def _routes(self):
        e = f"/api/e/{ENGAGEMENT}"
        r = []

        def add(method, pattern, fn):
            r.append((method, re.compile(f"^{pattern}$"), fn))

        add("GET", "/api/engagements", lambda b, q, body, h: {"engagements": self.engagements()})
        add("POST", "/api/engagements", self._create)
        add("GET", f"{e}/home", lambda b, q, body, h: self.bench(b[0]).home())
        add("GET", f"{e}/hooks", lambda b, q, body, h: {"hooks": self.bench(b[0]).hook_inventory()})
        add("GET", f"{e}/intake", lambda b, q, body, h: self.bench(b[0]).intake.view())
        add("POST", f"{e}/chat", self._chat)
        add("POST", f"{e}/upload", self._upload)
        add("POST", f"{e}/candidates/(CAN-[0-9]+)", self._review)
        add("POST", f"{e}/questions/(DP-[0-9]+)", self._answer)
        add("POST", f"{e}/commit", lambda b, q, body, h: self.bench(b[0]).intake.commit_accepted())
        add("GET", f"{e}/design", lambda b, q, body, h: self.bench(b[0]).design.view())
        add("POST", f"{e}/drivers", self._driver)
        add("POST", f"{e}/decisions", self._decide)
        add(
            "POST",
            f"{e}/decisions/(DEC-[0-9]+)/accept",
            lambda b, q, body, h: self.bench(b[0]).design.accept_decision(b[1]),
        )
        add("POST", f"{e}/scope", self._scope)
        add("POST", f"{e}/owners", self._owner)
        add("POST", f"{e}/conflicts", self._conflict)
        add("GET", f"{e}/estimate", self._estimate_view)
        add("POST", f"{e}/estimate", self._estimate_run)
        add("GET", f"{e}/jobs", lambda b, q, body, h: {"jobs": self.bench(b[0]).estimate.jobs()})
        add("POST", f"{e}/assumptions", self._assumption)
        add("POST", f"{e}/assumptions/confirm", self._confirm)
        add("POST", f"{e}/consumption", self._line)
        add("GET", f"{e}/trace", self._trace)
        add("GET", f"{e}/quote", self._quote)
        add("GET", f"{e}/research", lambda b, q, body, h: self._research_view(b[0]))
        add("POST", f"{e}/research/ask", lambda b, q, body, h: self.bench(b[0]).research.ask(self._text(body)))
        add("POST", f"{e}/research/audit", lambda b, q, body, h: self.bench(b[0]).research.audit_claims())
        add("POST", f"{e}/research/guidance", lambda b, q, body, h: self.bench(b[0]).research.research_guidance())
        add(
            "POST",
            f"{e}/research/claims/(CLM-[0-9]+)/recheck",
            lambda b, q, body, h: self.bench(b[0]).research.research(b[1]),
        )
        add("POST", f"{e}/research/claims/(CLM-[0-9]+)/review", self._claim_review)
        add("POST", f"{e}/research/guidance/review", self._guidance_review)
        add("GET", f"{e}/export", lambda b, q, body, h: self._export_view(b[0]))
        add("POST", f"{e}/export/snapshot", lambda b, q, body, h: self.bench(b[0]).export.create_snapshot())
        add("POST", f"{e}/export/run", self._export_run)
        add("POST", f"{e}/review/acknowledge", self._acknowledge)
        add("GET", f"{e}/export/(EXP-[0-9]+)/download/([a-z0-9][a-z0-9.-]+)", self._download)
        add("POST", f"{e}/review/checklist", lambda b, q, body, h: self._review_file(b[0], body, "checklist"))
        add("POST", f"{e}/review/request", lambda b, q, body, h: self._review_file(b[0], body, "request"))
        add("GET", f"{e}/review/file/((?:review|REQUEST)-[A-Za-z0-9][A-Za-z0-9.-]+)", self._review_download)
        return r

    # ----- handlers -----
    @staticmethod
    def _json(body: bytes) -> dict:
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(400, "the request body is not valid JSON") from error
        if not isinstance(data, dict):
            raise ApiError(400, "the request body must be a JSON object")
        return data

    def _create(self, groups, query, body, headers):
        data = self._json(body)
        engagement_id, title = str(data.get("id", "")), str(data.get("title", "")).strip()
        if not title:
            raise ApiError(400, "a title is required")
        try:
            create_engagement(engagement_id, title, repo_root=self.repo_root)
        except Exception as error:
            raise ApiError(400, f"could not create the engagement: {error}") from error
        return {"id": engagement_id}

    def _chat(self, groups, query, body, headers):
        data = self._json(body)
        return self.bench(groups[0]).intake.add_chat(str(data.get("text", "")), str(data.get("origin", "customer")))

    def _upload(self, groups, query, body, headers):
        name = unquote(headers.get("x-filename", "")).strip()
        if not name:
            raise ApiError(400, "send the file name in the X-Filename header")
        return self.bench(groups[0]).intake.add_upload(name, body, headers.get("x-origin", "customer"))

    def _review(self, groups, query, body, headers):
        data = self._json(body)
        return self.bench(groups[0]).intake.review(groups[1], str(data.get("action", "")), data.get("text"))

    def _answer(self, groups, query, body, headers):
        return self.bench(groups[0]).intake.answer(groups[1], str(self._json(body).get("answer", "")))

    def _driver(self, groups, query, body, headers):
        d = self._json(body)
        return self.bench(groups[0]).design.set_driver(
            str(d.get("driver", "")), d.get("value"), d.get("candidate_ids"), d.get("requirement_ids")
        )

    def _decide(self, groups, query, body, headers):
        d = self._json(body)
        return self.bench(groups[0]).design.decide(
            str(d.get("point", "")), str(d.get("option", "")), str(d.get("rationale", "")), d.get("requirement_ids")
        )

    def _scope(self, groups, query, body, headers):
        d = self._json(body)
        return self.bench(groups[0]).design.set_scope(
            str(d.get("area", "")), bool(d.get("included")), str(d.get("reason", ""))
        )

    def _owner(self, groups, query, body, headers):
        d = self._json(body)
        self.bench(groups[0]).design.set_owner(str(d.get("role", "")), str(d.get("name", "")))
        return {"ok": True}

    def _conflict(self, groups, query, body, headers):
        d = self._json(body)
        self.bench(groups[0]).design.resolve_conflict(str(d.get("subject", "")), str(d.get("resolution", "")))
        return {"ok": True}

    def _estimate_view(self, groups, query, body, headers):
        b = self.bench(groups[0])
        return {
            "estimate": b.estimate.latest(),
            "commercial": b.estimate.commercial_summary(),
            "lines": b.estimate.lines(),
            "index": b.ws.read("estimate_index.json", None),
            "precheck": precheck(b.ws),
        }

    def _estimate_run(self, groups, query, body, headers):
        d = self._json(body)
        limit = float(d.get("time_limit", 60))
        if not 5 <= limit <= 3600:
            raise ApiError(400, "the time limit must be between 5 and 3600 seconds")
        return self.bench(groups[0]).estimate.start(limit, bool(d.get("scenarios", True)))

    def _assumption(self, groups, query, body, headers):
        d = self._json(body)
        return packs.set_assumption(
            self.bench(groups[0]).ws,
            str(d.get("section", "")),
            str(d.get("key", "")),
            str(d.get("value", "")),
            d.get("role"),
        )

    def _confirm(self, groups, query, body, headers):
        return packs.confirm_assumptions(self.bench(groups[0]).ws, str(self._json(body).get("approval", "")))

    def _line(self, groups, query, body, headers):
        return self.bench(groups[0]).estimate.add_line(self._json(body))

    def _trace(self, groups, query, body, headers):
        ref = query.get("ref", [""])[0]
        design = self.bench(groups[0]).design
        return {"ref": ref, "lineage": design.lineage(ref), "impact": design.impact(ref)}

    def _quote(self, groups, query, body, headers):
        return self.bench(groups[0]).design.quote_line(query.get("position", [""])[0])

    @staticmethod
    def _text(body: bytes) -> str:
        return str(App._json(body).get("text", ""))

    def _research_view(self, engagement_id: str) -> dict:
        b = self.bench(engagement_id)
        return {
            "claims": b.research.claims(),
            "summary": b.research.summary(),
            "log": b.research.research_log(),
            "guidance": b.design.guidance(),
            "endpoint": "https://learn.microsoft.com/api/mcp (read-only, sanitised public product queries only)",
        }

    def _export_view(self, engagement_id: str) -> dict:
        b = self.bench(engagement_id)
        snaps = b.export.snapshots()
        return {
            "snapshots": snaps,
            "exports": b.export.exports(),
            "outputs": {k: v[1] for k, v in OUTPUTS.items()},
            "readiness": {
                f"{s['id']}:{a}": b.export.readiness(s["id"], a) for s in snaps[-1:] for a in ("internal", "customer")
            },
            "gaps": b.design.gaps(),
        }

    def _export_run(self, groups, query, body, headers):
        d = self._json(body)
        return self.bench(groups[0]).export.export(
            str(d.get("snapshot", "")), str(d.get("audience", "")), [str(x) for x in d.get("outputs", [])]
        )

    def _acknowledge(self, groups, query, body, headers):
        d = self._json(body)
        return self.bench(groups[0]).export.acknowledge_review(
            str(d.get("reviewer", "")), str(d.get("reviewer_kind", ""))
        )

    def _download(self, groups, query, body, headers):
        name, content = self.bench(groups[0]).export.download(groups[1], groups[2])
        return _Binary(name, content)

    def _review_file(self, engagement_id: str, body: bytes, kind: str) -> dict:
        d = self._json(body)
        exporter = self.bench(engagement_id).export
        make = review.make_checklist if kind == "checklist" else review.make_request
        return make(exporter, str(d.get("snapshot", "")), str(d.get("audience", "")))

    def _review_download(self, groups, query, body, headers):
        name, content = review.read_file(self.bench(groups[0]).export, groups[1])
        return _Binary(name, content)

    def _claim_review(self, groups, query, body, headers):
        d = self._json(body)
        return self.bench(groups[0]).research.review(
            groups[1],
            str(d.get("verdict", "")),
            str(d.get("reviewer", "")),
            str(d.get("reviewer_kind", "")),
            str(d.get("correction", "")),
            str(d.get("conditions", "")),
            attested=d.get("attested") is True,
        )

    def _guidance_review(self, groups, query, body, headers):
        d = self._json(body)
        return self.bench(groups[0]).research.review_guidance(
            str(d.get("area", "")),
            str(d.get("reviewer", "")),
            str(d.get("reviewer_kind", "")),
            attested=d.get("attested") is True,
        )

    # ----- request entry point (used by the HTTP server and by tests) -----
    def handle(self, method: str, target: str, headers: dict[str, str], body: bytes = b"") -> tuple[int, str, bytes]:
        headers = {k.lower(): v for k, v in headers.items()}
        parsed = urlparse(target)
        path, query = parsed.path, parse_qs(parsed.query)
        allowed_hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        if headers.get("host", "") not in allowed_hosts:
            return 403, "application/json", b'{"error": "unexpected Host header"}'
        origin = headers.get("origin")
        if origin and origin not in {f"http://{h}" for h in allowed_hosts}:
            return 403, "application/json", b'{"error": "cross-origin request refused"}'
        if method == "GET" and not path.startswith("/api/"):
            return self._static(path)
        if headers.get("x-workbench-token") != self.token:
            return 401, "application/json", b'{"error": "missing or wrong token"}'
        if len(body) > MAX_BODY:
            return 413, "application/json", b'{"error": "request too large"}'
        for verb, pattern, fn in self.routes:
            match = pattern.match(path)
            if verb == method and match:
                try:
                    result = fn(match.groups(), query, body, headers)
                    if isinstance(result, _Binary):
                        return (
                            200,
                            DOWNLOAD_TYPES.get(Path(result.name).suffix, "application/octet-stream"),
                            result.content,
                        )
                    return 200, "application/json", json.dumps(result, default=str).encode("utf-8")
                except ApiError as error:
                    return error.status, "application/json", json.dumps({"error": error.message}).encode("utf-8")
                except (ValueError, KeyError, HookBlocked) as error:
                    return 400, "application/json", json.dumps({"error": str(error).strip("'")}).encode("utf-8")
                except Exception as error:
                    return (
                        500,
                        "application/json",
                        json.dumps({"error": f"unexpected {type(error).__name__}"}).encode("utf-8"),
                    )
        return 404, "application/json", b'{"error": "not found"}'

    def _static(self, path: str) -> tuple[int, str, bytes]:
        name = {"/": "index.html"}.get(path, path.lstrip("/"))
        file = (STATIC / name).resolve()
        if "/" in name or not file.is_file() or file.suffix not in CONTENT or not file.is_relative_to(STATIC.resolve()):
            return 404, "text/plain", b"not found"
        data = file.read_bytes()
        if name == "index.html":
            data = data.replace(b"__TOKEN__", self.token.encode("ascii"))
        return 200, CONTENT[file.suffix], data


def make_server(app: App, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "Workbench"

        def _serve(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self.send_error(413)
                return
            body = self.rfile.read(length) if length else b""
            status, content_type, data = app.handle(method, self.path, dict(self.headers.items()), body)
            self.send_response(status)
            download = re.search(r"/(?:download|file)/([A-Za-z0-9][A-Za-z0-9.-]+)$", self.path.split("?")[0])
            for key, value in (
                ("Content-Type", content_type),
                ("Content-Length", str(len(data))),
                ("Cache-Control", "no-store"),
                ("Content-Security-Policy", CSP),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"),
                *(
                    [("Content-Disposition", f'attachment; filename="{download.group(1)}"')]
                    if download and status == 200
                    else []
                ),
            ):
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._serve("GET")

        def do_POST(self) -> None:
            self._serve("POST")

        def log_message(self, format: str, *args) -> None:
            return

    return ThreadingHTTPServer((host, app.port), Handler)
