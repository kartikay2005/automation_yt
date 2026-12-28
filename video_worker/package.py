"""Create local review package metadata from already validated artifacts."""
import json
import hashlib
from pathlib import Path
from .app import scene_boundaries, caption_track


def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_package(folder):
    folder = Path(folder).resolve()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    required = {"video.mp4", "narration.wav", "script.json", "thumbnail.png", "quality.json", "captions.srt"}
    if manifest.get("version") == 2:
        required.update({"storyboard.json", "production.json", "provider-usage.json",
                         "subtitles.srt", "sources.json"})
    elif manifest.get("version") != 1:
        raise ValueError("Unsupported review package version")
    artifacts = manifest.get("artifacts")
    checksums = manifest.get("sha256")
    if not isinstance(artifacts, dict) or not required.issubset(artifacts):
        raise ValueError("Review package is missing required artifacts")
    if not isinstance(checksums, dict) or set(artifacts) != set(checksums):
        raise ValueError("Review package is missing artifact checksums")
    for name, relative_path in artifacts.items():
        if not isinstance(relative_path, str) or relative_path != name:
            raise ValueError("Review package artifact path is invalid")
        path = (folder / relative_path).resolve()
        if path.parent != folder or not path.is_file() or file_digest(path) != checksums[name]:
            raise ValueError("Review package artifact integrity check failed")
    if not manifest.get("quality", {}).get("technical_pass") or manifest.get("review_required") is not True:
        raise ValueError("Review package validation status is invalid")
    return manifest


def write_package(folder, script, report, provider, usage=None, metadata=None, notes=None):
    folder = Path(folder)
    required = ("video.mp4", "narration.wav", "script.json", "thumbnail.png", "quality.json")
    if any(not (folder / name).is_file() for name in required):
        raise ValueError("Review package is missing an artifact")
    if script.get("format") == "editorial":
        boundaries, track = caption_track(script, folder / "narration.wav")
    else:
        boundaries = scene_boundaries(script, folder / "narration.wav")
        track = []
    if len(boundaries) != len(script["scenes"]) + 1 or any(
            end <= start for start, end in zip(boundaries, boundaries[1:])):
        raise ValueError("Invalid caption timing")

    def stamp(seconds):
        milliseconds = round(seconds * 1000)
        hours, milliseconds = divmod(milliseconds, 3600000)
        minutes, milliseconds = divmod(milliseconds, 60000)
        seconds, milliseconds = divmod(milliseconds, 1000)
        return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"

    captions, subtitles = [], []
    for index, scene in enumerate(script["scenes"]):
        text = scene.get("body") or scene.get("caption")
        if not text:
            raise ValueError("Missing scene caption")
        start, end = boundaries[index:index+2]
        captions.append(f"{index + 1}\n{stamp(start)} --> {stamp(end)}\n{text}\n")
        if track:
            continue
        words = scene["narration"].split()
        # Preserve every spoken word, dividing each scene into short, readable cues.
        for pos in range(0, len(words), 8):
            chunk = words[pos:pos+8]
            a = start + (end-start)*pos/len(words)
            b = start + (end-start)*(pos+len(chunk))/len(words)
            subtitles.append(f"{len(subtitles)+1}\n{stamp(a)} --> {stamp(b)}\n{' '.join(chunk)}\n")
    for a, b, text in track:
        subtitles.append(f"{len(subtitles)+1}\n{stamp(a)} --> {stamp(b)}\n{text}\n")
    for filename, cues in (("captions.srt", captions), ("subtitles.srt", subtitles)):
        temporary = folder / (filename + ".tmp")
        temporary.write_text("\n".join(cues), encoding="utf-8")
        temporary.replace(folder / filename)
    storyboard = {"title": script["title"], "sources": script.get("sources", []),
                  "timing": "estimated from speech marks or audio pauses",
                  "scenes": [{**scene, "start_seconds": boundaries[index],
                              "end_seconds": boundaries[index + 1]}
                             for index, scene in enumerate(script["scenes"])]}
    evidence = {"date": script.get("date"), "as_of": script.get("as_of"),
                "source_comparison": script.get("source_comparison"),
                "sources": script.get("sources", []), "facts": (notes or {}).get("facts", []),
                "scenes": [{"scene": n, "source": scene.get("source"), "narration": scene["narration"]}
                           for n, scene in enumerate(script["scenes"], 1)],
                "requires_editorial_review": True}
    for name, contents in (("storyboard.json", storyboard), ("production.json", metadata or {}),
                           ("sources.json", evidence),
                           ("provider-usage.json", usage if usage is not None else [])):
        temporary = folder / (name + ".tmp")
        temporary.write_text(json.dumps(contents, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(folder / name)
    filenames = (*required, "captions.srt", "subtitles.srt", "sources.json", "storyboard.json",
                 "production.json", "provider-usage.json")
    if (folder / "narration.provider.json").is_file():
        filenames += ("narration.provider.json",)
    if (folder / "preview.jpg").is_file():
        filenames += ("preview.jpg",)
    manifest = {
        "version": 2, "title": script["title"], "sources": script.get("sources", []),
        "description": "Sources:\n" + "\n".join(source["url"] for source in script.get("sources", [])),
        "hashtags": {"history": "#History #Shorts", "news": "#News #Shorts",
                     "politics": "#Politics #Shorts"}.get(script.get("category"), "#Education #Shorts"),
        "artifacts": {name: name for name in filenames},
        "sha256": {name: file_digest(folder / name) for name in filenames},
        "narration_provider": provider, "quality": report,
        "asset_provenance": "Locally rendered editorial artwork",
        "provider_usage": usage if usage is not None else [],
        "caption_timing": "estimated from speech marks or audio pauses",
        "review_required": True,
    }
    temporary = folder / "manifest.json.tmp"
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(folder / "manifest.json")
