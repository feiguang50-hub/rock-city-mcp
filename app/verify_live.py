"""Read-only live acceptance checks. Does not start or unpause Cities."""
import json
from city import request
from background import overview

def main():
    start=request("state")
    sid=start["session"]
    if start.get("revision",0)<1:
        raise RuntimeError("Version 4.1 not active")
    def read(c,*a):
        return request(c,*a,expected=sid)
    if start.get("revision",0)<5:raise RuntimeError("Need 4.5")
    assert any(row[1]=="Basic Road" for row in read("roadtypes")["types"])
    waste=read("waste")["sites"]
    shore=read("shore")
    assert all(t["stored"]>=0 and t["capacity"]>=0 for t in waste)
    assert all(t["segments"]>=0 for t in shore["sites"])
    originals={"Water Outlet","Water Treatment Plant","Water Pumping Station"}
    known={t[0] for t in read("utilities")["sites_and_alerts"] if t[1] in originals}
    assert known <= {t["id"] for t in shore["sites"]}, "Missing built shoreline assets"
    assert any(t["shore"] for t in shore["catalog"]), "No shoreline assets detected"
    landfills={t[0] for t in read("services")["facilities"] if t[1] in ("Landfill Site","Combustion Plant")}
    assert landfills <= {t["id"] for t in waste}
    data=overview(sid)
    assert 0<=data['traffic_flow']<=100
    assert len(data["budgets"]["electricity"])==2
    tiles=read("tiles")["tiles"]
    assert len(tiles)==25 and len({t[0] for t in tiles})==25
    save=read('savestatus')
    ids=[r[0] for r in read('roads')['segments'][:64]]
    roads=read("roadinfo",*ids)["roads"] if ids else []
    assert len(roads)==len(ids)
    bus=any(l['type']=='Bus' for l in data["lines"])
    stops=read("busstops",*ids)["candidates"] if bus and ids else []
    end=read("state")
    if start['paused'] and end["frame"]!=start["frame"]:
        raise RuntimeError("Frame moved during read-only checks")
    print(json.dumps(dict(city=end["city"],population=end["population"],paused=end["paused"],
        traffic=data['traffic_flow'],power=end['power_raw'],lines=len(data['lines']),
        roads=len(roads),curbs=len(stops),tiles=len(tiles),saving=save['busy'],
        waste=len(waste),shore=len(shore["sites"]),alerts=len(data['warnings'])),ensure_ascii=False))

if __name__=="__main__":main()
