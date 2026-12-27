"""Create a self-contained, offline atlas in a fresh directory."""
from atlas import *
from access import live_edges
from pathlib import Path
import argparse,base64,json
def export(d,folder):
    folder.mkdir(parents=True,exist_ok=False)
    images={}
    for k,title in LAYERS.items():
        if k=='access' and not any(b[1]=='Elementary School' for b in d['buildings']):continue
        png=render(d,k)
        (folder/(k+'.png')).write_bytes(png)
        images[k]=[title,base64.b64encode(png).decode('ascii')]
    s=d['state']
    info=dict(city=s['city'],frame=s['frame'],end=d['end'],date=s['date'],view=d['view'],
              buildings=[b for b in d['buildings'] if useful(b)],roads=[[r[0],r[5],path(d,r)] for r in d['roads']],
              stops=[[l['number'],i+1,p] for l in d['lines'] for i,p in enumerate(l['stops'])],alerts=d['alerts'])
    if "active_parks" in d:
        info["active_parks"] = d["active_parks"]
    if "paused_capture" in d:
        info["paused_capture"] = d["paused_capture"]
    if len(d["details"]) == len(d["roads"]):
        info["street_nodes"] = [
            [segment, a, b] for segment, a, b, _ in live_edges(d["roads"], d["details"])
        ]
    info["bus_stops"] = [p for line in d["lines"] if line["type"] == "Bus" for p in line["stops"]]
    (folder/'data.json').write_text(json.dumps(info,ensure_ascii=False),encoding='utf-8')
    html=Path(__file__).with_name('atlas.html').read_text(encoding='utf-8-sig')
    html=html.replace('/*DATA*/',json.dumps([info,images],ensure_ascii=True).replace('<',r'\u003c'))
    (folder/'index.html').write_text(html,encoding='utf-8')
    print(s['city'],s['frame'],d['end'],len(images),'layers',folder.resolve())
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--grid',type=int,default=48)
    parser.add_argument('--center',type=float,nargs=2)
    parser.add_argument('--span',type=int,default=0)
    args=parser.parse_args()
    if args.output.exists():parser.error("Choose a new output directory")
    export(capture(request("state")['session'],args.center,args.span,args.grid,regional=True),args.output)
