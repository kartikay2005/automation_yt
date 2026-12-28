"""Loopback dashboard and shared Phase 2 API."""
import argparse
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import app
from .phase2 import API, default_store

WEB = Path(__file__).with_name("dashboard")
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/dashboard": ("index.html", "text/html; charset=utf-8"),
          "/dashboard/": ("index.html", "text/html; charset=utf-8"),
          "/dashboard/style.css": ("style.css", "text/css; charset=utf-8"),
          "/dashboard/app.js": ("app.js", "text/javascript; charset=utf-8")}


class DashboardAPI(API):
    def log_message(self, fmt, *args):
        # The logon task runs under pythonw without a console or stderr.
        import sys
        if sys.stderr is not None:
            super().log_message(fmt, *args)

    def local_request(self):
        host = self.headers.get("Host", "")
        try:
            parsed = urlsplit("//" + host)
            valid_host = parsed.hostname in ("localhost", "127.0.0.1") and parsed.netloc == host
            origin = self.headers.get("Origin")
            valid_origin = not origin or origin == "http://" + host
        except ValueError:
            return False
        return valid_host and valid_origin and self.headers.get("Sec-Fetch-Site") != "cross-site"

    def authorized(self):
        if not self.local_request():
            self.reply(403, {"error": "Local same-origin access required"})
            return False
        return super().authorized()

    def do_GET(self):
        if not self.local_request():
            return self.reply(403, {"error": "Local same-origin access required"})
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if self.path in ASSETS:
            name, content_type = ASSETS[self.path]
            body = (WEB / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            return self.wfile.write(body)
        parts = self.path.strip("/").split("/")
        package_files = {"quality": "quality.json", "manifest": "manifest.json", "captions": "captions.srt",
                         "storyboard": "storyboard.json", "production": "production.json",
                         "provider-usage": "provider-usage.json", "sources": "sources.json",
                         "subtitles": "subtitles.srt", "preview": "preview.jpg"}
        if len(parts) == 3 and parts[0] == "jobs" and parts[2] in package_files:
            if not self.authorized():
                return
            try:
                row = default_store().get(parts[1])
                if parts[2] == "preview" and row["status"] == "PENDING" and row["brief"]:
                    from io import BytesIO
                    from .briefs import brief_story
                    from .quality import preview
                    with BytesIO() as stream:
                        preview(brief_story(json.loads(row["brief"])), stream=stream)
                        body = stream.getvalue()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if not row["video_path"]:
                    raise FileNotFoundError()
                path = Path(row["video_path"]).resolve().with_name(package_files[parts[2]]).resolve()
                if not path.is_relative_to(app.ROOT):
                    raise FileNotFoundError()
                if parts[2] in ("captions", "subtitles", "preview"):
                    body = path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg" if parts[2] == "preview" else "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                return self.reply(200, json.loads(path.read_text(encoding="utf-8")))
            except (KeyError, OSError, ValueError):
                return self.reply(404, {"error": "Package artifact unavailable"})
        return super().do_GET()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open", action="store_true", help="Open the review studio in the default browser")
    args = parser.parse_args()
    # Local studio opt-in only. Scheduled draft workers never read this flag.
    if (app.ROOT / "enable-review-publishing").is_file():
        import os
        os.environ["WORLD_IN_CONTEXT_YOUTUBE"] = "1"
    url = f"http://127.0.0.1:{args.port}/dashboard/"
    if args.open:
        import webbrowser
        from urllib.request import urlopen
        try:
            with urlopen(url, timeout=2) as response:
                if b"Review desk" in response.read(65536):
                    webbrowser.open(url)
                    return
        except OSError:
            pass
    with ThreadingHTTPServer(("127.0.0.1", args.port), DashboardAPI) as server:
        print(f"Dashboard: {url}")
        if args.open:
            webbrowser.open(url)
        server.serve_forever()


if __name__ == "__main__":
    main()
