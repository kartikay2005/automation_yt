"""Shared Phase 2 HTTP API and command line."""
import argparse
import json
import shutil
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from .app import Handler
from .queue import default_store
from .production import process_one, config
from .research import research, refill
from . import youtube
from .briefs import brief_story

def add_item(data):
    brief = data.get("brief")
    if brief:
        if "facts" in brief:
            from .storyboard import validate_notes
            validate_notes(brief)
        else:
            brief_story(brief)
    return default_store().add(data["topic"], data.get("category","history"),
                               data.get("audience", config()["audience"]), brief)

def public_row(row):
    if isinstance(row, dict):
        result = {k:v for k,v in row.items() if k != "upload_session"}
        if "upload_session" in row:
            result["upload_pending"] = bool(row["upload_session"] and not row.get("youtube_id"))
            result["has_preview"] = bool(row.get("video_path") and
                                         Path(row["video_path"]).with_name("preview.jpg").is_file())
        return result
    if isinstance(row, list):
        return [public_row(r) for r in row]
    return row

def action(ident, name, data):
    store = default_store()
    if name == "approve":
        if data.get("reviewed") is not True:
            raise ValueError("Human review confirmation required")
        store.approve(ident)
    elif name in ("suggest-release", "preview-now"):
        youtube.publishing_disabled()
        return youtube.release_preview(store, ident, immediate=name == "preview-now")
    elif name in ("approve-schedule", "publish-now"):
        return youtube.approve_release(store, ident, data, immediate=name == "publish-now")
    elif name == "cancel":
        store.request_cancel(ident)
    elif name == "reject":
        if not data.get("reason"):
            raise ValueError("Rejection reason required")
        if store.get(ident)["status"] not in ("READY_FOR_REVIEW", "APPROVED"):
            raise ValueError("Only an unuploaded review can be rejected")
        store.transition(ident, "CANCELLED", approved=0, error=str(data["reason"])[:500])
    elif name == "retry":
        if store.get(ident)["upload_session"]:
            raise ValueError("Reconcile upload before retrying")
        store.retry(ident)
    elif name == "schedule":
        store.schedule(ident, youtube.schedule_utc(data["time"]))
    elif name == "upload":
        return {"youtube_id": youtube.upload(store, ident, data.get("authorize_upload") is True,
                                             private_test=data.get("private_test", True))}
    elif name == "reconcile":
        return youtube.reconcile(store, ident, data.get("authorize_resume") is True)
    elif name == "authorize-schedule":
        youtube.publishing_disabled()
        if data.get("authorize_publication") is not True:
            raise ValueError("Explicit publication authorization required")
        expected = youtube.schedule_utc(data.get("time"))
        store.authorize_schedule(ident, expected)
    else:
        raise ValueError("Unknown action")
    return store.get(ident)

class API(Handler):
    def do_GET(self):
        if not self.authorized():
            return
        store = default_store()
        parts = self.path.strip("/").split("/")
        try:
            if parts == ["health"]:
                from .planning import settings
                from .projects import is_second
                result = {"status":"ok", "project": 2 if is_second() else 1,
                          "daily_limit":min(config()["daily_videos"], settings(store)["daily_videos"]),
                          "publishing_enabled":youtube.publishing_enabled()}
            elif parts == ["jobs"]:
                result = [row for row in store.list() if not (
                    row["status"] == "CANCELLED" and row["error"] == "Archived Windows narration")]
            elif len(parts) == 2 and parts[0] == "jobs":
                result = store.get(parts[1])
            elif len(parts) == 3 and parts[0] == "jobs" and parts[2] in ("video", "script", "thumbnail"):
                row = store.get(parts[1])
                field = {"video":"video_path", "script":"script_path", "thumbnail":"thumbnail_path"}[parts[2]]
                if not row[field]:
                    return self.reply(404, {"error":"Artifact unavailable"})
                path = Path(row[field]).resolve()
                from .app import ROOT
                if not path.is_relative_to(ROOT) or not path.is_file():
                    return self.reply(404, {"error":"Artifact unavailable"})
                self.send_response(200)
                self.send_header("Content-Type", {"video":"video/mp4", "script":"application/json", "thumbnail":"image/png"}[parts[2]])
                self.send_header("Content-Length", str(path.stat().st_size))
                self.end_headers()
                with path.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile)
                return
            elif parts == ["logs"]:
                result = store.logs()
            elif len(parts) == 3 and parts[0] == "jobs" and parts[2] == "logs":
                result = store.logs(parts[1])
            elif parts == ["quotas"]:
                from .projects import is_second
                project = "Project 2" if is_second() else "Project 1"
                result = {"usage":store.usage(), "health":store.health(),
                          "roles":{project: "Gemini · writing, checks and Kore narration"}}
            elif parts == ["analytics"]:
                result = youtube.statistics(store)
            elif parts == ["research"]:
                result = research()
            elif parts == ["backlog"]:
                from .backlog import list_leads
                result = list_leads(store)
            elif len(parts) == 3 and parts[0] == "backlog" and parts[2] == "sources":
                from .sources import list_candidates
                result = list_candidates(store, int(parts[1]))
            elif parts == ["production-settings"]:
                from .planning import settings
                result = settings(store)
            elif parts == ["production-plan"]:
                from .planning import forecast
                result = forecast(store)
            elif parts == ["production-summary"]:
                from .app import ROOT
                from .summary import daily_summary
                result = daily_summary(store, ROOT)
            else:
                return self.reply(404, {"error":"Not found"})
            self.reply(200, public_row(result))
        except (ValueError, KeyError, RuntimeError) as error:
            self.reply(400, {"error":str(error)})

    def do_POST(self):
        if not self.authorized():
            return
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "JSON content type required"})
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + self.headers.get("Host", ""):
            return self.reply(403, {"error": "Local same-origin access required"})
        try:
            size = int(self.headers.get("Content-Length",0))
            if not 0 < size <= 16384:
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            parts = self.path.strip("/").split("/")
            if parts == ["jobs"]:
                result = {"id":add_item(data)}
            elif parts == ["backlog", "discover"]:
                from .news import discover
                from .backlog import add_leads
                from .projects import owns_article
                leads = [lead for lead in discover()["leads"] if owns_article(lead["url"])]
                result = {"added":len(add_leads(default_store(), leads))}
            elif len(parts) == 3 and parts[0] == "backlog" and parts[2] == "queue":
                from .backlog import queue_with_notes
                result = {"id": queue_with_notes(default_store(), int(parts[1]), data["notes"],
                                                  data.get("audience", config()["audience"]))}
            elif len(parts) == 3 and parts[0] == "backlog" and parts[2] == "sources":
                from .sources import collect
                result = collect(default_store(), int(parts[1]))
            elif parts == ["process"]:
                result = process_one()
            elif parts == ["production-settings"]:
                from .planning import update_settings
                result = update_settings(default_store(), data)
            elif len(parts) == 3 and parts[0] == "jobs":
                result = action(parts[1], parts[2], data)
            else:
                return self.reply(404, {"error":"Not found"})
            self.reply(200, public_row(result))
        except (ValueError, KeyError, RuntimeError, OSError) as error:
            self.reply(400, {"error":str(error)[:500]})

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    server = sub.add_parser("serve")
    server.add_argument("--port", type=int, default=8766)
    sub.add_parser("process")
    sub.add_parser("demo")
    sub.add_parser("list")
    sub.add_parser("refill")
    sub.add_parser("summary")
    rec = sub.add_parser("research")
    rec.add_argument("--news", action="store_true")
    seed = sub.add_parser("seed")
    seed.add_argument("--count", type=int, default=2)
    add = sub.add_parser("add")
    add.add_argument("file")
    act = sub.add_parser("action")
    act.add_argument("id")
    act.add_argument("name")
    act.add_argument("--data", default="{}")
    auth = sub.add_parser("authorize-youtube")
    auth.add_argument("client_file")
    args = parser.parse_args()
    if args.command == "serve":
        ThreadingHTTPServer(("127.0.0.1",args.port), API).serve_forever()
        return
    if args.command == "process":
        result = process_one()
    elif args.command == "demo":
        result = process_one(demo=True)
    elif args.command == "list":
        result = default_store().list()
    elif args.command == "refill":
        result = refill(config()["backlog"])
    elif args.command == "summary":
        from .app import ROOT
        from .summary import daily_summary
        result = daily_summary(default_store(), ROOT)
    elif args.command == "research":
        result = research(args.news)
    elif args.command == "seed":
        from .briefs import HISTORY_TOPIC, BERLIN_TOPIC
        result = []
        for topic in (HISTORY_TOPIC, BERLIN_TOPIC)[:max(0,args.count)]:
            try:
                result.append(add_item({"topic":topic}))
            except ValueError:
                pass
    elif args.command == "add":
        result = add_item(json.loads(Path(args.file).read_text(encoding="utf-8")))
    elif args.command == "action":
        result = action(args.id, args.name, json.loads(args.data))
    else:
        youtube.authorize(args.client_file)
        result = {"authorized":True}
    print(json.dumps(public_row(result), indent=2, default=str))
    if args.command == "process" and result and result["status"] in ("FAILED", "QUOTA_EXHAUSTED"):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
