"""Queue production runner. The process lock also protects restart recovery."""
import contextlib
import json
import os
import time
from pathlib import Path
from . import app, budget, quality
from .queue import default_store

def config():
    return json.loads(Path("automation.json").read_text(encoding="utf-8"))

@contextlib.contextmanager
def exclusive(path=None, *, wait=False):
    if path is None:
        from .projects import machine_lock
        path = machine_lock(app.ROOT, "production.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)

def process_one(demo=False):
    with exclusive():
        return process_locked(default_store(), demo)


def process_locked(store, demo=False):
    """Caller must hold the production lock for recovery through packaging."""
    from .planning import settings
    preferences = settings(store)
    if preferences["paused"]:
        return None
    store.recover()
    if not demo:
        app.require_kore()
        from .youtube import recover_interrupted_uploads
        recover_interrupted_uploads(store)
    ident = store.claim(min(config()["daily_videos"], preferences["daily_videos"]))
    if not ident:
        return None
    row = store.get(ident)
    started_at = time.monotonic()
    topic = json.loads(row["brief"]) if row["brief"] else row["topic"]
    def rendering():
        store.transition(ident, "RENDERING")
    def stage_changed(stage):
        store.record_stage(ident, stage)
        if stage == "GENERATING_AUDIO" and not demo:
            from . import originality
            # Catch renamed or freshly generated scripts before the speech request.
            script = json.loads((app.ROOT / ident / "script.json").read_text(encoding="utf-8"))
            originality.check(originality.history(store, current=(row["created"], ident)),
                              row["topic"], script)
    with app.LOCK:
        app.JOBS[ident] = {"job_id": ident, "status": "running", "topic": row["topic"]}
    budget.context.enabled = not demo
    budget.context.content_id = ident
    try:
        app.run_job(ident, topic, 45, demo, on_render=rendering, on_stage=stage_changed)
        result = app.JOBS[ident]
        if result["status"] != "ready":
            raise RuntimeError(result.get("error", "Production failed"))
        store.transition(ident, "VALIDATING")
        store.record_stage(ident, "VALIDATING")
        script = json.loads(Path(result["script_path"]).read_text(encoding="utf-8"))
        quality.script_checks(script)
        report = quality.validate(result["video_path"], script)
        if result.get("editorial_checks"):
            report["editorial"] = result["editorial_checks"]
        folder = Path(result["video_path"]).parent
        thumb = folder / "thumbnail.png"
        quality.thumbnail(result["video_path"], thumb)
        (folder / "quality.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        store.record_stage(ident, "PACKAGING")
        from .package import write_package, verify_package
        from .queue import now
        metadata = {"job_id": ident, "topic": row["topic"], "category": row["category"],
                    "started_utc": row["updated"], "packaged_utc": now(),
                    "duration_seconds": round(time.monotonic() - started_at, 3),
                    "demo": demo}
        write_package(folder, script, report, result.get("voice_provider", "unknown"),
                      store.job_usage(ident), metadata, topic if isinstance(topic, dict) else None)
        manifest = verify_package(folder)
        store.transition(ident, "READY_FOR_REVIEW", script_path=result["script_path"],
            video_path=result["video_path"], thumbnail_path=str(thumb), duration=report["duration"],
            title=script["title"][:100], description=manifest["description"], hashtags=manifest["hashtags"],
            approved=0, error=None)
    except Exception as error:
        status = store.get(ident)["status"]
        target = ("CANCELLED" if store.cancellation_requested(ident) else
                  "QUOTA_EXHAUSTED" if status == "GENERATING" and "quota" in str(error).lower() else "FAILED")
        store.transition(ident, target, error=str(error)[:500])
    finally:
        budget.context.enabled = False
        budget.context.content_id = None
    return store.get(ident)
