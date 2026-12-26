"""Disposable IPC peer. The real game is neither required nor addressed."""
import asyncio,json,tempfile
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from configure import config

async def peer(root,seen):
    while True:
        for f in root.glob("*.req"):
            sid,deadline,cmd,*args=f.read_text(encoding="ascii").split("|")
            assert sid=="a"*32
            seen.append((cmd,args))
            if cmd=="state":
                reply=dict(version=4,revision=4,session=sid,city="测试城市",paused=True,forced=False,frame=100)
            elif cmd=="buildpreview" and args==["road,0.00,0.00,80.00,0.00"]:
                reply=dict(ticket="b"*32,total_cents=40000,items=[])
            elif cmd=="buildapply" and args==["b"*32,"40000"]:
                reply=dict(stop=None,spent_cents=40000,completed=[dict(segment=123)])
            else:
                reply=dict(error="Unexpected command")
            f.unlink()
            temp=f.with_suffix(".tmp")
            temp.write_text(json.dumps(reply),encoding="utf-8")
            temp.rename(f.with_suffix(".json"))
        await asyncio.sleep(.01)

async def run():
    with tempfile.TemporaryDirectory() as local:
        root=Path(local)/"RockCityBridge"
        root.mkdir()
        (root/"session").write_text("a"*32)
        seen=[]
        task=asyncio.create_task(peer(root,seen))
        try:
            params=StdioServerParameters(**config("play"),env={"LOCALAPPDATA":local})
            async with stdio_client(params) as streams, ClientSession(*streams) as c:
                await c.initialize()
                async def call(name,**data):
                    response=await c.call_tool(name,data)
                    assert not response.isError,response
                    return json.loads(response.content[0].text)
                start=await call("city_start")
                assert start["ready"] and start["state"]["city"]=="测试城市"
                sid=start["session"]
                q=await call("city_build_preview",session=sid,items=[dict(kind="road",start=[0,0],end=[80,0])])
                result=await call("city_build_apply",session=sid,ticket=q["ticket"],max_cents=q["total_cents"])
                assert result["completed"][0]["segment"]==123
                (root/"session").write_text("c"*32)
                stale=await c.call_tool("city_pause",dict(session=sid,paused=False))
                assert stale.isError and "Session changed" in str(stale.content)
                assert [cmd for cmd,args in seen]==["state","buildpreview","buildapply"]
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
        print("PASS | isolated mock IPC | start, preview, apply, stale session blocked")
if __name__=="__main__":asyncio.run(run())
