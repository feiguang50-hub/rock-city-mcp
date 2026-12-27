"""Check the standalone wheel from outside the checkout, without a live game."""

import asyncio
import os
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

from configure import base
from doctor import check_server
from mcp import StdioServerParameters


def inspect_wheel(wheel):
    metadata = tomllib.loads((base / "pyproject.toml").read_text(encoding="utf8"))["project"]
    requirements = (base / "app/requirements.txt").read_text().splitlines()
    assert set(metadata["dependencies"]) <= set(requirements)
    with zipfile.ZipFile(wheel) as archive:
        assert archive.testzip() is None
        licenses = [name for name in archive.namelist() if name.endswith(".dist-info/licenses/LICENSE")]
        assert len(licenses) == 1 and archive.read(licenses[0]) == (base / "LICENSE").read_bytes()
        for path in archive.namelist():
            if ".dist-info/" in path:
                continue
            assert path.startswith("rockcity_mcp/"), path
            assert path.endswith((".py", ".html", ".md")), path
            assert not Path(path).name.startswith("test_"), path
        for name in ("PLAYBOOK.md", "app/atlas.html"):
            assert archive.read("rockcity_mcp/" + name) == (base / name).read_bytes()
    return metadata["version"]


def test(wheel):
    version = inspect_wheel(wheel)
    with tempfile.TemporaryDirectory(prefix="rock city ") as directory:
        root = Path(directory)
        env = dict(os.environ, LOCALAPPDATA=directory)
        for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
            env.pop(name, None)
        # Install only the wheel into a fresh environment. Keep the SDK client separate.
        venv = root / "client"
        subprocess.run([sys.executable, "-m", "venv", str(venv)], cwd=root, check=True, env=env)
        bin_dir = venv / ("Scripts" if os.name == "nt" else "bin")
        python = bin_dir / ("python.exe" if os.name == "nt" else "python")
        cli = str(bin_dir / ("rock-city-mcp.exe" if os.name == "nt" else "rock-city-mcp"))
        subprocess.run(
            [python, "-m", "pip", "install", "--only-binary=:all:", "--quiet", str(wheel)],
            cwd=root,
            check=True,
        )
        subprocess.run([cli, "--tutorial"], cwd=root, env=env, check=True, timeout=90)
        for flags in (["--demo", "--play"], ["--focus"]):
            rejected = subprocess.run(
                [cli, *flags],
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                check=False,
                capture_output=True,
                timeout=30,
            )
            assert rejected.returncode != 0 and not rejected.stdout
        modes = {"demo": ["--demo"]}
        if os.name == "nt":
            modes.update(observe=[], play=["--play"], focus=["--play", "--focus"])
        for mode, args in modes.items():
            params = StdioServerParameters(
                command=cli, args=args, cwd=root, env={"LOCALAPPDATA": directory}
            )
            result = asyncio.run(asyncio.wait_for(check_server(mode, params), 60))
            assert result["package"].replace("-rc.", "rc") == version
            assert result["ready"] == (mode == "demo")
        assert not (root / "RockCityBridge").exists()
        print("PASS | installed wheel", version, *modes)


if __name__ == "__main__":
    test(Path(sys.argv[1]).resolve(strict=True))
