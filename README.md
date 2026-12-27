# Rock City MCP · 1.4.0-beta.1

[中文安装与操作](README.zh-CN.md) · [Agent handbook](PLAYBOOK.md) · [Local testing](TESTING.md)

Manage Cities: Skylines **1** on Windows x64 from an AI client that can start a local stdio MCP process. Rock City Bridge 4.6 runs inside the game. The Python server exchanges requests with it through local files. No server port or model key is required. The AI client may send tool results to its own provider. Use one operator at a time.

## Regional management

Call city_expansion while paused for cross-border links and district coverage. Set compare=false to skip unowned terrain scans. Use city_dispatch to review waste service, then city_waste_cycle in play to apply a single transfer decision and simulate briefly. Check for remaining emptying flags. Inspect city_repairs before quoting any in-place recovery. Save a checkpoint and recheck utilities after rebuilding. See PLAYBOOK.md for limitations.

## Growth planning

Pause and call `city_horizon(session,target=15000)` in any mode. Pass the returned baseline as previous after each simulation window. It retains peak per-resident loads and gives earlier reservations priority when still eligible. In play, pass exclude to city_zone_plan to leave room for civic sites and future road connections. See PLAYBOOK.md for limits.

## Operating modes

For existing cities, pick the optional **focus** configuration to expose only 22 tools for observation, simulation, upgrading streets, civic placement and saving. This mode can edit the city. Keep play for full construction and observe for read-only work.

Use city_review for a short pulse. Run city_watch with wait=true, report="plan" and seconds=24 to sample traffic and return a single report. Compare equal windows after allowing post-construction traffic to settle. The model sees a summary, while the server still queries the game. Do not treat payload reductions as measured token savings.

## Bridge 4.6

Pair with Bridge 4.6. Use city_bus_status before assuming a bus milestone is locked. A depot can be buildable before the line tool unlocks. city_greenways searches for connected streets by schools and parks. city_watch can return a fresh health check with wait=true for intervals of 30 seconds or less. See the handbook for startup limits and geometric checks. Maps use Chinese labels and require a supported CJK font in Windows Fonts.

## Portable Windows build

1. Extract the whole archive into a writable directory. Run `check.cmd` for an optional offline test with a disposable city simulator.
2. With the game closed, run `install-mod.cmd` if Bridge 4.6 is missing. Enable it in Content Manager and load a city. Existing 4.6 installations can stay in place.
3. Run `setup.cmd`. Pick **one** generated config under `config/`. Merge the rockcity entry into the client's existing MCP settings. Restart the connection. Regenerate and reimport after moving the folder.

| Mode | mcpServers | Codex TOML | VS Code servers |
|---|---|---|---|
| Observe · 37 tools | observe.json | observe.toml | observe.vscode.json |
| Focus · 22 tools | focus.json | focus.toml | focus.vscode.json |
| Play · 63 tools | play.json | play.toml | play.vscode.json |

Start in observe mode. It includes the spatial and diagnostic helpers. Play adds simulation control, budgets, construction and saves. Direct server invocation defaults to observe. Use the generated play config with explicit `--play` to edit. A successful handshake with ready=false means the bridge is not ready for this client yet. Read the reason returned by city_start.

**First prompt**

> Use only Rock City MCP. Call city_start. If ready, inspect city_health and city_coverage for buses. Pick a gap, compare two ways to serve it and explain the trade-off. Leave the city unchanged.

**Play prompt**

> Verify the city and pause. Save a new checkpoint. Improve bus access around the largest gap. Compare expected coverage and cost, preview and apply one plan, then run briefly and check dispatch, road traffic and utility alerts. Pause and save under a new name. Report the baseline, outcome and unresolved risks.

The server exposes the resource `rockcity://guide` and the prompt `play_city(goal)`. Clients without resource support can read PLAYBOOK.md. World coordinates are [x,z] metres. All budgets are in integer cents. Never retry an ambiguous write without checking the game.

## Source checkout

Use Windows x64, Python 3.13 and a licensed local installation of Cities: Skylines 1. From the repository root in PowerShell:

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app\requirements.txt
.\.venv\Scripts\python.exe check.py
.\mod\build.ps1 -Game "X:\SteamLibrary\steamapps\common\Cities_Skylines"
.\mod\deploy.ps1
.\.venv\Scripts\python.exe app\configure.py
.\.venv\Scripts\python.exe app\doctor.py
~~~

Use your installation path. Building needs local game assemblies and the Windows .NET Framework compiler. The installer rejects unknown existing DLLs. Back up your existing version before switching. Rollback requires a matching previous DLL in the portable kit. Source excludes binaries, runtime, generated paths, real maps and saves.

## Limits

The operator needs a loaded city. Launchers, mod activation, loading and some dialogs may need user input. Map geometry and simulated access are approximations. Roads are checked again in the game. Partial commits are possible. Read-only mode limits the tools exposed by that server process. It does not isolate other local processes with filesystem access.

Private evaluation build. No publication or redistribution license has been selected. The portable runtime includes Python and dependency notices. Review source provenance, game mod terms and third-party redistribution requirements before any public release.
