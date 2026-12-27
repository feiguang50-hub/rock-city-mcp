"""Live read-only stdio acceptance check. No disk writes or game controls."""

from doctor import *
import time, base64, io
from PIL import Image


async def test():
    params = StdioServerParameters(**config("observe"))
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(name, **args):
            result = await client.call_tool(name, args)
            assert not result.isError, result.content[0].text
            return result.content[0]

        s = json.loads((await call("city_state")).text)
        print(s["city"], s["population"], s["frame"])
        sid = s["session"]
        roads = json.loads((await call("city_roads", limit=1)).text)["segments"]
        point = roads[0][3] if roads else [0, 0]
        for name in ("city_health", "city_coverage", "city_corridors"):
            await call(name, session=sid)
        if s["paused"]:
            if s.get("revision") == 7:
                snap = json.loads((await call("city_review", session=sid, detail="plan")).text)
                motion = snap["traffic"]["motion"]
                assert snap["city"]["frame"] == s["frame"] and motion["samples"] == 1
                assert 0 <= motion["unmatched"] <= motion["vehicle_samples"]
                for row in motion["segments"]:
                    assert row["peak_blocked"] <= row["peak_still"]
                    assert row["both_frames"] <= min(row["dwell_frames"], row["cluster_frames"])
                print("Vehicle observations", motion["vehicle_samples"], motion["unmatched"])
            for service in ("park", "bus"):
                street = json.loads((await call(
                    "city_coverage", session=sid, service=service, metric="street", radius=400
                )).text)
                assert street["frame"] == s["frame"]
                assert street["covered"] <= street["straight_covered"] <= street["homes"]
                print(service, street["covered"], street["straight_covered"], street["detours"])
        for layer in ("land", "traffic", "terrain", "services"):
            t = time.monotonic()
            a = dict(center=point, span=600) if layer == "traffic" else {}
            c = await call("city_map", session=sid, layer=layer, **a)
            assert c.type == "image" and c.mimeType == "image/png"
            im = Image.open(io.BytesIO(base64.b64decode(c.data)))
            assert im.size == (1440, 1120)
            im.verify()
            print(layer, round(time.monotonic() - t, 2), flush=True)
        near = json.loads((await call("city_nearby", session=sid, point=point, radius=150)).text)
        print(near["dense_roads"][:2], near["survey"])
        end = json.loads((await call("city_state")).text)
        assert end["session"] == sid and (not s["paused"] or end["frame"] == s["frame"])
        print("PASS", end["frame"])


if __name__ == "__main__":
    asyncio.run(test())
