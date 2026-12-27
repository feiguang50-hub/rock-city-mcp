"""Create private local artifacts from tracked source and separately staged dependencies."""

import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import zipfile

BASE = Path(__file__).resolve().parent


def git(*args):
    return subprocess.check_output(["git", *args], cwd=BASE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-only", action="store_true", help="No game or portable runtime required"
    )
    args = parser.parse_args()
    if git("status", "--porcelain"):
        raise SystemExit("Commit reviewed sources before packaging")
    version = re.search(
        r'package="([0-9a-z.-]+)"', (BASE / "app/server.py").read_text(encoding="utf8")
    )[1]
    name = f"RockCity-MCP-{version}"
    out = BASE / "dist"
    out.mkdir(exist_ok=True)
    source = out / f"{name}-source.zip"
    kit = out / f"{name}-win-x64.zip"
    tracked = git("ls-files", "-z").decode().strip("\0").split("\0")
    for path in tracked:
        file = Path(path)
        if any(
            part.lower() in {"runtime", "config", "dist", ".venv", "saves", "__pycache__"}
            or part.lower().startswith((".env", "backup-"))
            for part in file.parts
        ):
            raise ValueError(path)
        if file.suffix.lower() not in {
            ".py",
            ".cs",
            ".cmd",
            ".ps1",
            ".md",
            ".yml",
            ".html",
            ".mjs",
            ".svg",
            ".txt",
        } and path not in {".gitignore", ".gitattributes", "pyproject.toml", "LICENSE"}:
            raise ValueError(path)
        if (BASE / path).is_symlink() or (BASE / path).is_dir():
            raise ValueError(path)
    git("archive", "--format=zip", "--output", str(source), "HEAD")
    with zipfile.ZipFile(source) as archive:
        names = {info.filename for info in archive.infolist() if not info.is_dir()}
        if names != set(tracked) or archive.testzip() is not None:
            raise ValueError("Source ZIP does not match the reviewed file list")
    if args.source_only:
        check = hashlib.sha256(source.read_bytes()).hexdigest() + "  " + source.name
        source.with_suffix(".zip.sha256").write_bytes((check + "\n").encode("ascii"))
        print(check)
        return
    binaries = [BASE / "mod" / p for p in ("RockCityBridge4.dll", "backup-v45/RockCityBridge4.dll")]
    for f in [*binaries, BASE / "runtime/python.exe", BASE / "runtime/LICENSE.txt"]:
        if not f.is_file():
            raise FileNotFoundError(f)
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
