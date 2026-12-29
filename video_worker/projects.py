"""One fixed working directory and Gemini credential per worker process."""
from pathlib import Path
from hashlib import sha256
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SECOND = ROOT / "project2"


def is_second():
    return Path.cwd().resolve() == SECOND


def owns_article(url):
    # Ignore BBC host aliases, tracking parameters and RSS order. No shared state.
    path = urlsplit(url).path.rstrip("/")
    return (sha256(path.encode()).digest()[0] < 128) == is_second()


def machine_lock(output, name):
    # Shared hardware only. Queue, budgets and stage markers stay local.
    return (ROOT / "output" if is_second() else output) / name
