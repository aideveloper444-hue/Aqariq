"""Serve the Flutter web build for local development, with caching disabled, and forward /admin to the
admin & partner portal so both apps share one link (http://localhost:8080 and .../admin).

    python tool/serve_web.py [port] [admin_upstream]     (run from mobile/, after `flutter build web`)

admin_upstream defaults to http://localhost:3000 (the Next.js portal, which serves under /admin).
In production use a real reverse proxy with the same routing; see docs/DEPLOYMENT_SINGLE_ORIGIN.md.
"""

import functools
import gzip
import http.client
import http.server
import select
import socket
import sys
import os
from pathlib import Path
from urllib.parse import urlsplit

WEB_DIR = Path(__file__).resolve().parent.parent / "build" / "web"
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
              "transfer-encoding", "upgrade", "host", "content-length"}


class Handler(http.server.SimpleHTTPRequestHandler):
    admin = urlsplit("http://localhost:3000")

    def _is_admin(self) -> bool:
        return self.path == "/admin" or self.path.startswith(("/admin/", "/admin?"))

    def end_headers(self):
        if not getattr(self, "_proxying", False):
            self.send_header("Cache-Control", "no-store, must-revalidate")
            self.send_header("Expires", "0")
        super().end_headers()

    def _proxy(self):
        self._proxying = True
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
        headers["Host"] = self.admin.netloc
        headers["X-Forwarded-Host"] = self.headers.get("Host", "")
        conn = http.client.HTTPConnection(self.admin.hostname, self.admin.port or 80, timeout=120)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
        except OSError:
            self.send_error(502, "Admin portal is not running (start it with `npm run dev` in admin/)")
            return
        finally:
            conn.close()
        self.send_response(resp.status, resp.reason)
        for k, v in resp.getheaders():
            if k.lower() not in HOP_BY_HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _tunnel_websocket(self):
        """Pass a WebSocket upgrade (the portal's dev live-reload/module channel) straight through."""
        try:
            upstream = socket.create_connection((self.admin.hostname, self.admin.port or 80), timeout=10)
        except OSError:
            self.send_error(502)
            return
        lines = [f"{self.command} {self.path} {self.request_version}"]
        for k, v in self.headers.items():
            lines.append(f"{k}: {self.admin.netloc if k.lower() == 'host' else v}")
        crlf = chr(13) + chr(10)
        upstream.sendall((crlf.join(lines) + crlf + crlf).encode("latin-1"))
        client = self.connection
        upstream.settimeout(None)
        client.settimeout(None)
        try:
            while True:
                readable, _, _ = select.select([client, upstream], [], [], 300)
                if not readable:
                    break
                for src in readable:
                    data = src.recv(65536)
                    if not data:
                        return
                    (upstream if src is client else client).sendall(data)
        except OSError:
            pass
        finally:
            upstream.close()
            self.close_connection = True

    _gz_cache: dict = {}
    GZIP_TYPES = (".js", ".json", ".html", ".css", ".otf", ".ttf", ".wasm", ".map", ".txt", "/")

    def _send_gzip(self) -> bool:
        """Serve text/wasm assets gzip-compressed when the browser accepts it (main.dart.js: ~3.9 MB -> ~1 MB)."""
        if "gzip" not in self.headers.get("Accept-Encoding", ""):
            return False
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not os.path.isfile(path) or not self.path.split("?")[0].endswith(self.GZIP_TYPES):
            return False
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size)
        body = self._gz_cache.get(key)
        if body is None:
            with open(path, "rb") as f:
                body = gzip.compress(f.read(), compresslevel=6)
            if len(self._gz_cache) > 64:
                self._gz_cache.clear()
            self._gz_cache[key] = body
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        return True

    def do_GET(self):
        if self._is_admin():
            if self.headers.get("Upgrade", "").lower() == "websocket":
                return self._tunnel_websocket()
            return self._proxy()
        if self._send_gzip():
            return None
        return super().do_GET()

    def do_HEAD(self):
        if self._is_admin():
            return self._proxy()
        return super().do_HEAD()

    def do_POST(self):
        if self._is_admin():
            return self._proxy()
        self.send_error(405)

    do_PUT = do_PATCH = do_DELETE = do_POST


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    if len(sys.argv) > 2:
        Handler.admin = urlsplit(sys.argv[2])
    handler = functools.partial(Handler, directory=str(WEB_DIR))
    print(f"Serving {WEB_DIR} on http://localhost:{port} (no-cache); /admin -> {Handler.admin.geturl()}")
    http.server.ThreadingHTTPServer(("", port), handler).serve_forever()
