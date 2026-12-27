"""Disposable IPC peer. The real game is neither required nor addressed."""

import asyncio
import json
import tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from configure import config


async def peer(root, seen, version):
    while True:
        for f in root.glob("*.req"):
            sid, deadline, cmd, *args = f.read_text(encoding="ascii").split("|")
            assert sid == "a" * 32
            seen.append((cmd, args))
            if cmd == "state":
                reply = dict(
                    version=4,
                    revision=version["revision"],
                    session=sid,
                    city="测试城市",
                    paused=True,
                    forced=False,
                    frame=100,
                )
            elif cmd == "buildpreview" and args == ["road,0.00,0.00,80.00,0.00"]:
                reply = dict(ticket="b" * 32, total_cents=40000, items=[])
            elif cmd == "buildapply" and args == ["b" * 32, "40000"]:
                reply = dict(stop=None, spent_cents=40000, completed=[dict(segment=123)])
            else:
                reply = dict(error="Unexpected command")
            f.unlink()
            temp = f.with_suffix(".tmp")
            temp.write_text(json.dumps(reply), encoding="utf-8")
            temp.rename(f.with_suffix(".json"))
        await asyncio.sleep(0.01)


async def run():
    with tempfile.TemporaryDirectory() as local:
        root = Path(local) / "RockCityBridge"
        root.mkdir()
        (root / "session").write_text("a" * 32)
        seen = []
        version = {"revision": 5}
        task = asyncio.create_task(peer(root, seen, version))
        try:
            params = StdioServerParameters(**config("play"), env={"LOCALAPPDATA": local})
            async with stdio_client(params) as second, ClientSession(*second) as other:
                await other.initialize()
                async with stdio_client(params) as streams, ClientSession(*streams) as c:
                    await c.initialize()
                    mismatch = await c.call_tool("city_start", {})
                    assert not json.loads(mismatch.content[0].text)["ready"]
                    denied = await c.call_tool("city_pause", dict(session="a" * 32, paused=False))
                    assert denied.isError and "version mismatch" in str(denied.content)
                    version["revision"] = 6

                    async def call(name, **data):
                        response = await c.call_tool(name, data)
                        assert not response.isError, response
                        return json.loads(response.content[0].text)

                    start = await call("city_start")
                    assert start["ready"] and start["state"]["city"] == "测试城市"
                    assert not start["vehicle_motion"] and start["bridge"] == "4.6"
                    version["revision"] = 7
                    upgraded = await call("city_start")
                    assert upgraded["vehicle_motion"] and upgraded["bridge"] == "4.7"
                    sid = start["session"]
                    q = await call(
                        "city_build_preview",
                        session=sid,
                        items=[dict(kind="road", start=[0, 0], end=[80, 0])],
                    )
                    preview = dict(
                        session=sid, items=[dict(kind="road", start=[0, 0], end=[80, 0])]
                    )
                    read = await other.call_tool("city_start", {})
                    assert json.loads(read.content[0].text)["ready"]
                    blocked = await other.call_tool("city_build_preview", preview)
                    assert blocked.isError and "Writer unavailable" in str(blocked.content)
                    result = await call(
                        "city_build_apply",
                        session=sid,
                        ticket=q["ticket"],
                        max_cents=q["total_cents"],
                    )
                    assert result["completed"][0]["segment"] == 123
                    (root / "session").write_text("c" * 32)
                    stale = await c.call_tool("city_pause", dict(session=sid, paused=False))
                    assert stale.isError and "Session changed" in str(stale.content)
                (root / "session").write_text(sid)
                q2 = await other.call_tool("city_build_preview", preview)
                assert not q2.isError, q2
                writes = [cmd for cmd, args in seen if cmd != "state"]
                assert writes == ["buildpreview", "buildapply", "buildpreview"], writes
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        print(
            "PASS | version guard, two clients, exclusive preview, apply, stale session, writer handover"
        )


if __name__ == "__main__":
    asyncio.run(run())
