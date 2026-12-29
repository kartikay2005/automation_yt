"""Double-click on Windows to open the masked credential form without a console."""
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parent
subprocess.run([root / ".venv/Scripts/pythonw.exe", "-m", "video_worker.setup_providers"],
               cwd=root, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
