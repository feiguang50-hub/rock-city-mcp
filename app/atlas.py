"""Read-only map sampling. No game UI, mutation, or disk cache."""
import math,io,os
from collections import Counter
from functools import lru_cache
from city import request
from planning import is_park

def view(data,center=None,span=0):
    if center is not None:
        x,z=center
        if not 120<=span<=17280 or max(abs(x),abs(z))>8640:raise ValueError("Use [x,z] and 120-17280m span")
        return x,z,span
    if span:raise ValueError("Provide center with span")
    points=[b[2] for b in data['buildings'] if b[6] in ('Residential','Commercial','Industrial','Office')]
    if not points:points=[p for r in data['roads'] for p in r[3:5]] or [[0,0]]
    x,z=zip(*points)
    return round((min(x)+max(x))/2),round((min(z)+max(z))/2),max(600,math.ceil((max(max(x)-min(x),max(z)-min(z))+760)/100)*100)

def capture(session,center=None,span=0,grid=0,detail=True,regional=False,all_roads=False):
    def get(*a):return request(*a,expected=session)
    a=get('summary')
    s=a['state']
    if (s['version'],s['revision']) not in ((4,3),(4,4),(4,5),(4,6),(4,7)):raise ValueError('Requires Bridge 4.4')
    d=dict(state=s,roads=a['traffic']['segments'],buildings=get('footprints')['buildings'],
           links=a['alerts']['links'],alerts=[v for v in a['alerts']['sites_and_alerts'] if v[4:]!=['None','None']],
           lines=a['transit']['lines'],blocks=get('blocks')['blocks'],samples=[],details={})
    cx,cz,w=d['view']=view(d,center,span)
    if regional:
        d['tiles']=get('tiles')['tiles']
        d['waste']=get('waste')['sites']
        d['active_parks'] = [
            row[2] for row in get('services')['facilities']
            if is_park(row[1]) and 'Active' in row[4].split(', ')
        ]
    if detail:
        ids=[r[0] for r in d['roads'] if all_roads or math.dist(r[3],(cx,cz))<w*.72+r[6] or not center]
        for i in range(0,len(ids),64):
            for r in get("roadinfo",*ids[i:i+64])['roads']:d['details'][r[0]]=r
    if grid:
        if not 8<=grid<=64:raise ValueError("Grid must be 8..64")
        d['grid']=grid
        points=[(cx+((i+.5)/grid-.5)*w,cz+(.5-(j+.5)/grid)*w) for j in range(grid) for i in range(grid)]
        if any(max(abs(x),abs(z))>8640 for x,z in points):raise ValueError("Survey goes off map; use a smaller window")
        for i in range(0,len(points),32):
            d['samples']+=get('survey',*(f'{v:.1f}' for pair in points[i:i+32] for v in pair))['points']
    end=get('state')
    d['end']=end['frame']
    d['paused_capture'] = s['paused'] and end['paused']
    if s['paused'] and end['frame']!=s['frame']:raise RuntimeError('City resumed during capture, refresh')
    return d

def path(d,r):
    a,b=r[3:5]
    info=d['details'].get(r[0])
    if not info:return [a,b]
    h=math.dist(a,b)/3
    u,v=info[3:5]
    return [[(1-t)**3*a[j]+3*t*(1-t)**2*(a[j]+h*u[j])+3*t*t*(1-t)*(b[j]+h*v[j])+t**3*b[j] for j in (0,1)] for t in (0,.125,.25,.375,.5,.625,.75,.875,1)]

def distance(p,a,b):
    dx,dz=b[0]-a[0],b[1]-a[1]
    t=min(1,max(0,((p[0]-a[0])*dx+(p[1]-a[1])*dz)/(dx*dx+dz*dz or 1)))
    return math.dist(p,(a[0]+t*dx,a[1]+t*dz))

def nearby(d,p,radius):
    if not 10<=radius<=2000:raise ValueError('Radius 10-2000 metres')
    b=sorted((math.dist(p,x[2]),x) for x in d['buildings'] if useful(x) and math.dist(p,x[2])<=radius)
    stops=[q for l in d['lines'] for q in l['stops']]
    roads=[]
    for r in d['roads']:
        line=path(d,r)
        dist=min(distance(p,a,c) for a,c in zip(line,line[1:]))
        if dist<=radius:roads.append([r[0],r[5],round(dist,1),r[3],r[4]])
    blocks=[v for v in d['blocks'] if math.dist(p,v[2])<=radius]
    return dict(frame=d['state']['frame'],end_frame=d['end'],center=p,radius=radius,
      building_centers=Counter(v[6] for _,v in b),nearest_buildings=[v for _,v in b[:6]],
      alerts=[v for v in d['alerts'] if math.dist(p,v[2])<=radius][:12],
      road_count=len(roads),dense_roads=sorted(roads,key=lambda r:-r[1])[:6],
      nearest_roads=sorted(roads,key=lambda r:r[2])[:3],
      road_columns=['segment','density','approx_distance_m','from','to'],
      nearest_stop_m=round(min(math.dist(p,q) for q in stops),1) if stops else None,
      unzoned_cells=sum(len(v[4])//2 for v in blocks),block_ids=[v[0] for v in sorted(blocks,key=lambda x:math.dist(p,x[2]))[:8]])

LAYERS={'land':'城市肌理','traffic':'道路密度','transit':'公交站点','services':'公共服务','terrain':'地形高程','utilities':'水电管网','vacancy':'未划区地块','access':'小学直线距离','streets':'道路分级','region':'跨区服务'}
LAND={'Residential':('#429c86','住宅'),'Commercial':('#4286c4','商业'),'Industrial':('#e6a044','工业'),'Office':('#9078b9','办公'),'Beautification':('#8fb54f','公园')}
CIVIC={'PublicTransport':('#27777a','公共交通'),'Education':('#6673ce','教育'),'HealthCare':('#cc4f66','医疗与殡葬'),'FireDepartment':('#e68132','消防'),'PoliceDepartment':('#267fad','警务'),'Garbage':('#8a604a','垃圾处理'),'Beautification':('#78a344','公园')}
FLOW=[('#75b9ab','0 – 19'),('#bed16f','20 – 39'),('#f4c24f','40 – 59'),('#f08345','60 – 79'),('#d43b50','80 – 100')]
BUSES=['#c94162','#087f8f','#8a65c0','#dc7b22','#356ac0','#558d41']
INK='#173b42'
def useful(b):
    return b[1] not in ('Water Pipe Junction','Electricity Pole') and b[6]!='Road' and (b[6]!='Beautification' or 'park' in b[1].lower())

@lru_cache(None)
def font(size,bold=False):
    from PIL import ImageFont
    from pathlib import Path
    directory=Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts"
    for name in ("msyhbd.ttc" if bold else "msyh.ttc","msyh.ttc","simhei.ttf","simsun.ttc","NotoSansCJK-Regular.ttc"):
        try:
            face=ImageFont.truetype(str(directory/name),size)
            if bytes(face.getmask("城"))!=bytes(face.getmask("市")):return face
        except OSError:pass
    raise ValueError("Chinese map font unavailable. Install Microsoft YaHei or SimHei.")

def render(d,layer):
    from PIL import Image,ImageDraw
    cx,cz,w=d['view']
    s=d['state']
    scale=1080/w
    def xy(p):return ((p[0]-cx)*scale+540,540-(p[1]-cz)*scale)
    def inside(p):return all(0<=v<=1080 for v in xy(p))
    roads=[(r,[xy(p) for p in path(d,r)]) for r in d['roads']]
    buildings=[b for b in d['buildings'] if useful(b) and inside(b[2])]
    legend=[]
    notes=[]
    m=Image.new('RGB',(1080,1080),'#e8efea')
    g=ImageDraw.Draw(m)
    def dot(p,r,color,outline='white',width=1):
        x,y=xy(p)
        g.ellipse((x-r,y-r,x+r,y+r),fill=color,outline=outline,width=width)
    if layer=='terrain':
        n=d['grid']
        heights=[q[1] for q in d['samples']]
        low,high=min(heights),max(heights)
        lut=['#52869d','#98bec7','#c7dbcc','#cdddb0','#e6dfb2','#e6c496','#bd946b']
        raster=Image.new('F',(n,n))
        raster.putdata(heights)
        raster=raster.resize(m.size,Image.Resampling.BILINEAR)
        idx=raster.point(lambda v:(v-low)*(len(lut)-.01)/max(high-low,.01)).convert('L').convert('P')
        idx.putpalette(bytes.fromhex(''.join(x[1:] for x in lut)))
        m=idx.convert("RGB")
        g=ImageDraw.Draw(m)
        legend=[(c,f'{low+i*(high-low)/7:.0f} – {low+(i+1)*(high-low)/7:.0f} m') for i,c in enumerate(lut)]
        notes=[f'{n} × {n} 个地面采样点',f'间距 {w/n:.1f} m，双线性插值','低地颜色不代表实际水面']
    if layer=='region':
        for tile,owned,_,_,(x,z) in d['tiles']:
            if owned:
                g.rectangle([xy((x-960,z+960)),xy((x+960,z-960))],fill=['#e5f0ed','#f6ebdb','#e6edf8'][min(2,owned-1)],outline='#668483',width=2)
    step=next(v for v in (20,50,100,200,500,1000,2000,5000) if w/v<=8)
    grid=ImageDraw.Draw(m,'RGBA')
    for u in range(math.ceil((cx-w/2)/step)*step,math.ceil(cx+w/2),step):
        a=xy((u,0))[0];grid.line((a,0,a,1080),(38,75,79,32))
    for v in range(math.ceil((cz-w/2)/step)*step,math.ceil(cz+w/2),step):
        a=xy((0,v))[1];grid.line((0,a,1080,a),(38,75,79,32))
    for b in buildings:
        i,name,p,bw,bh,a,t=b
        x,y=xy(p);co,si=math.cos(a),math.sin(a)
        color=LAND.get(t,('#637a81',''))[0] if layer=='land' else '#c0d0ca'
        if layer=='terrain':continue
        if name=='Wind Turbine':
            if layer=='land':
                dot(p,3,'#637a81',None)
                for k in range(3):
                    t=math.pi*(.5+2*k/3)
                    g.line((x,y,x+10*math.cos(t),y-10*math.sin(t)),'#637a81',2)
            continue
        g.polygon([(x+scale*3.82*(u*bw*co-v*bh*si),y-scale*3.82*(u*bw*si+v*bh*co)) for u,v in ((1,1),(-1,1),(-1,-1),(1,-1))],fill=color)
    if layer=='traffic':roads.sort(key=lambda x:x[0][5])
    for edge in (True,False):
        for r,line in roads:
            name=d['details'].get(r[0],[0,''])[1]
            size=max(2,round((21 if 'Highway' in name else 13)*scale))
            c='#ffffff'
            if layer=='traffic':
                c=FLOW[min(4,r[5]//20)][0]
                size=max(3,size)+(2 if r[5]>=80 else 0)
            if layer=='streets':
                c=street_style(name)[0]
                if c!='#b6c6c2':size=max(size,5)
            if layer=='terrain':size=2
            g.line(line,fill=('#aec2bb' if edge else c),width=size+(2 if edge else 0),joint='curve')
    if layer=='land':
        legend=list(LAND.values())+[('#637a81','市政、风机与其他'),('#d43b50','建筑报警')]
        notes=['建筑按游戏占地与角度绘制','底色表示未标注区域','道路曲线按端点方向近似']
    elif layer=='streets':
        legend=list(STYLES.values())
        notes=['道路按游戏资产名称分组','林荫和树带优先着色','未列出的道路归入其他']
    elif layer=='traffic':
        legend=FLOW
        notes=['颜色表示单段道路密度','高密度不等同于堵车','数字为高密度路段编号']
        marked=[]
        for r,line in reversed(roads):
            if r[5]<80 or len(marked)>=8:break
            x,y=line[len(line)//2]
            if 40<x<1040 and 40<y<1040 and all(math.dist((x,y),q)>100 for q in marked):
                g.rounded_rectangle((x-30,y-33,x+30,y-7),6,INK)
                g.text((x,y-21),str(r[0]),font=font(15,True),fill='white',anchor='mm')
                marked.append((x,y))
    elif layer=='transit':
        lines=sorted(d['lines'],key=lambda l:l['number'])
        mask=Image.new('L',m.size);mg=ImageDraw.Draw(mask)
        for l in lines:
            for p in l['stops']:
                x,y=xy(p);r=250*scale;mg.ellipse((x-r,y-r,x+r,y+r),fill=44)
        m.paste('#208ba0',mask=mask)
        for i,l in enumerate(lines):
            c=BUSES[i%len(BUSES)]
            legend.append((c,f"{l['number']} 号线   ·   {len(l['stops'])} 站"))
            for j,p in enumerate(l['stops']):
                dot(p,10,c)
                g.text(xy(p),str(j+1),fill='white',font=font(11,True),anchor='mm')
        notes=['数字表示线路内站序','浅蓝色为站点直线 250 m','未计算实际步行路线']
    elif layer=='region':
        legend=[('#008479','跨区道路'),('#2854a1','公交站点'),('#3d9765','学校与公园'),('#ce8126','填埋场'),('#7a4989','焚烧厂'),('#d43b50','垃圾积压')]
        for line in d['lines']:
            if line['type']=='Bus':
                for p in line['stops']:dot(p,5,legend[1][0])
        for b in buildings:
            if is_park(b[1]) or any(name in b[1] for name in ('School','University')):dot(b[2],7,legend[2][0])
        for site in d['waste']:dot(site['xz'],9,legend[4 if site['processing'] else 3][0],'white',2)
        for a in d['alerts']:
            if any('Garbage' in v for v in a[4:]):dot(a[2],10,None,'#d43b50',3)
        def district(p):
            return next((i for i,owner,_,_,c in d['tiles'] if owner and all(-960<=a-b<960 for a,b in zip(p,c))),None)
        for r,line in roads:
            a,b=map(district,r[3:5])
            if a is not None and b is not None and a!=b:
                g.line(line,legend[0][0],6)
                x,y=line[len(line)//2]
                if abs(line[0][1]-line[-1][1])<12: y-=12
                g.text((x,y),str(r[5]),font=font(14,True),fill=INK,anchor='mm',stroke_width=2,stroke_fill='white')
        notes=['色块边线标出地块边界','数字为跨界路段瞬时密度','站点按实际位置标记']
    elif layer=='services':
        for t,(c,label) in CIVIC.items():
            hits=[b for b in buildings if b[6]==t]
            legend.append((c,f'{label}   ·   {len(hits)}'))
            for b in hits:dot(b[2],8,c,'white',2)
        notes=['按图内设施中心点计数','红色空心圈为建筑报警','未推算服务车辆到达时间']
    elif layer=='utilities':
        legend=[('#1687ae','供排水管'),('#d17c21','架空电线'),('#75439f','水电设施')]
        for link in d['links']:
            g.line([xy(p) for p in link[4:6]],fill=legend[0 if 'Pipe' in link[1] else 1][0],width=3)
        for b in buildings:
            if b[6] in ('Water','Electricity'):dot(b[2],5,legend[2][0])
        notes=['线段按管网节点连接','建筑间传电不显示为电线','局部供给情况用坐标查询']
    elif layer=='vacancy':
        blocks=[b for b in d['blocks'] if inside(b[2])]
        for b in blocks:dot(b[2],3 if len(b[4])<16 else 6,'#117f87' if len(b[4])<16 else '#dc803a')
        legend=[('#117f87','1 – 7 格'),('#dc803a','8 格及以上')]
        notes=[f'{len(blocks)} 个区块中心',f'共 {sum(len(b[4])//2 for b in blocks):,} 格未划区','需另查供电、供水和用地']
    elif layer=='access':
        schools=[b[2] for b in d['buildings'] if b[1]=='Elementary School']
        if not schools:raise ValueError('No vanilla Elementary School detected')
        buckets=[0]*3
        colors=['#188973','#e5ab3c','#c95346']
        for b in buildings:
            if b[6]!='Residential':continue
            dist=min(math.dist(b[2],q) for q in schools)
            idx=0 if dist<=300 else 1 if dist<=500 else 2
            buckets[idx]+=1
            dot(b[2],max(2,min(9,round(scale*6))),colors[idx],None)
        for q in schools:dot(q,8,INK,'white',2)
        legend=[(colors[i],k+'   ·   '+str(buckets[i])) for i,k in enumerate(['≤ 300 m','300 – 500 m','> 500 m'])]+[(INK,'原版小学')]
        notes=['住宅中心到最近原版小学','按直线距离统计住宅栋数','未计算学位与路网距离']
    if layer in ('land','services'):
        for a in d['alerts']:dot(a[2],11,None,'#d43b50',4)
    for u in range(math.ceil((cx-w/2)/step)*step,math.ceil(cx+w/2),step):
        x=xy((u,0))[0]
        if 60<x<1045:g.text((x,12),str(u),font=font(14),fill=INK,anchor='mt',stroke_width=2,stroke_fill='white')
    for v in range(math.ceil((cz-w/2)/step)*step,math.ceil(cz+w/2),step):
        y=xy((0,v))[1]
        if 50<y<1030:g.text((9,y),str(v),font=font(14),fill=INK,anchor='lm',stroke_width=2,stroke_fill='white')
    out=Image.new('RGB',(1440,1120),'#faf9f4')
    out.paste(m,(20,20))
    draw=ImageDraw.Draw(out)
    def text(y,t,size=19,c=INK,b=False):
        draw.text((1132,y),str(t),font=font(size,b),fill=c,anchor='lt')
    text(46,'ROCK CITY    /    '+str(list(LAYERS).index(layer)+1).zfill(2),17,'#317e74',True)
    text(90,LAYERS[layer],36,INK,True)
    text(153,s['city'][:9]+'   ·   '+s['date'],17)
    def rule(y):draw.line((1132,y,1408,y),'#c8d6cd',2)
    rule(200)
    text(227,f"{s['population']:,} 人",29,INK,True)
    text(280,f"全市交通流量   {s['traffic_flow']}%",20)
    text(316,f"图内建筑   {len(buildings):,}",20)
    rule(365)
    for i,(c,label) in enumerate(legend[:9]):
        y=396+i*40
        draw.rounded_rectangle((1132,y,1151,y+19),4,c)
        draw.text((1166,y),label,font=font(17),fill=INK,anchor='lt')
    if len(legend)>9:text(756,f'另有 {len(legend)-9} 条线路',15)
    for i,t in enumerate(notes):text(803+34*i,t,16,'#426260')
    rule(921)
    text(944,f'X →    Z ↑      网格 {step} m',16)
    text(980,f'中心  ({cx:g}, {cz:g})',16)
    text(1015,f"帧  {s['frame']}"+(f" – {d['end']}" if d['end']!=s['frame'] else ''),15)
    text(1063,'ROCK CITY MCP    /    1.4',14,'#317e74',True)
    buf=io.BytesIO();out.save(buf,'PNG')
    return buf.getvalue()


STYLES={'trees':('#188854','林荫道与树带'),'four':('#c35c33','紧凑四车道'),'large':('#9558a1','中大型道路'),'highway':('#3a6d97','高速与匝道'),'one':('#c08e2d','单行路'),'other':('#b6c6c2','普通与其他')}
def street_style(name):
    if 'Tree' in name:return STYLES['trees']
    if name=='Small 4 Lane Road':return STYLES['four']
    if name.startswith(('Large Road','Medium Road')):return STYLES['large']
    if 'Highway' in name:return STYLES['highway']
    if 'Oneway' in name:return STYLES['one']
    return STYLES['other']
