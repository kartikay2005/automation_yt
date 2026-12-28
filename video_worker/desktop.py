"""One-click Windows launcher: one queued topic per opening."""

import json
import msvcrt
import os
import threading
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import messagebox

from . import app
from .briefs import brief_story


BASE = Path(__file__).resolve().parents[1]
CONFIG = BASE / "topics.json"
STATE = app.ROOT / "launcher_state.json"


def read_queue():
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    topics = data.get("topics")
    seconds = data.get("seconds", 30)
    if not isinstance(topics, list):
        raise ValueError("topics.json needs a topics list")
    for item in topics:
        if isinstance(item, dict):
            brief_story(item)
        elif not isinstance(item, str) or not 3 <= len(item.strip()) <= 200:
            raise ValueError("Each topic must be a short string or a sourced editorial brief")
    if type(seconds) is not int or not 10 <= seconds <= 120:
        raise ValueError("topics.json seconds must be from 10 to 120")
    return topics, seconds


def read_state():
    if not STATE.exists():
        return {"next_index": 0}
    return json.loads(STATE.read_text(encoding="utf-8"))


def write_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
    temporary.replace(STATE)


class Desktop:
    def __init__(self, root):
        self.root = root
        self.job_id = None
        self.finished = False
        self.state = {"next_index": 0}
        root.title("World in Context Studio")
        root.geometry("760x430")
        root.configure(bg="#f6efe2")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        tk.Label(root, text="World in Context Studio", bg="#f6efe2", fg="#30323b",
                 font=("Arial", 23, "bold")).pack(anchor="w", padx=34, pady=(30, 9))
        tk.Label(root, text="One sourced topic becomes a narrated short video.",
                 bg="#f6efe2", fg="#52616d", font=("Arial", 11)).pack(anchor="w", padx=36)
        self.topic_label = tk.Label(root, text="Loading topic…", wraplength=680, justify="left",
                                    bg="#fffaf1", fg="#30323b", font=("Arial", 15),
                                    padx=19, pady=19)
        self.topic_label.pack(fill="x", padx=34, pady=(26, 20))
        self.status_label = tk.Label(root, text="Starting…", bg="#f6efe2", fg="#805d4d",
                                     font=("Arial", 13, "bold"))
        self.status_label.pack(anchor="w", padx=36)
        self.detail_label = tk.Label(root, text="", wraplength=680, justify="left",
                                     bg="#f6efe2", fg="#52616d", font=("Arial", 10))
        self.detail_label.pack(anchor="w", padx=36, pady=(8, 25))
        self.open_button = tk.Button(root, text="Open finished video", state="disabled", command=self.open_video,
                                     bg="#de785f", fg="white", font=("Arial", 11, "bold"),
                                     relief="flat", padx=18, pady=11)
        self.open_button.pack(anchor="w", padx=34)
        self.video_path = None
        root.after(250, self.start)

    def start(self):
        try:
            topics, seconds = read_queue()
            self.state = read_state()
            index = self.state.get("next_index", 0)
            if type(index) is not int or index < 0:
                raise ValueError("Invalid launcher state")
            if index >= len(topics):
                self.finished = True
                self.topic_label.config(text="All saved topics have been processed.")
                self.status_label.config(text="Queue complete")
                self.detail_label.config(text=f"Add more topics to {CONFIG} and open this app again.")
                last_video = self.state.get("last_video_path")
                if last_video and Path(last_video).is_file():
                    self.video_path = Path(last_video)
                    self.open_button.config(state="normal")
                    if os.getenv("AUTO_OPEN_VIDEO", "1") == "1":
                        self.open_video()
                return
            topic = topics[index].strip() if isinstance(topics[index], str) else topics[index]
            self.topic_label.config(text=topic if isinstance(topic, str) else topic["title"])
            self.status_label.config(text="Writing story")
            self.detail_label.config(text=f"Topic {index + 1} of {len(topics)} · keep this window open while it works")
            if self.state.get("active_topic") == topic and self.state.get("active_index") == index:
                self.job_id = self.state["active_job_id"]
            else:
                self.job_id = uuid.uuid4().hex
                self.state.update({"active_job_id": self.job_id, "active_index": index, "active_topic": topic})
                write_state(self.state)
            with app.LOCK:
                app.JOBS[self.job_id] = {"job_id": self.job_id, "status": "running", "topic": topic, "stage": "Writing story"}
            demo = os.getenv("VIDEO_DEMO_MODE") == "1"
            threading.Thread(target=app.run_job, args=(self.job_id, topic, seconds, demo), daemon=True).start()
            self.root.after(500, self.poll)
        except Exception as error:
            self.finished = True
            self.status_label.config(text="Could not start")
            self.detail_label.config(text=str(error))

    def poll(self):
        with app.LOCK:
            job = dict(app.JOBS[self.job_id])
        if job["status"] == "running":
            self.status_label.config(text=job.get("stage", "Processing"))
            self.root.after(500, self.poll)
            return
        self.finished = True
        if job["status"] == "failed":
            self.status_label.config(text="Video failed")
            self.detail_label.config(text=job.get("error", "Unknown error") + " · This topic stays in the queue.")
            return
        self.state["next_index"] += 1
        self.state["last_video_path"] = job["video_path"]
        for key in ("active_job_id", "active_index", "active_topic"):
            self.state.pop(key, None)
        write_state(self.state)
        self.video_path = Path(job["video_path"])
        self.status_label.config(text="Video ready")
        self.detail_label.config(text=str(self.video_path))
        self.open_button.config(state="normal")
        if os.getenv("AUTO_OPEN_VIDEO", "1") == "1":
            self.open_video()

    def open_video(self):
        if self.video_path and self.video_path.is_file():
            try:
                os.startfile(self.video_path)
            except OSError as error:
                self.detail_label.config(text=f"Video saved at {self.video_path}. Could not open player: {error}")

    def close(self):
        if not self.finished:
            messagebox.showinfo("Processing", "The video is still processing. Keep this window open to avoid wasting API requests.")
            return
        self.root.destroy()


def main():
    os.chdir(BASE)
    app.ROOT.mkdir(parents=True, exist_ok=True)
    lock_file = (app.ROOT / "desktop.lock").open("a+b")
    lock_file.seek(0)
    try:
        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        messagebox.showinfo("Already running", "World in Context Studio is already open.")
        return
    root = tk.Tk()
    Desktop(root)
    root.mainloop()


if __name__ == "__main__":
    main()
