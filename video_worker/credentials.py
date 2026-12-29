"""Keep API keys in the current user's Windows Credential Manager."""

import argparse
import os

from . import prepare_keyring

prepare_keyring()
import keyring


SERVICE = "stickman-video-automation"
NAMES = {"GEMINI_API_KEY", "GEMINI_SECONDARY_API_KEY", "OPENROUTER_API_KEY",
         "GROQ_API_KEY", "SPEECHIFY_API_KEY"}


def get_secret(name):
    from .projects import is_second
    if name == "GEMINI_API_KEY" and is_second():
        name = "GEMINI_SECONDARY_API_KEY"
    if name not in NAMES:
        raise ValueError("Unknown credential name")
    return os.getenv(name) or keyring.get_password(SERVICE, name)


def active_key(name):
    """Extra roles are opt-in and bound to the exact key that passed testing."""
    import hashlib
    if name not in ("GEMINI_SECONDARY_API_KEY", "OPENROUTER_API_KEY"):
        raise ValueError("Unknown additional provider")
    value = get_secret(name)
    if value and keyring.get_password(SERVICE, name+"_ACTIVE") == hashlib.sha256(value.encode()).hexdigest():
        return value
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("save-env", "check"))
    parser.add_argument("name", choices=sorted(NAMES))
    args = parser.parse_args()
    if args.action == "save-env":
        value = os.getenv(args.name)
        if not value:
            parser.error(f"Set {args.name} in this process environment first")
        keyring.set_password(SERVICE, args.name, value)
        print(f"Stored {args.name} in Windows Credential Manager")
    else:
        print(f"{args.name}: {'available' if get_secret(args.name) else 'missing'}")


if __name__ == "__main__":
    main()
