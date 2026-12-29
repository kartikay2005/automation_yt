"""Start the existing worker using Project 2's private working directory."""
import argparse
import os
import sys
from .projects import SECOND


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("daily", "studio"))
    args = parser.parse_args()
    os.chdir(SECOND)
    os.environ["VIDEO_OUTPUT_DIR"] = "output"
    os.environ.pop("WORLD_IN_CONTEXT_YOUTUBE", None)
    # The worker resolves media paths at import time.
    if args.mode == "daily":
        from . import daily
        daily.main()
    else:
        from . import phase3
        sys.argv[1:] = ["--port", "8767"]
        phase3.main()


if __name__ == "__main__":
    main()
