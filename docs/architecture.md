# From a question to a city change

| Layer | Source | Responsibility |
|---|---|---|
| MCP surface | [server.py](../app/server.py), [configure.py](../app/configure.py) | Select modes, validate inputs, expose the handbook and register tools |
| Planning | [assistant_tools.py](../app/assistant_tools.py), [planning.py](../app/planning.py), [access.py](../app/access.py) | Compare service coverage, align sites and prepare upgrades |
| Time and region | [review.py](../app/review.py), [horizon.py](../app/horizon.py), [metro.py](../app/metro.py) | Traffic samples, utility peaks, regional links and waste dispatch |
| Map | [atlas.py](../app/atlas.py), [export_maps.py](../app/export_maps.py) | Render spatial data locally and export private snapshots |
| Transport | [city.py](../app/city.py), [background.py](../app/background.py) | Session-bound file IPC, time limits, saves and simulation windows |
| Mod | [Bridge.cs](../mod/Bridge.cs), [RoadEdit.cs](../mod/RoadEdit.cs), [Maintenance.cs](../mod/Maintenance.cs), [Motion.cs](../mod/Motion.cs) | Simulation-thread work, game checks and actual mutations |
| Tutorial | [demo_city.py](../app/demo_city.py), [demo.py](../app/demo.py) | In-memory read data and a real stdio MCP client |

## Vehicle observations

The 4.7 `motion` command reads state, roads and vehicle counts in one simulation action. It samples spawned lead motor vehicles of type Car, excluding parking and deleted entries. For most vehicles it checks the current path position against the physical centreline with a tolerance of road half-width plus 4 metres. A stopped line bus instead needs one unambiguous stop-bearing road midpoint within 20 metres. Missing or ambiguous matches increase the unmatched count. No vehicle IDs or individual trajectories are exported.

The per-segment columns are ID, non-buses, nearly stationary non-buses, stationary non-buses with a positive block counter, buses, and stopped line buses. The stationary threshold is a squared velocity below 0.01 in engine units. A cluster requires three stationary non-buses in the same sample. This can happen at a red light. The server deduplicates frames and skips streets whose endpoints or IDs changed during sampling. Vehicle samples can include roads outside the reported city area.

## A road change

1. The client discovers tools and calls `city_start`. The session identifies a loaded city. The mod generates a new identifier when loading.
2. A planning tool combines reads. The client selects a corridor and asks for a preview. The first write-class request checks the bridge revision and takes a process-lifetime Windows file lock. This includes previews because they can replace an earlier quote.
3. Python writes a unique temporary request and renames it into the bridge directory. The mod checks session and deadline and schedules work on the simulation thread. The client polls for the matching response. No HTTP service is involved.
4. Apply carries the quoted ticket and budget. Check completed segments, changed IDs and actual spend. Multi-segment edits may stop partway. A missing response cannot establish that the game rejected the action.
5. Let traffic repopulate changed roads. Compare equal windows, call out missing observations and preserve the prior save.

The lock coordinates clients that use this transport. It grants no protection against arbitrary local code. A simulation window or transfer may outlive the initiating process. Inspect the city after taking over.

## Extending the bridge

Keep purely geometric decisions in Python so synthetic data can exercise them. A new game-side mutation needs identity and cost checks at the point of execution. Register read-only tools explicitly and test their absence from write-only paths. Keep stdout for MCP messages. Use stderr for diagnostics without local paths or city dumps.
