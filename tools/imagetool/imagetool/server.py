"""Local HTTP server: the browser UI talks to this."""

import json
import mimetypes
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .session import Session
from .ui import INDEX_HTML


def serve(host: str = "0.0.0.0", port: int = 7860, writable: bool = True,
          initial: str = None, quiet: bool = False) -> None:
    session = Session()
    if initial:
        session.open(initial, writable=writable)
        if not quiet:
            print(f"opened {initial} ({session.image.kind})")
    session.allow_write = writable

    class Handler(BaseHTTPRequestHandler):
        server_version = "ArmoraImageTool/0.1"

        # ---- plumbing
        def log_message(self, fmt, *args):
            if not quiet:
                print("%s - %s" % (self.address_string(), fmt % args))

        def _json(self, payload, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def _error(self, message, status=400):
            self._json({"error": message}, status=status)

        def _body(self):
            length = int(self.headers.get("Content-Length") or 0)
            if not length:
                return {}
            try:
                return json.loads(self.rfile.read(length).decode() or "{}")
            except Exception:
                return {}

        # ---- routes
        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.end_headers()

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            try:
                if parsed.path == "/":
                    body = INDEX_HTML.encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if parsed.path == "/api/state":
                    return self._json(session.state())
                if parsed.path == "/api/list":
                    return self._json({"path": query.get("path", ["/"])[0],
                                       "entries": session.list_dir(query.get("path", ["/"])[0])})
                if parsed.path == "/api/read":
                    limit = int(query.get("max", ["200000"])[0])
                    return self._json(session.read_text(query["path"][0], limit=limit))
                if parsed.path == "/api/scan":
                    return self._json(session.scan())
                if parsed.path == "/api/download":
                    return self._download(query["path"][0])
                return self._error("not found", 404)
            except Exception as exc:
                return self._error(str(exc), 500)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            body = self._body()
            try:
                if parsed.path == "/api/open":
                    return self._json(session.open(body.get("path", ""), writable=session.allow_write))
                if parsed.path == "/api/backup":
                    return self._json({**session.state(), "backup": session.backup()})
                if parsed.path == "/api/export":
                    target = session.export_sparse()
                    return self._json({"path": target})
                if parsed.path == "/api/apply":
                    return self._json(session.apply(body.get("paths", []),
                                                    make_backup=body.get("backup", True)))
                if parsed.path == "/api/write":
                    return self._json(session.write_text(body["path"], body.get("content", "")))
                return self._error("not found", 404)
            except Exception as exc:
                return self._error(str(exc), 500)

        def _download(self, path):
            if session.fs is None:
                return self._error("no image open")
            data = session.fs.read_file(session.fs.resolve(path))
            name = os.path.basename(path)
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    httpd = ThreadingHTTPServer((host, port), Handler)
    if not quiet:
        print(f"Armora Image Tool on http://{host}:{port}  (write={'on' if writable else 'off'})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        session.close()
        httpd.server_close()
