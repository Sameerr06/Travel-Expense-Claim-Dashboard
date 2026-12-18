"""Local servers for the browser journey.

- API server: the real FastAPI app on 127.0.0.1:3016, wired to the SQLite test
  database through app_harness.
- Frontend server: the real frontend files (the web root) on 127.0.0.1:5516. Only
  config.js is replaced, so the page talks to the local API and to a fake
  Supabase host (http://supabase.invalid) that the browser test intercepts.
  A real frontend/config.js on disk is never served.
"""

import threading
import time
from contextlib import contextmanager

import uvicorn
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

API_PORT = 3016
FRONTEND_PORT = 5516
API_BASE = f"http://127.0.0.1:{API_PORT}"
FRONTEND_BASE = f"http://127.0.0.1:{FRONTEND_PORT}"
FAKE_SUPABASE = "http://supabase.invalid"

TEST_CONFIG_JS = f"""export const config = {{
  API_BASE_URL: "{API_BASE}",
  SUPABASE_URL: "{FAKE_SUPABASE}",
  SUPABASE_ANON_KEY: "test-anon-key-not-a-secret",
}};
"""


def frontend_app(frontend_dir) -> Starlette:
    async def config_js(_request):
        return Response(TEST_CONFIG_JS, media_type="text/javascript")

    return Starlette(routes=[
        Route("/config.js", config_js),
        Mount("/", app=StaticFiles(directory=str(frontend_dir), html=True)),
    ])


@contextmanager
def serve(asgi_app, port):
    server = uvicorn.Server(uvicorn.Config(asgi_app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started:
        if time.time() > deadline or not thread.is_alive():
            raise RuntimeError(f"server on port {port} did not start")
        time.sleep(0.05)
    try:
        yield
    finally:
        server.should_exit = True
        thread.join(timeout=10)
