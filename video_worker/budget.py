"""Free provider budgets. Configure ceilings below your account allowances."""
import json
from pathlib import Path
from threading import local
from .queue import default_store

context = local()

def reserve(provider, model, text):
    config = json.loads(Path("automation.json").read_text(encoding="utf-8"))
    limits = config["providers"].get(provider, {}).get(model)
    if not limits:
        raise RuntimeError("Provider model is not on the free allowlist")
    try:
        default_store().quota(provider, model, len(text), limits, getattr(context, "content_id", None))
    except ValueError as error:
        raise RuntimeError(str(error)) from error
