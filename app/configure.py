"""Generate local config snippets. Never write to a client profile."""

import json
import sys
from pathlib import Path

base = Path(__file__).resolve().parent.parent


def config(mode):
    args = ["-B", "-X", "utf8", str(base / "app" / "server.py")]
    if mode == "demo":
        return dict(command=str(Path(sys.executable).resolve()), args=args + ["--demo"])
    if mode not in ("observe", "play", "focus"):
        raise ValueError("Choose demo, observe, play or focus")
    args.append("--read-only" if mode == "observe" else "--play")
    if mode == "focus":
        args.append("--focus")
    return dict(command=str(Path(sys.executable).resolve()), args=args)


def generate():
    folder = base / "config"
    folder.mkdir(exist_ok=True)
    for mode in ("demo", "play", "observe", "focus"):
        item = config(mode)
        for key, ext in (("mcpServers", "json"), ("servers", "vscode.json")):
            data = {key: {"rockcity": item if key == "mcpServers" else dict(type="stdio", **item)}}
            (folder / f"{mode}.{ext}").write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        (folder / f"{mode}.toml").write_text(
            "[mcp_servers.rockcity]\n"
            + "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in item.items())
            + "startup_timeout_sec = 45\ntool_timeout_sec = 120\n",
            encoding="utf-8",
        )
    print("Config snippets:", folder)


if __name__ == "__main__":
    generate()
