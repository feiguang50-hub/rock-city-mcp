# Rock City MCP

[中文说明](README.zh-CN.md) · [Download source](https://github.com/feiguang50-hub/rock-city-mcp/releases/latest) · [Agent handbook](PLAYBOOK.md) · [MIT](LICENSE)

Rock City connects a local MCP client to **Cities: Skylines 1** on Windows. A C# mod reads the running city and submits work to the simulation thread. The agent can inspect roads, compare service coverage, place buildings, build transit lines and save a new checkpoint. Your mouse and keyboard stay free while the city is loaded.

Start with **observe** and a paused save. Ask your agent a specific question.

> If this city grows to 25,000, what should I address first? Explain the evidence and leave the city unchanged.

On main, the agent calls `city_start` and then `city_review(detail="next", target=25000)` with the returned session. On v1.4.0 use `city_horizon` and `city_review(detail="plan")` separately.

In a [live run](docs/field-report.md#one-decision-at-a-time) the best park and high school sites competed for the same lot. The agent identified a projected shortage of school places. We chose the school and checked the streets after it opened. Forty more residential buildings had an estimated walk of 400 m or less to a high school. Three short upgrades then joined two tree-lined networks.

## Connect your own city

Live play requires Windows x64, 64-bit Python 3.13, a local installation of the original Cities: Skylines, the Windows .NET Framework compiler and an MCP client with local stdio support. On main, Steam users can run this in PowerShell from a writable checkout.

~~~powershell
.\setup.cmd --game auto
~~~

If discovery fails, or on v1.4.0, replace `auto` with the quoted path to your game folder. For a synthetic demo run `.\setup.cmd` without arguments.

1. Setup creates `.venv`, installs pinned dependencies, builds the mod, generates local settings and tests against an isolated profile. **Skip `--game` for demo only.** Live modes should report `ready=false` during setup.
2. For live use, close the game and run `.\mod\deploy.ps1`. Enable **Rock City Bridge 4.7** for the development checkout or **4.6** for v1.4.0 in Content Manager, then load a city. Keep an independent save backup. [Installation and rollback](docs/setup.md).
3. On main, run `.\check.cmd --city --target 25000` to check the city through the generated observe settings. This command leaves the simulation unchanged.
4. Merge one generated entry from `config/` into your client and reconnect. Use `.json` for `mcpServers`, `.toml` for Codex or `.vscode.json` for VS Code. Setup leaves existing client settings alone.

| Config prefix | Tools | Writes | Start here for |
|---|---:|:---:|---|
| `demo` | 10 | No | Synthetic bus and park planning |
| `observe` | 37 | No | Your first live inspection, maps and forecasts |
| `focus` | 22 | Yes | Managing an existing city with a smaller tool list |
| `play` | 63 | Yes | Roads, utilities, zones, budgets, buses and new saves |

**Compare two bus routes in `observe`**

> Call city_start. Confirm the city and session. Use city_health and city_coverage to locate the largest bus gap. Compare two routes, check the line unlock and show the assumptions. Do not change the city.

**Test a road upgrade in `play` on a disposable save**

> Verify the city, pause and save a new checkpoint. Find a persistently busy corridor. Quote one small upgrade within my budget. Apply once, inspect partial results and compare equal traffic windows after the traffic settles. Pause again and report spending, alerts and any displaced congestion.

## Check the walk to a bus stop

A stop on the next block can be 72 metres away across the back of a building and over 430 metres away along the street. We found that case when replaying a city of 20,196 residents. Of 1,154 homes inside a 250 m circle around a stop, 189 were outside that distance by street. [Method and limits](docs/field-report.md#street-access).

On the development branch, pause the city and ask the agent to call `city_coverage(service="bus", metric="street", radius=400)` with the current session. Inspect the largest detours and check the street on the ground before changing a route. The estimate omits independent footpaths and crossing rules. The v1.4.0 release only measures direct distance.

To check a proposed stop move, add `stop=[2,12]` for the twelfth stop on line 2. This returns the homes that would lose or gain access at both 250 m and 400 m. In the [live comparison](docs/field-report.md#should-we-move-a-busy-stop), a move that helped at 400 m cost 14 homes their closer stop.

The current server can still use Bridge 4.6. The new 4.7 mod adds experimental vehicle observations to the plan report. Check `city_start.vehicle_motion` before relying on that field.

A different test found 56 homes that would lose their stop on line 1 within 400 m. Every one still had a nearby stop on another line. Look at `same_line` before moving a stop.

To compare new loops, use `city_bus_plan(metric="street", points=..., compare_points=...)` while paused. For existing routes, try `city_bus_status(line=[1,2])` with the current session. A [five-stop trial](docs/field-report.md#a-short-school-loop) added 41 homes within 250 m, but the resident passenger average rose from two at the third check to just eight at the sixth.

To see which route comes close to a particular shop, add `destination=[x,z]` to the street comparison. The walks from home to the first stop and from the last stop to the shop must fit within the same radius. [The demo](docs/challenges.md) includes a case where the route with fewer nearby homes serves more homes going to the shop. In a [live trial](docs/field-report.md#getting-to-a-shop), the planner counted 112 homes in reach. After eight checks the new line reported just five resident passengers on average.

## What fit on a school street

The regular park needed nine cells of frontage. A dog park needed five. After the smaller park opened, 60 more residential buildings were within an estimated 400 m along streets. The [live test](docs/field-report.md#testing-a-smaller-park-in-the-game) includes the cost, the activation delay and what happened to traffic.

## How it works

~~~text
Your MCP client ── stdio ── Python planners ── local files ── C# mod ── game simulation
                                 └── demo uses in-memory data
~~~

The bridge reads the running simulation and submits work on the simulation thread. No mouse automation or listening port is required. Launch, mod activation, loading and some dialogs still need the foreground. The client may send tool results to its model provider.

- **Observe first.** Direct server invocation defaults to read-only. Use `rockcity://guide` or the `play_city(goal)` prompt for session rules.
- **Protect the save.** One cooperating process holds write access after its first preview or mutation. Another can keep reading. After a timeout inspect the actual city before deciding what to do. Batches can finish partially.
- **Interpret the metrics.** Coverage counts buildings. Direct distance is the default. Density is a sampled signal. A planned link can fail game-side checks. Money is integer cents and coordinates are `[x,z]` metres.

[Setup & troubleshooting](docs/setup.md) · [Architecture](docs/architecture.md) · [Testing](TESTING.md) · [Changes](CHANGELOG.md) · [Security](SECURITY.md)

Rock City MCP is an independent community project. The [MIT license](LICENSE) covers its original code and documentation. The game and third-party dependencies retain their own terms.
