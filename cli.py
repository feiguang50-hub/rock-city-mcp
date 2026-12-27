"""Console entry point for the isolated MCP tool installation."""

import asyncio
import sys
from pathlib import Path


def main():
    # Preserve the module layout used by the source checkout and portable build.
    sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))
    if sys.argv[1:] == ["--tutorial"]:
        import demo

        asyncio.run(demo.main())
        return
    if any(flag in sys.argv for flag in ("--help", "-h")):
        print(
            "rock-city-mcp [--demo | --read-only | --play [--focus]]\n"
            "  --tutorial   Run a synthetic client and print a route comparison, then exit.\n"
            "  --demo       Serve read-only synthetic data over MCP stdio.\n"
            "  --read-only  Observe a loaded city on Windows (default).\n"
            "  --play       Allow city edits. Add --focus for a smaller editing tool set."
        )
        return
    if sys.platform != "win32" and "--demo" not in sys.argv:
        raise SystemExit(
            "Live cities require Windows. Use --demo for MCP or --tutorial for a tour."
        )
    import server

    server.main()


if __name__ == "__main__":
    main()
