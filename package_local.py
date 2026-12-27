"""Create private local artifacts from tracked source and separately staged dependencies."""

import hashlib
from pathlib import Path
import re
import subprocess
import zipfile

BASE = Path(__file__).resolve().parent


def git(*args):
    return subprocess.check_output(["git", *args], cwd=BASE)


def main():
    if git("status", "--porcelain"):
        raise SystemExit("Commit reviewed sources before packaging")
    version = re.search(r'package="([0-9a-z.-]+)"', (BASE / "app/server.py").read_text(encoding="utf8"))[
        1
    ]
    name = f"RockCity-MCP-{version}"
    out = BASE / "dist"
    out.mkdir(exist_ok=True)
    source = out / f"{name}-source.zip"
    kit = out / f"{name}-win-x64.zip"
    tracked = git("ls-files", "-z").decode().strip("\0").split("\0")
    for path in tracked:
        if path.startswith(("config/", "runtime/")) or Path(path).suffix.lower() in {
            ".crp",
            ".dll",
            ".exe",
            ".zip",
            ".jsonl",
        }:
            raise ValueError(path)
    binaries = [BASE / "mod" / p for p in ("RockCityBridge4.dll", "backup-v44/RockCityBridge4.dll")]
    for f in [*binaries, BASE / "runtime/python.exe", BASE / "runtime/LICENSE.txt"]:
        if not f.is_file():
            raise FileNotFoundError(f)
    git("archive", "--format=zip", "--output", str(source), "HEAD")
    with zipfile.ZipFile(kit, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for f in [*(BASE / p for p in tracked), *binaries, *sorted((BASE / "runtime").rglob("*"))]:
            if (
                f.is_file()
                and "__pycache__" not in f.parts
                and f.suffix not in (".pyc", ".crp", ".log")
                and f.name != "direct_url.json"
            ):
                z.write(f, f.relative_to(BASE))
    checks = []
    for f in (source, kit):
        with zipfile.ZipFile(f) as z:
            if z.testzip() is not None:
                raise ValueError("Bad ZIP")
        checks.append(hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name)
    (out / "SHA256SUMS.txt").write_text("\n".join(checks) + "\n", encoding="ascii")
    print(*checks, sep="\n")


if __name__ == "__main__":
    main()
