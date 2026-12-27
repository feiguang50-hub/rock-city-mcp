# Connecting a client

Start with the [source quickstart](../README.md). Setup writes only inside the checkout and temporary test directories, apart from package manager caches. The separate deploy command installs the mod. Do not copy a generated config between computers.

## Start with uvx

With uv installed, run `uvx --python 3.13 --from . rock-city-mcp --tutorial` in the repository. This is a self-contained smoke test and exits after comparing two routes. For an interactive client use the example below. Use the pinned Git URL with Git installed, or replace it with the absolute path to a trusted checkout or a local Rock City wheel. Each array element is a single argument even when paths contain spaces.

~~~json
{
  "mcpServers": {
    "rockcity": {
      "command": "uvx",
      "args": ["--python", "3.13", "--from", "git+https://github.com/feiguang50-hub/rock-city-mcp.git@v1.4.0", "rock-city-mcp", "--demo"]
    }
  }
}
~~~

Run the terminal tour once with the same source path to populate the package cache. If the client cannot find uvx, give it the full executable path. Use `--read-only` instead of `--demo` to observe a loaded city on Windows. Editing requires explicit `--play`. The smaller editing mode takes both `--play` and `--focus`.

The wheel contains the Python server and handbook. The game still needs the mod compiled from the corresponding source checkout (4.7 on main, 4.6 on v1.4.0). To install the wheel without uv, create a Python 3.13 virtual environment, run `python -m pip install .` in the checkout and configure the resulting `rock-city-mcp` executable with only the mode flags. The project distributes source through [GitHub Releases](https://github.com/feiguang50-hub/rock-city-mcp/releases). No PyPI package is required.

## Select a mode

Generate snippets again after moving the repository using `.\.venv\Scripts\python.exe app\configure.py`. Restart the client after merging the relevant entry. Only one mode should be enabled per operator. For a client with separate fields, copy the executable from `command` and enter each item from `args` separately.

| Client format | Demo | Observe | Focus | Play |
|---|---|---|---|---|
| mcpServers | demo.json | observe.json | focus.json | play.json |
| Codex | demo.toml | observe.toml | focus.toml | play.toml |
| VS Code | demo.vscode.json | observe.vscode.json | focus.vscode.json | play.vscode.json |

For example, an observe server entry has this shape. Use the generated absolute paths for your checkout.

~~~json
{
  "mcpServers": {
    "rockcity": {
      "command": "X:/RockCity/.venv/Scripts/python.exe",
      "args": ["-B", "-X", "utf8", "X:/RockCity/app/server.py", "--read-only"]
    }
  }
}
~~~

For an interactive demo on Linux, install the pinned dependencies into a Python 3.13 virtual environment and run `python app/configure.py`. Choose only the demo entry. Live IPC and mod installation are Windows-only.

## Diagnosis

| Symptom | Next action |
|---|---|
| Setup passed but live modes reported ready=false | The setup profile is empty. Load a city and call city_start from the actual client. |
| No city session | Check that the game and MCP client use the same Windows account and the mod is enabled. |
| Version mismatch | The development server accepts Bridge 4.6 and 4.7. The v1.4.0 server requires 4.6. Check for duplicate enabled bridge versions. |
| Writer unavailable | Close the writer process, leave the lock file alone and inspect the city before making a fresh plan. |
| Timeout, partial batch or lost connection | Record the request ID. Inspect the affected site, state, new road IDs and save status. Resolve uncertainty before any further edits. |
| Map labels unavailable | Install a supported CJK font such as Microsoft YaHei or Noto Sans CJK. Other numeric tools remain usable. |

Run `.\.venv\Scripts\python.exe app\doctor.py` for live read-only checks after generating the settings. Its output may include your city state. The refused pause in observe is intentional.

## Install, update and undo

The default target is `%LOCALAPPDATA%\Colossal Order\Cities_Skylines\Addons\Mods\RockCityBridge4`. Close the game before changing files. Keep the previous DLL, matching server and a separate save outside the checkout.

- Run `.\mod\deploy.ps1 -VerifyOnly` to compare the local build and installed DLL. Recompiling the same source can change its hash.
- When upgrading from a known 4.6 build, preserve its exact DLL in `mod/backup-v46/RockCityBridge4.dll` before building 4.7. An unrecognized installation is preserved. Identify it before making any change. To switch builds manually, move the old mod folder outside Mods, then install the new build. Keep one active copy.
- To undo, disable the mod, close the game and restore the preserved folder and matching server. For a 4.6 build, `-Rollback` on main expects a trusted local `mod/backup-v46/RockCityBridge4.dll` and a recognized installation. The repository contains no DLLs.
- To remove, disable the mod, close the game, move its folder outside Mods and remove only the rockcity entry from the client. Reverting the software cannot undo construction. Load your earlier save for that.

In a source checkout, setup.cmd runs bootstrap.py and accepts the same --game option. After setup, check.cmd runs the offline checks. In a separately staged portable kit both commands use its bundled runtime.
