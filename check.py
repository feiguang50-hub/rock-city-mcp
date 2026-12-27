"""Run the offline suite against disposable IPC only, using the selected Python."""

import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    for test in ("test_bridge", "test_planning", "test_review", "test_access", "test_ipc", "test_workflow"):
        subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(root / "app" / (test + ".py"))],
            check=True,
            cwd=root,
        )
    print("PASS | offline suite")
