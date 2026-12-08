"""Main entry point launching the 6-Phase C / C++ / Java Compiler Web IDE."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import socket
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from compiler.pipeline import CompilerPipeline, SAMPLE_PROGRAMS

WEB_DIR = Path(__file__).resolve().parent / "web"
PIPELINE = CompilerPipeline()


class CompilerRequestHandler(BaseHTTPRequestHandler):
    """Serves static Web IDE assets and the 6-phase compilation API."""

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean unless debugging
        pass

    def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        mime_type, _ = mimetypes.guess_type(str(file_path))
        if file_path.suffix == ".js":
            mime_type = "application/javascript"
        elif file_path.suffix == ".css":
            mime_type = "text/css"
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path == "/" or path == "/index.html":
            self._serve_file(WEB_DIR / "index.html")
        elif path == "/styles.css":
            self._serve_file(WEB_DIR / "styles.css")
        elif path == "/app.js":
            self._serve_file(WEB_DIR / "app.js")
        elif path == "/api/samples":
            self._send_json({"samples": SAMPLE_PROGRAMS})
        elif path == "/api/health":
            self._send_json({"status": "ok"})
        else:
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        path = self.path.split("?")[0]
        if path != "/api/compile":
            self._send_json({"error": "Unknown endpoint"}, status=404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            req = json.loads(raw) if raw else {}
            language = req.get("language", "c")
            source = req.get("source", "")
            stdin_text = req.get("stdin", "")
            backend = req.get("backend", "native")
            execute = bool(req.get("execute", True))

            result = PIPELINE.compile(
                source=source,
                language=language,
                stdin_text=stdin_text,
                backend=backend,
                execute=execute,
            )
            self._send_json(result.to_dict(), status=200)
        except Exception as exc:
            self._send_json({"success": False, "error": str(exc)}, status=400)


def find_free_port(preferred: int = 8765) -> int:
    for port in range(preferred, preferred + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


def main() -> None:
    parser = argparse.ArgumentParser(description="6-Phase C / C++ / Java Compiler IDE")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind")
    parser.add_argument("--port", type=int, default=0, help="Port to listen on (default: auto from 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open browser")
    args = parser.parse_args()

    port = args.port or find_free_port(8765)
    server = ThreadingHTTPServer((args.host, port), CompilerRequestHandler)
    url = f"http://{args.host}:{port}/"
    print(f"6-Phase Multi-Language Compiler IDE running at {url}")
    print("Press Ctrl+C to stop.")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
