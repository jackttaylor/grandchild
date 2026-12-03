"""Start Grandchild.

    grandchild                 open the app (real data on Windows)
    grandchild --demo          open the app with example data (safe to click anything)
    grandchild --serve         run the interface in your web browser at http://127.0.0.1:8765 (demo data)
    grandchild --reminder      used by the weekly check-up: opens the app only if something needs attention
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from grandchild import APP_NAME
from grandchild.api import Api
from grandchild.backend import get_backend

WEB_DIR = Path(__file__).resolve().parent / "web"
CONTENT_TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2",
                 ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


def public_methods(api: Api) -> set[str]:
    return {name for name, fn in inspect.getmembers(Api, inspect.isfunction) if not name.startswith("_")}


def make_server(api: Api, port: int) -> ThreadingHTTPServer:
    allowed = public_methods(api)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the terminal quiet
            pass

        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0].split("#")[0]
            if path == "/bridge.js":
                return self._send(200, b"window.GRANDCHILD_HTTP = true;", "text/javascript")
            if path == "/":
                path = "/index.html"
            target = (WEB_DIR / path.lstrip("/")).resolve()
            if WEB_DIR not in target.parents or not target.is_file():
                return self._send(404, b"Not found", "text/plain")
            self._send(200, target.read_bytes(), CONTENT_TYPES.get(target.suffix, "application/octet-stream"))

        def do_POST(self):
            name = self.path.removeprefix("/api/")
            if name not in allowed:
                return self._send(404, b"Unknown method", "text/plain")
            length = int(self.headers.get("Content-Length") or 0)
            try:
                args = json.loads(self.rfile.read(length) or b"[]")
                result = getattr(api, name)(*args)
            except Exception as exc:  # report errors to the page instead of crashing the server
                return self._send(500, str(exc).encode(), "text/plain")
            self._send(200, json.dumps(result).encode(), "application/json")

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def open_window(api: Api, page: str | None = None) -> None:
    import webview

    dark = api.get_shell()["dark"]
    url = (WEB_DIR / "index.html").as_uri() + (f"#{page}" if page else "")
    webview.create_window(
        APP_NAME, url=url, js_api=api, width=1280, height=860, min_size=(420, 560),
        background_color="#0F1115" if dark else "#F6F7F9", text_select=True,
    )
    webview.start(private_mode=False)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="grandchild", description="Explains why your computer is slow, in plain English.")
    parser.add_argument("--demo", action="store_true", help="use example data instead of this computer")
    parser.add_argument("--serve", nargs="?", const=8765, type=int, metavar="PORT",
                        help="show the interface in a web browser instead of a window (uses demo data unless --real)")
    parser.add_argument("--real", action="store_true", help="with --serve: use this computer's real data")
    parser.add_argument("--page", help="open on a particular page, such as memory or restart")
    parser.add_argument("--reminder", action="store_true", help="weekly check: only open if something needs attention")
    parser.add_argument("--self-test", metavar="FILE", help="check everything loads, write the overview to FILE, and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        api = Api(get_backend(demo=args.demo))
        import webview  # noqa: F401  (proves the window library is bundled)

        result = {"shell": api.get_shell(), "overview": api.get_overview(), "web": (WEB_DIR / "index.html").is_file()}
        Path(args.self_test).write_text(json.dumps(result, indent=2), encoding="utf-8")
        return

    if args.serve:
        api = Api(get_backend(demo=not args.real))
        server = make_server(api, args.serve)
        print(f"Grandchild is running at http://127.0.0.1:{args.serve}  (press Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return

    api = Api(get_backend(demo=args.demo))
    if args.reminder:
        page = api.reminder_check()
        if page is None:
            return
        args.page = page
    elif sys.platform == "win32" and not args.demo:
        # Keep the weekly check-up task in step with the user's settings.
        settings = api.get_settings()
        backend = api._backend
        if hasattr(backend, "set_reminder_task"):
            threading.Thread(target=backend.set_reminder_task,
                             args=(bool(settings["weekly_checkup"] or settings["restart_reminder"]),), daemon=True).start()
    open_window(api, args.page)


if __name__ == "__main__":
    main()
