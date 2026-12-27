"""Set up a Windows source checkout without contacting the game or changing client profiles."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--game", type=Path, help="Also compile the mod using a local game installation."
    )
    args = parser.parse_args()
    if sys.platform != "win32" or sys.version_info[:2] != (3, 13) or sys.maxsize < 2**32:
        parser.error("Use 64-bit Python 3.13 on Windows.")
    if not PYTHON.exists():
        venv.create(ROOT / ".venv", with_pip=True)

    def run(*command, **kwargs):
        subprocess.run([PYTHON, "-B", "-X", "utf8", *command], cwd=ROOT, check=True, **kwargs)

    run("-c", "import sys; assert sys.version_info[:2] == (3, 13) and sys.maxsize > 2**32")
    run("-m", "pip", "install", "--only-binary=:all:", "-r", "app/requirements.txt")
    run("-m", "pip", "check")
    if args.game:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-File",
                ROOT / "mod/build.ps1",
                "-Game",
                args.game.resolve(strict=True),
            ],
            cwd=ROOT,
            check=True,
        )
    run("app/configure.py")
    with tempfile.TemporaryDirectory() as profile:
        env = dict(os.environ, LOCALAPPDATA=profile)
        run("check.py", env=env)
        run("app/doctor.py", env=env)
        if (Path(profile) / "RockCityBridge").exists():
            raise RuntimeError("Unexpected IPC files during offline checks")
    print("Ready. Choose config/demo.* to explore or config/observe.* for a loaded city.")
    print("Offline checks intentionally report ready=false for live modes.")


if __name__ == "__main__":
    main()
