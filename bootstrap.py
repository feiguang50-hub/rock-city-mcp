"""Set up a Windows source checkout without contacting the game or changing client profiles."""

import argparse
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"


def steam_libraries(root):
    yield root
    index = root / "steamapps/libraryfolders.vdf"
    if index.is_file():
        for line in index.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            match = re.fullmatch(r'\s*"path"\s+"([^"]+)"\s*', line)
            if match:
                yield Path(match[1].replace("\\\\", "\\"))


def find_game():
    import winreg

    candidates = []
    if os.environ.get("CITIES_SKYLINES_DIR"):
        candidates.append(Path(os.environ["CITIES_SKYLINES_DIR"]))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam, _ = winreg.QueryValueEx(key, "SteamPath")
    except OSError:
        steam = Path(os.environ["ProgramFiles(x86)"]) / "Steam"
    for folder in steam_libraries(Path(steam)):
        candidates.append(folder / "steamapps/common/Cities_Skylines")
    matches = {p.resolve() for p in candidates if (p / "Cities.exe").is_file()
               and (p / "Cities_Data/Managed/ICities.dll").is_file()}
    if len(matches) != 1:
        raise ValueError("No unique Steam installation found. Supply --game with the full Cities_Skylines path.")
    return matches.pop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--game", type=Path, help="Compile the mod from your game folder. Use auto for Steam."
    )
    args = parser.parse_args()
    if sys.platform != "win32" or not ((3, 12) <= sys.version_info[:2] < (3, 15)) or sys.maxsize < 2**32:
        parser.error("Use 64-bit Python 3.12-3.14 on Windows.")
    if args.game == Path("auto"):
        try:
            args.game = find_game()
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    if args.game and not (args.game / "Cities_Data/Managed/ICities.dll").is_file():
        parser.error("Missing ICities.dll. Supply the Cities_Skylines game folder.")
    if not PYTHON.exists():
        venv.create(ROOT / ".venv", with_pip=True)

    def run(*command, **kwargs):
        subprocess.run([PYTHON, "-B", "-X", "utf8", *command], cwd=ROOT, check=True, **kwargs)

    run("-c", "import sys; assert (3, 12) <= sys.version_info[:2] < (3, 15) and sys.maxsize > 2**32")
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
