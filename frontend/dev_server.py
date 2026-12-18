"""Local static server for the frontend (development only).

Works like `python -m http.server`, plus the two sign-in addresses that the
Vercel rewrites provide in production: /employee and /reviewer (with or
without a trailing slash) show signin.html.

This file is not deployed: build.mjs copies only the .html pages, src/ and public/.

    python dev_server.py          # http://127.0.0.1:5500
    python dev_server.py 5599     # another port
"""

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB_ROOT = Path(__file__).resolve().parent
SIGN_IN_ADDRESSES = {"/employee", "/employee/", "/reviewer", "/reviewer/"}


class FrontendHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        if path.split("?", 1)[0].split("#", 1)[0] in SIGN_IN_ADDRESSES:
            path = "/signin.html"
        return super().translate_path(path)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5500
    handler = partial(FrontendHandler, directory=str(WEB_ROOT))
    with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        print(f"Serving {WEB_ROOT} on http://127.0.0.1:{port}  (Ctrl+C to stop)")
        server.serve_forever()


if __name__ == "__main__":
    main()
