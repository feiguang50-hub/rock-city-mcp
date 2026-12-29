# Changes

## 1.5.0 · 2026-12-29

### Compatibility & setup
- Relaxed Python requirement from `3.13`-only to `>=3.12,<3.15` and dependency constraints in `pyproject.toml` to compatible ranges (`mcp>=1.25,<2`, `pillow>=11,<14`, `pydantic>=2.10,<3`). `app/requirements.txt` remains pinned for reproducible `setup.cmd` installs.
- `setup.cmd` now automatically falls back from Python 3.13 to 3.12 or `py -3`.
- Use `setup.cmd --game auto` to detect Steam installations and `check.cmd --city --target 25000` for a read-only check of the generated client settings.
- CI now verifies installation and wheel execution on Python 3.12, 3.13 and 3.14.

### Planning, street access & review
- Request one priority with `city_review(detail="next", target=25000)` or after a bounded run with `city_watch(wait=true, report="next", seconds=18, goal=25000)`. The suggestion itself issues no quote or construction order.
- Compare direct distances and connected street access for bus stops, schools and parks with `city_coverage(..., metric="street")`, `city_nearby`, `city_bus_plan` (including `compare_points` and `destination`) and `city_bus_status` (for one or up to twelve lines).
- Shared road, stop and residential data speeds up paired route comparisons. See the [reproducible benchmark](TESTING.md#route-planning-benchmark).
- Rank school and park sites (including unlocked 5×5 dog parks) along streets without double-counting overlapping reach, exclude parking lots and favour links between separate tree-lined roads. Check fire access with and without temporary street blockages.
- Compare removing or moving a bus stop at two radii (`250 m` and `400 m`) in one paused observation, separating `same_line` losses from all-bus losses.
- Pause before `city_shortcuts` to search street centrelines for blocked links and two-leg dead-end connections with terrain, power-crossing and optional waste-access estimates. Trace built chains via `city_chain_plan(..., inspect=true)`.
- Export street endpoints and typed bus stops for [local replay](TESTING.md#street-access-replay).

### Operations, waste & Bridge 4.7
- Inspect individual landfills in `city_dispatch` and track collection warnings per building with `city_watch(wait=true, report="waste")`.
- `city_waste_cycle` now holds new transfers while any building has a garbage warning, samples roughly every two seconds (requesting an early pause at four warnings) and returns newly started transfers to collection after a verified, unforced stop by default (pass `keep_emptying=true` to keep draining).
- Inspect damaged and abandoned buildings while paused by a prompt; split combined building flags in health summaries and list `abandoned_alerts` separately from rebuild quotes.
- Bridge 4.7 adds experimental per-road vehicle observations (`vehicle_motion`) to plan reports. The server remains compatible with Bridge 4.6, where these fields are omitted. Local rollback uses `mod/backup-v46`.
- Observe mode now returns a shorter handbook and prompt restricted to its available tools.

## 1.4.0 · First public release · 2026-12-27

- Published the Python MCP server, Bridge 4.6 C# sources, documentation and synthetic tutorial under the [MIT License](LICENSE).
- Start the three-stop route comparison without a game, then connect to a loaded city on Windows through observe, focus or play.
- Includes a bilingual route lab, [a 20,000-resident field report](docs/field-report.md) and [reproducible agent challenges](docs/challenges.md).
- Existing Bridge 4.6 users can keep their installed mod. Regenerate any client paths that changed.

## 1.4.0-rc.3 · Private candidate

- Run the terminal tour or start an MCP server through uvx or a local Python wheel. The game mod is still a separate Windows build.
- Preserve the virtual environment executable path for clients on systems with symlinked Python interpreters.
- Exercise the installed console command from an empty working directory in CI. Reject a standalone --focus flag to make editing permissions explicit.

## 1.4.0-rc.2 · Private candidate

- Compare two realistic coverage trade-offs in one eight-building synthetic district. Inspect the bilingual [offline replay](docs/route-lab.html) or query the live demo server.
- Check the tutorial through separate Python and JavaScript SDK clients. CI compares the recorded map data with fresh planner responses.
- Clarify locked bus lines and remove premature construction instructions from route planning.

## 1.4.0-rc.1 · Private candidate

Pairs with Rock City Bridge 4.6. Existing matching game installations can stay in place. Regenerate client snippets after changing the checkout.

- Added a ten-tool, read-only synthetic town and a runnable MCP tutorial.
- Added one-command Windows source setup, twelve config snippets, an isolated installation test and a source-only archive with SHA-256 verification.
- The first preview or mutation now checks the game bridge revision and holds exclusive write access until the server exits. Stop the previous writer before switching clients.
- Added offline Windows and Linux checks, a bilingual quickstart and three agent challenges.

## 1.4.0-beta.1

Regional planning, garbage transfer decisions and in-place repair of eligible damaged facilities. See the [20,000-resident playthrough](docs/field-report.md) for observed outcomes and limitations.
