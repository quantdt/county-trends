"""Serve the built site on this computer, at the same path as on GitHub Pages.

    python -m tools.serve [--directory _site] [--port 8000] [--base /county-trends/]

Open http://localhost:8000/county-trends/ after you run tools.freeze. Like
GitHub Pages, the server sends 404.html, with status 404, for an unknown
address. Use it for a check before a push. It is not a production server.
"""

from __future__ import annotations

import argparse
import functools
import http.server
from pathlib import Path


class Handler(http.server.SimpleHTTPRequestHandler):
    base = "/county-trends/"

    def translate_path(self, path: str) -> str:
        if path.startswith(self.base):
            path = "/" + path[len(self.base):]
        elif path.rstrip("/") + "/" == self.base:
            path = "/"
        else:
            path = "/__outside_the_site__"
        return super().translate_path(path)

    def send_error(self, code, message=None, explain=None):
        page = Path(self.directory) / "404.html"
        if code == 404 and page.is_file():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().send_error(code, message, explain)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the built site.")
    parser.add_argument("--directory", type=Path, default=Path("_site"))
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--base", default="/county-trends/")
    args = parser.parse_args()
    Handler.base = args.base
    handler = functools.partial(Handler, directory=str(args.directory.resolve()))
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Serving {args.directory} at http://localhost:{args.port}{args.base}")
        server.serve_forever()


if __name__ == "__main__":
    main()
