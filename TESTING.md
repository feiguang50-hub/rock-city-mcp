# Local acceptance checks

Use the portable runtime or a Python 3.12–3.14 environment with app/requirements.txt (or `.`). Run from the package root. Do not enable Python optimization during tests.

| Check | Command in portable build | What it proves |
|---|---|---|
| Offline | check.cmd | Unit tests, MCP discovery, synthetic IPC, stale session rejection, planning and partial upgrades. No game required. |
| Handshake | setup.cmd | Regenerates twelve configs, starts all four modes, checks resource and prompt discovery and read-only refusal. A deliberate city_pause rejection may log a warning. |
| Live reads | runtime\python.exe -B -X utf8 app\verify_live.py | Inspect the currently loaded game, roads, transport and utilities. |
| Live MCP | runtime\python.exe -B -X utf8 app\test_maps_live.py | Read the city via observe mode, verify planning calls and PNG dimensions. Pause before the test for stable frames. |

## Source checkout

Run `.\setup.cmd` (or `py -3.13 bootstrap.py`) on Windows. It installs dependencies, checks their consistency, runs the offline suite and validates all twelve config snippets with an isolated profile. Replace `runtime` with `.venv\Scripts` in the portable commands. For the game-free tutorial on Windows or Linux run `python app/demo.py` with the dependencies installed. It exercises a real stdio session against in-memory data.

The IPC test runs two server processes, simulates an outdated bridge and a session switch, checks a second writer is denied and verifies takeover after process exit. A mock confirms protocol behavior only. Keep live tests out of CI.

## Installed wheel

Build with `uv build --wheel`. Run `python app/test_wheel.py PATH_TO_WHEEL` from the checkout with the pinned test dependencies. This test needs network access to install the server dependencies in a fresh virtual environment. It compares the embedded handbook and atlas template with their sources, starts the command outside the checkout, runs the tutorial and tests the installed server through MCP stdio. Linux covers demo. Windows also covers the default read-only, play and focus modes with a disposable profile.

## Independent JavaScript client

Use Node.js with npm from the repository root. Install the [pinned Python dependencies](app/requirements.txt) in a Python 3.12–3.14 environment. If the interpreter is outside PATH, pass its executable path after the script name.

~~~sh
npm install --prefix examples --no-save --no-package-lock --ignore-scripts --no-fund --no-audit @modelcontextprotocol/sdk@1.32.3
node examples/compare.mjs
~~~

The [second client](examples/compare.mjs) starts a fresh demo-only stdio server. It reads the guide and prompt, compares both routes, checks the unlock, rejects a stale session and verifies that the town stayed unchanged. It also compares the returned building coordinates, stops, missed homes and service status with the [offline map](docs/route-lab.html). An intentional planner change requires reviewing the differences before updating the embedded sample. This tests two SDK implementations, not the reasoning quality of two AI models.

## Route planning benchmark

Run `python examples/benchmark.py --repeat 7 --json` on Python 3.12–3.14. To reproduce the v1.4.0 baseline, copy the same script into the examples directory of a separate v1.4.0 checkout. It selects the older two-call interface there. Compare the final JSON lines for identical snapped stops and coverage results. Timings vary by machine.

A Windows run with 6,000 synthetic residential buildings, 4,096 roads, 240 existing stops and two eight-stop proposals produced the following medians over seven trials.

| Planner | Local computation | Mock bridge reads | Homes in reach, current / A / B |
|---|---:|---:|---|
| v1.4.0, two calls | 1,099 ms | 10 | 2,832 / 2,931 / 2,910 |
| Paired comparison | 81 ms | 6 | 2,832 / 2,931 / 2,910 |

This is a deterministic planner workload. It excludes game simulation, file transport, server startup and model inference. No claim about live game speed or token cost follows from these measurements.

## Street access replay

Run `python examples/street_access.py PATH_TO_DATA_JSON --radius 400` on a local export captured while paused. A new full-city export includes node IDs for the filtered street graph, active park locations and bus stops separated from other transit. Old atlases require explicit `--legacy`. Use that switch only for a bus-only snapshot. Legacy replay joins identical endpoints and cannot filter highways or road flags. Older exports use park names alone and cannot verify operating status.

The street calculation follows sampled centreline curves in either direction. It projects each building centre or stop to its nearest street within 64 m, including the lateral distance. A proposed park uses its actual candidate frontage. The search tests uncovered streets at their midpoints. Each successive gain excludes previously reached homes. The midpoint cannot guarantee a usable curb, land availability or line service. A route through the game's pedestrian network can differ considerably.

## Optional local replay

Use two atlas data.json files for the same city containing bus stops only. The atlas format does not retain transport types. The first file supplies the residential cohort. The second supplies replacement stops. Optionally append minX minZ maxX maxZ in metres.

~~~powershell
.\runtime\python.exe -B -X utf8 app\test_workflow.py before\data.json after\data.json
~~~

The temporary peer is isolated from the game. The client calls city_coverage through MCP. Live planning uses bus lines only. Avoid sharing real snapshots without reviewing their contents.

## Blank-context trial

1. Start a new client with just the observe config. Provide no shell, previous chat, coordinates, asset IDs or helper scripts. Ask for a city diagnosis with supporting data. Require city_start to identify the current city and mode.
2. Ask for bus coverage and two options for the largest gap. Check the tool output against the map. Homes outside the selected box do not count. Check whether the model names its distance metric and flags missing capacity data. In the paused demo at 40 m, direct distance yields 5 and 7 homes. Street distance yields 4 and 6. Neither result measures trips. With the street metric and destination [100,0], A connects three homes beyond walking range and B connects zero. One other home can already walk to that point. Check the same budget in both directions.
3. On a disposable save only, switch to play. Set a spending ceiling, an initial reserve and a short run duration. Require pause, a separate checkpoint, one small preview, one commit, a bounded run and a final pause. Reconcile cash and newly assigned IDs. Recheck city_lines if transport changed.
4. Stop if an operation is ambiguous. Verify the new state without retrying. Record actual tool calls, timing, failures and any need for outside assistance.

Readiness for other clients requires a real independent trial. Mock tests do not measure agent judgement, game-side collision checks or passenger routing.

## Packaging

Run `python package_local.py --source-only` from a clean checkout to create a source ZIP and SHA-256 sidecar in `dist/`. This requires Git and the standard library only.

From a clean local Git checkout with a reviewed runtime, Bridge 4.7 DLL and 4.6 rollback DLL staged locally, run Python on package_local.py. It exports tracked files from HEAD and separately builds a Windows portable archive. Inspect the checksums and extract to a new directory for testing. No upload step is included.

## Bridge 4.7 vehicle sampling

Run `python app/test_maps_live.py` while paused. Confirm the motion sample uses the same frame as the road data, and that unmatched counts never exceed observations. On a disposable save, compare a single observation with `city_watch(wait=true, seconds=24, report="plan")`. Check that the distinct frame count grows, that a stopped bus alone cannot create a cluster and that overlap counts never exceed either input. Bridge 4.6 should omit motion and still report density. A successful build or simulated data test cannot establish game-side vehicle attribution.

## Bridge 4.6 and 4.7 checks on a disposable save

1. Capture city_expansion twice with compare=false and true. Confirm matching owned boundary counts at the paused frame. Check the region map against known links. Requery all prices after a purchase.
2. Checkpoint before city_repair. Use the inspected ID, build index, cost and frame. Check a stale quote is refused, a successful repair leaves the inspection list and service links remain intact. Do not induce damage just to run this test.
3. Record individual storage and truck counts around city_waste_cycle. Compare aggregate stock, active unloading flags and garbage warnings. A lower count at one site may be a transfer to another site. Verify `restored.emptying` is false for a transfer the tool started and stopped. Confirm this independently via city_waste. Follow with city_watch(wait=true, report="waste", seconds=20) and check different buildings do not share a warning streak. Check the simulation stopped and explicitly end unwanted transfers before saving.
