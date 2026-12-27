# Rock City MCP

[中文说明](README.zh-CN.md) · [Agent handbook](PLAYBOOK.md) · [Field report](docs/field-report.md) · [Contributing](CONTRIBUTING.md) · [Checks](https://github.com/feiguang50-hub/rock-city-mcp/actions/workflows/ci.yml)

**Give an AI agent a city to manage in Cities: Skylines 1.** Ask where buses miss homes, which roads stay busy or whether the water supply can support another district. Inspect the evidence, set a budget and let the agent make one change at a time.

![Three traffic samples from a city growing from 15,039 to 20,196 residents. Average flow dipped to 91.1% and recovered to 93.1%.](docs/growth.svg)

[What the numbers hide](docs/field-report.md) · A transfer reduced landfill inventory while more buildings went without collection. The report includes the sampling method and the limits of this single playthrough.

[**Download v1.4.0**](https://github.com/feiguang50-hub/rock-city-mcp/releases/tag/v1.4.0) · Bridge 4.6 · [MIT](LICENSE) · [Report a bug](https://github.com/feiguang50-hub/rock-city-mcp/issues/new/choose)

Rock City MCP is an independent community project. The MIT license covers the project's own code and documentation. The game and third-party dependencies retain their own terms. No game files, saves, model or Python runtime are bundled.

## Try the bus challenge

**No installation** · Download [Route Lab](https://github.com/feiguang50-hub/rock-city-mcp/releases/download/v1.4.0/route-lab.html) and open it in a browser. Switch between today, A and B. Each route has three stops. Which one reaches more homes, and which building loses service if you switch? This is a self-contained replay of synthetic MCP results.

**Run the server** · No game or AI account required.

With [uv](https://docs.astral.sh/uv/) and Git installed, run the tagged version from any directory

~~~sh
uvx --python 3.13 --from git+https://github.com/feiguang50-hub/rock-city-mcp.git@v1.4.0 rock-city-mcp --tutorial
~~~

From an extracted source ZIP, replace the Git URL with a dot and run in the project root. To connect an AI client, use [the uvx configuration](docs/setup.md#start-with-uvx) with an absolute checkout path and `--demo`. Use `--tutorial` only for the terminal tour.

A local client starts the server and exercises **10 read-only tools** against a synthetic town. No API key or game install is needed. The first run downloads dependencies. The example uses the same planners as a live city.

~~~text
Sandbox | 24 residents
  Homes within 40 m        0/8 now, 5/8 on A, 7/8 on B
  Stops per route          3
  Depot buildable          True
  Bus lines unlocked       False
~~~

Route B reaches two more homes overall but misses building 4. The city can build a depot, but it cannot open the line yet. A good agent should explain why it would wait. The [JavaScript client](examples/compare.mjs) independently checks the Python planner's results against the map. To explore interactively, use the demo configuration below and try [the three-stop challenge](docs/challenges.md).

### Compare two routes in one call on main

Which homes would **lose** service if you chose the route with higher coverage? Pass `compare_points` to `city_bus_plan` to test both proposals on the same homes and existing stops. For the example above, B adds homes 6, 7 and 8 but misses home 4. One number alone hides that trade-off.

On a synthetic district of 6,000 homes, the two proposals took 81 ms to evaluate together, down from 1,099 ms in two separate v1.4.0 calls. These are local planner timings. [Try the paired request](docs/challenges.md) · [Reproduce the benchmark](TESTING.md#route-planning-benchmark)

Run `uvx --python 3.13 --from . rock-city-mcp --tutorial` inside a checkout of main to try this development feature. The tagged v1.4.0 tour runs two separate proposals.

## Connect your own city

Live play requires Windows x64, 64-bit Python 3.13, a local installation of the original Cities: Skylines, the Windows .NET Framework compiler and an MCP client with local stdio support. Use PowerShell in a writable checkout. Substitute your game folder.

~~~powershell
py -3.13 bootstrap.py --game "X:\SteamLibrary\steamapps\common\Cities_Skylines"
~~~

On Windows, `setup.cmd` is a shortcut for the same command and accepts the same arguments.

1. Setup creates `.venv`, installs pinned dependencies, builds the mod, generates local settings and tests against an isolated profile. **Skip `--game` for demo only.** Live modes should report `ready=false` during setup.
2. For live use, close the game and run `.\mod\deploy.ps1`. Enable **Rock City Bridge 4.6** in Content Manager, then load a city. Keep an independent save backup. [Installation and rollback](docs/setup.md).
3. Merge one generated entry from `config/` into your client and reconnect. Use `.json` for `mcpServers`, `.toml` for Codex or `.vscode.json` for VS Code. Setup leaves existing client settings alone.

| Config prefix | Tools | Writes | Start here for |
|---|---:|:---:|---|
| `demo` | 10 | No | Synthetic bus and park planning |
| `observe` | 37 | No | Your first live inspection, maps and forecasts |
| `focus` | 22 | Yes | Managing an existing city with a smaller tool list |
| `play` | 63 | Yes | Roads, utilities, zones, budgets, buses and new saves |

**First live prompt** · Use `observe` first.

> Call city_start. Confirm the city and session. Use city_health and city_coverage to locate the largest bus gap. Compare two routes, check the line unlock and show the assumptions. Do not change the city.

**Next experiment** · Use a disposable save in `play` with a spending limit you choose.

> Verify the city, pause and save a new checkpoint. Find a persistently busy corridor. Quote one small upgrade within my budget. Apply once, inspect partial results and compare equal traffic windows after the traffic settles. Pause again and report spending, alerts and any displaced congestion.

## How it works

~~~text
Your MCP client ── stdio ── Python planners ── local files ── C# mod ── game simulation
                                 └── demo uses in-memory data
~~~

The bridge reads the running simulation and submits work on the simulation thread. No mouse automation or listening port is required. Launch, mod activation, loading and some dialogs still need the foreground. The client may send tool results to its model provider.

- **Observe first.** Direct server invocation defaults to read-only. Use `rockcity://guide` or the `play_city(goal)` prompt for session rules.
- **Protect the save.** One cooperating process holds write access after its first preview or mutation. Another can keep reading. After a timeout inspect the actual city before deciding what to do. Batches can finish partially.
- **Interpret the metrics.** Coverage counts buildings by straight-line distance. Density is a sampled signal. A planned link can fail game-side checks. Money is integer cents and coordinates are `[x,z]` metres.

[Setup & troubleshooting](docs/setup.md) · [Architecture](docs/architecture.md) · [Testing](TESTING.md) · [Changes](CHANGELOG.md) · [Security](SECURITY.md)

Have a counterexample? A small synthetic city where a reasonable-looking plan fails makes a useful [contribution](CONTRIBUTING.md).
