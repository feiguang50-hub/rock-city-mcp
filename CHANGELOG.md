# Changes

## Unreleased · 1.5.0.dev9

- Use `setup.cmd --game auto` for Steam and `check.cmd --city --target 25000` for a read-only check of the generated client settings.
- Request one priority with `city_review(detail="next", target=25000)` or after a bounded run with `city_watch(wait=true, report="next", seconds=18, goal=25000)`. The suggestion itself issues no quote or construction order.
- Compare school and park sites along streets, look beyond dense blocks and favour links between separate tree-lined roads. Check fire access with and without temporary street blockages.

## 1.5.0.dev8

- Inspect damaged and abandoned buildings while the game is paused by a prompt. Refresh city_repairs after the pause clears for current repair quotes.

## 1.5.0.dev7

- Compare direct and street distances from a point to homes, workplaces and bus stops with city_nearby.
- Pass a destination to city_bus_plan or a single-line city_bus_status. Check both walks combined and compare outward and return rides.

## 1.5.0.dev6

- Pause before city_shortcuts. The planner now uses street centrelines, explains blocked links and checks one bend between dead ends. It samples terrain, flags power crossings and optionally estimates waste access.
- Inspect a built chain via city_chain_plan with inspect=true. Trace physical pieces by shared nodes, including automatic splits.

## 1.5.0.dev5

- Inspect individual landfills in city_dispatch. Track collection warnings by building with city_watch using report="waste" and wait=true.
- Changed default for city_waste_cycle. A newly started transfer now returns to collection after a verified, unforced stop. Set keep_emptying=true to supervise a longer transfer. A sample with four or more garbage warnings can end a transfer early. Recheck state after interruptions.
- Split combined building flags in health summaries. Show warnings on abandoned buildings separately from rebuild quotes.

## 1.5.0.dev4

- Compare proposed bus loops on paused streets. Check detours, transfer opportunities and the longest walk between stops before quoting a route.
- Separate same-line losses from all-bus losses when reviewing a stop move.
- Check passenger averages and unique residential reach for one line or compare up to twelve in a single call.

## 1.5.0.dev3

- Compare removing one bus stop with moving it to a nearby aligned curb. Report gains and losses at two radii from one paused observation.
- Add experimental per-road vehicle counts to plan reports on Bridge 4.7. The server still supports 4.6, where these fields are absent.
- For local deployments on main, the rollback slot is now `mod/backup-v46`. Keep the previous DLL before rebuilding.

## 1.5.0.dev2

- Compare direct distances and connected street access for stops, schools and parks with city_coverage. Check specific detours and search for missing service near unserved homes.
- Rank park sites by additional homes within 400 m along streets. Break ties by school proximity and tree-lined frontage. Avoid counting the same home twice in a sequence.
- Include unlocked 5×5 dog parks when a larger park cannot fit. Report inactive sites separately in street coverage and exclude parking lots.
- Distinguish junctions from two connected street segments. List the busiest roads excluded from automatic upgrade suggestions.
- Hold new landfill transfers while any building has a garbage warning.
- Export street endpoints and typed bus stops for [local replay](TESTING.md#street-access-replay).

## 1.5.0.dev1

- Compare two bus proposals with one optional `compare_points` argument. See net change, homes unique to either proposal and example building IDs. Existing single-route calls keep the same result structure.
- Share road, stop and residential data between proposals. Skip distant stops during exact nearest-stop searches. See the [reproducible benchmark](TESTING.md#route-planning-benchmark).
- Observe mode now returns a shorter handbook and prompt restricted to its available tools. The complete play guide remains available in the repository.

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
