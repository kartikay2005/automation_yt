"""Interactive account setup. No job actions, uploads or scheduled publication."""
import json
import os
from pathlib import Path
from tkinter import Tk, filedialog, messagebox
from urllib.error import HTTPError

from . import youtube


def main():
    root = Tk()
    root.withdraw()
    title = "Connect YouTube"
    try:
        path = filedialog.askopenfilename(parent=root, title="Choose the Google Desktop app JSON file",
                                          initialdir=str(Path.home() / "Downloads"),
                                          filetypes=[("OAuth client", "*.json")])
        if not path:
            return
        if Path(path).resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            messagebox.showerror(title, "Move the client file outside the project folder and try again.", parent=root)
            return

        def confirm(name, channel_id):
            return messagebox.askyesno(title,
                f"Use this YouTube channel?\n\n{name}\n{channel_id}\n\n"
                "This saves the connection in Windows Credential Manager and replaces any previous "
                "channel connection. Uploads still require approval and authorization.", parent=root)

        # The switch lasts only for this setup process. The studio stays disabled.
        os.environ["WORLD_IN_CONTEXT_YOUTUBE"] = "1"
        if youtube.authorize(path, confirm):
            messagebox.showinfo(title, "Channel connected. No videos were uploaded or scheduled.", parent=root)
    except HTTPError as error:
        messagebox.showerror(title, f"Google returned HTTP {error.code}. Check that YouTube Data API v3 is "
                              "enabled and the channel owner is a test user for this project.", parent=root)
    except (OSError, json.JSONDecodeError):
        messagebox.showerror(title, "Check the Desktop app file and your network connection.", parent=root)
    except (RuntimeError, ValueError) as error:
        messagebox.showerror(title, str(error), parent=root)
    except Exception:
        messagebox.showerror(title, "Could not verify or save this connection. Check Windows Credential Manager.",
                             parent=root)
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
