"""Offline contact sheets and isolated visual revisions of verified Kore cuts."""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from . import app, quality
from .package import verify_package


def revision(source, root):
    """Render outside the queue. Never change the approved package or its upload state."""
    manifest = verify_package(source)
    if "narration.provider.json" not in manifest["sha256"]:
        raise ValueError("The original package must include verified narration metadata")
    app.check_kore_cache(source / "narration.wav")
    script = json.loads((source / "script.json").read_text(encoding="utf-8"))
    if script.get("format") != "editorial":
        raise ValueError("Select an editorial package")
    target = Path(tempfile.mkdtemp(prefix="cut-", dir=root))
    quality.preview(script, target)
    # Only the verified original script can accompany this WAV, including
    # older packages that predate the separate spoken-text hash.
    for name in ("script.json", "narration.wav", "narration.provider.json"):
        shutil.copyfile(source / name, target / name)
    movie = target / "video.mp4"
    app.render(script, target / "narration.wav", movie, 45)
    report = quality.validate(movie, script)
    quality.thumbnail(movie, target / "thumbnail.png")
    (target / "quality.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    from .package import write_package
    write_package(target, script, report, "gemini", metadata={"preview_only": True})
    verify_package(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--brief", type=Path, help="Complete local editorial script or inbox file")
    group.add_argument("--job", help="Existing verified Kore job to preview with its original audio")
    args = parser.parse_args()
    root = app.ROOT / "quality-preview"
    root.mkdir(exist_ok=True, parents=True)
    if args.brief:
        from .briefs import brief_story
        data = json.loads(args.brief.read_text(encoding="utf-8-sig"))
        target = Path(tempfile.mkdtemp(prefix="sheet-", dir=root))
        quality.preview(brief_story(data.get("brief", data)), target)
    else:
        from .queue import default_store
        row = default_store().get(args.job)
        if not row["video_path"]:
            raise ValueError("Select a rendered job")
        target = revision(Path(row["video_path"]).parent, root)
    print(target)


if __name__ == "__main__":
    main()
