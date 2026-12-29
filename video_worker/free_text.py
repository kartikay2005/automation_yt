"""Pinned, zero-price public-news drafting and extra credential checks."""
import hashlib
import json
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError

from . import budget, credentials
from .queue import default_store

ROUTER = "google/gemma-4-31b-it:free"
GEMINI = "gemini-3.5-flash-lite"
SECOND = "GEMINI_SECONDARY_API_KEY"
OPENROUTER = "OPENROUTER_API_KEY"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, headers, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    try:
        req = Request(url, data=body, headers={**headers, "Content-Type":"application/json"})
        with build_opener(NoRedirect()).open(req, timeout=90) as response:
            return json.loads(response.read(2_000_000))
    except HTTPError as exc:
        raise RuntimeError(f"Provider returned HTTP {exc.code}") from None
    except (OSError, ValueError):
        raise RuntimeError("Provider connection or response error") from None


def router_json(prompt, key):
    """No tools, paid alternatives or fallthrough to another account."""
    budget.reserve("openrouter", ROUTER, prompt)
    try:
        data = fetch("https://openrouter.ai/api/v1/chat/completions",
                     {"Authorization":"Bearer "+key}, {
            "model":ROUTER, "messages":[{"role":"user","content":prompt}],
            "response_format":{"type":"json_object"}, "temperature":0.1, "max_tokens":2000,
            "provider":{"max_price":{"prompt":0, "completion":0, "request":0},
                        "require_parameters":True, "allow_fallbacks":False}})
        if data.get("model") not in (ROUTER, ROUTER.removesuffix(":free")) or data["usage"]["cost"] != 0:
            raise ValueError()
        choice = data["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError()
        result = json.loads(choice["message"]["content"])
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except RuntimeError as error:
        default_store().provider_failure("openrouter", str(error))
        raise
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        raise RuntimeError("Unverified OpenRouter response or cost") from None


def secondary_json(prompt, key):
    # A bad optional credential must not trip the primary narration circuit.
    budget.reserve("gemini", GEMINI, prompt)
    data = fetch("https://generativelanguage.googleapis.com/v1beta/models/"+GEMINI+":generateContent",
                 {"x-goog-api-key":key}, {
        "contents":[{"parts":[{"text":prompt}]}],
        "generationConfig":{"responseMimeType":"application/json","maxOutputTokens":1400,
                            "temperature":0.1}})
    try:
        result = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except (KeyError, TypeError, IndexError, ValueError):
        raise RuntimeError("Invalid Gemini audit response") from None


def verify(name):
    """Exercise the specific text role with a synthetic example, never private content."""
    key = credentials.get_secret(name)
    if not key:
        return "not configured"
    if credentials.active_key(name):
        return "already verified"
    if name == OPENROUTER:
        result = router_json(
            'Return just a JSON object with numeric field "count" and string field "evidence". '
            'Use this fictional report: Seven boats left the port. Copy the full sentence exactly '
            'into evidence. Count the boats.', key)
        if result.get("count") != 7 or result.get("evidence") != "Seven boats left the port.":
            return "source check failed"
    elif name == SECOND:
        info = fetch("https://generativelanguage.googleapis.com/v1beta/models/"+GEMINI,
                     {"x-goog-api-key":key})
        if "generateContent" not in info.get("supportedGenerationMethods", []):
            return "text model unavailable"
        result = secondary_json('Fictional report: Seven boats left port. Claim: Eight boats left port. '
                                'Return JSON with boolean supported and numeric corrected_count.', key)
        if result.get("supported") is not False or result.get("corrected_count") != 7:
            return "factual audit failed"
    else:
        raise ValueError("Unknown additional provider")
    credentials.keyring.set_password(credentials.SERVICE, name+"_ACTIVE",
                                     hashlib.sha256(key.encode()).hexdigest())
    return "verified and enabled"


def role_status():
    roles = {}
    for name, label in ((OPENROUTER, "OpenRouter draft"), (SECOND, "Second Gemini audit")):
        try:
            if not credentials.get_secret(name):
                status = "Not configured"
            elif credentials.active_key(name):
                status = "Verified and enabled"
            elif credentials.keyring.get_password(credentials.SERVICE, name+"_ACTIVE") == "no":
                status = "Waiting for a budgeted check"
            else:
                status = "Inactive. Check the key and save again."
        except Exception:
            status = "Credential store unavailable"
        roles[label] = status
    return roles


def check_all(*, pending_only=False):
    from .projects import is_second
    statuses = {}
    for name in ((SECOND,) if is_second() else (OPENROUTER,)):
        try:
            if pending_only:
                if credentials.keyring.get_password(credentials.SERVICE, name+"_ACTIVE") != "no":
                    continue
                # Prevent an invalid credential from draining requests each day.
                credentials.keyring.set_password(credentials.SERVICE, name+"_ACTIVE", "checking")
            statuses[name] = verify(name)
        except Exception as error:
            import re
            status = re.fullmatch(r"Provider returned HTTP [0-9]{3}", str(error))
            statuses[name] = (status.group() if status else
                              "local quota exhausted" if "quota exhausted" in str(error)
                              else "verification incomplete")
            if pending_only and str(error) in ("Provider quota exhausted", "Provider circuit is open"):
                credentials.keyring.set_password(credentials.SERVICE, name+"_ACTIVE", "no")
    return statuses


if __name__ == "__main__":
    # A manual diagnostic must never spend another project's Gemini budget.
    print(json.dumps(check_all()))
