# Contributing to Rock City MCP

Welcome! We accept issues and pull requests in English or Chinese. Share only material you can contribute under the [MIT License](LICENSE). Include a small synthetic example when reporting a planning error.

## Start small

- **No game required** · Run the [three-stop challenge](docs/challenges.md) in a clean client. Tell us if it confuses stop proximity with a usable service.
- **Planning** · Add a compact synthetic counterexample to [test_planning.py](app/test_planning.py) or [test_review.py](app/test_review.py). Explain which decision should change.
- **Game access** · Run one [controlled comparison](TESTING.md) on a disposable save. Include the sampling window and unresolved warnings.
- **Documentation** · Keep the English and Chinese quickstarts consistent. Test commands from a clean checkout.

## Make and verify a change

1. Use a topic branch. Read the [architecture](docs/architecture.md) and run `.\setup.cmd` (or `py -3.13 bootstrap.py`) on Windows. Python 3.12–3.14 are supported.
2. Reproduce the issue before editing. Keep new data synthetic. Avoid user-specific paths, client settings, credentials, maps, saves, game files and binaries.
3. Run `.\.venv\Scripts\python.exe check.py`. For changes to tools or configs repeat bootstrap. If the game is closed, run `.\mod\test-deploy.ps1` for installer changes.
4. For changes to C# compile against a local game installation. Record the bridge revision and separate offline evidence from any live testing. Never exercise a new mutation on the only copy of a city.
5. Explain what changed, what could still fail and how to recover. Update the handbook when behavior changes.

Use the bug template for a non-sensitive reproduction. See [Security](SECURITY.md) before sharing logs.
