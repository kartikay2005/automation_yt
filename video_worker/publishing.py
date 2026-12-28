"""Scheduled publishing only processes individually authorized entries."""
from .queue import default_store
from . import youtube

def publish_authorized():
    youtube.publishing_disabled()
    store = default_store()
    youtube.recover_interrupted_uploads(store)
    with store.db() as db:
        ids = [r[0] for r in db.execute("""SELECT c.id FROM content c JOIN publish_permissions p
          ON c.id=p.content_id WHERE c.status='APPROVED' AND c.approved=1
          AND p.mode='scheduled' AND c.publish_at IS NOT NULL AND c.youtube_id IS NULL
          AND c.upload_session IS NULL""")]
    results = []
    for ident in ids:
        try:
            results.append({"id":ident, "youtube_id":youtube.upload(store, ident, True, False)})
        except (ValueError, RuntimeError, OSError) as error:
            results.append({"id":ident, "error":str(error)})
    return results

if __name__ == "__main__":
    import json
    items = publish_authorized()
    failures = sum("error" in item for item in items)
    print(json.dumps({"scheduled": len(items)-failures, "failed": failures}))
    raise SystemExit(int(bool(failures)))
