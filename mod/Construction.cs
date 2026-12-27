using System;
using System.Collections.Generic;
using System.Text;
using ColossalFramework;
using ColossalFramework.Math;
using UnityEngine;

namespace RockCity {
 static partial class Bridge {
    static NetManager Net {get{return Singleton<NetManager>.instance;}}
    static BuildingManager Buildings {get{return Singleton<BuildingManager>.instance;}}
    static EconomyManager Money {get{return Singleton<EconomyManager>.instance;}}
    const EconomyManager.Resource Resource=EconomyManager.Resource.Construction;
    static void Require(bool pass, string msg) { if(!pass) throw new InvalidOperationException(msg); }
    static string Bool(bool b) {return b?"true":"false";}
    static Vector3 Ground(string x,string z) {
        var p=new Vector3(float.Parse(x,inv),0,float.Parse(z,inv));
        Require(Math.Abs(p.x)<=8640 && Math.Abs(p.z)<=8640,"Invalid coordinate");
        p.y=Singleton<TerrainManager>.instance.SampleRawHeightSmooth(p);
        return p;
    }
    static bool Owned(Vector3 p,float pad) {return !Singleton<GameAreaManager>.instance.PointOutOfArea(p,pad);}
    static bool Live(Building b) {return (b.m_flags & (Building.Flags.Created|Building.Flags.Deleted))==Building.Flags.Created;}
    static string Survey(string[] a) {
        Require(a.Length>=5 && a.Length<=68 && a.Length%2==1,"Use 1-32 x,z pairs");
        var rows=new List<string>();
        for(int i=3;i<a.Length;i+=2) {
            Vector3 p=Ground(a[i],a[i+1]);
            bool water,sewage,power;byte pollution;
            Singleton<WaterManager>.instance.CheckWater(p,out water,out sewage,out pollution);
            Singleton<ElectricityManager>.instance.CheckElectricity(p,out power);
            rows.Add(String.Format(inv,"[{0},{1:0.00},{2},{3},{4},{5},{6}]",V(p),p.y,Bool(Owned(p,0)),Bool(water),Bool(sewage),Bool(power),pollution));
        }
        return "{\"points\":["+String.Join(",",rows.ToArray())+"]}";
    }
    static string Utilities() {
        var links=new List<string>();var sites=new List<string>();
        var segs=Net.m_segments.m_buffer;var nodes=Net.m_nodes.m_buffer;
        for(int i=1;i<segs.Length;i++){
            var s=segs[i];
            if((s.m_flags&(NetSegment.Flags.Created|NetSegment.Flags.Deleted))!=NetSegment.Flags.Created) continue;
            var svc=s.Info.m_class.m_service;
            if(svc!=ItemClass.Service.Water && svc!=ItemClass.Service.Electricity) continue;
            NetNode u=nodes[s.m_startNode],v=nodes[s.m_endNode];
            if(!Owned(u.m_position,0)&&!Owned(v.m_position,0)) continue;
            links.Add(String.Format(inv,"[{0},{1},{2},{3},{4},{5},{6},{7},{8:0.0},{9:0.0}]",i,Q(s.Info.m_cachedName),s.m_startNode,s.m_endNode,V(u.m_position),V(v.m_position),Q(u.m_flags),Q(v.m_flags),u.m_position.y,v.m_position.y));
        }
        var buffer=Buildings.m_buildings.m_buffer;
        for(int i=1;i<buffer.Length;i++){
            Building b=buffer[i];if(!Live(b)||!Owned(b.m_position,0)) continue;
            var svc=b.Info.m_class.m_service;
            if(svc!=ItemClass.Service.Water && svc!=ItemClass.Service.Electricity && b.m_problems.IsNone) continue;
            sites.Add(String.Format(inv,"[{0},{1},{2},{3},{4},{5}]",i,Q(b.Info.m_cachedName),V(b.m_position),Q(b.m_flags),Q(b.m_problems.m_Problems1),Q(b.m_problems.m_Problems2)));
        }
        return "{\"links\":["+String.Join(",",links.ToArray())+"],\"sites_and_alerts\":["+String.Join(",",sites.ToArray())+"]}";
    }
    static NetInfo Network(string kind) {
        string name=kind=="road"?"Basic Road":kind=="avenue"?"Medium Road":kind=="oneway"?"Oneway Road":kind=="ramp"?"HighwayRamp":kind=="trees"?"Basic Road Decoration Trees":kind=="pipe"?"Water Pipe":kind=="power"?"Power Line":null;
        Require(name!=null,"Unknown network");
        var n=PrefabCollection<NetInfo>.FindLoaded(name);
        Require(n!=null,"Missing "+name);
        var unlock=Singleton<UnlockManager>.instance;
        var milestone=n.GetUnlockMilestone();
        Require(unlock.Unlocked(n.m_class.m_service) && (milestone==null||unlock.Unlocked(milestone)),"Locked "+name);
        return n;
    }
    static NetTool.ControlPoint Point(NetInfo info,Vector3 p) {
        var point=new NetTool.ControlPoint();point.m_position=p;
        var nodes=Net.m_nodes.m_buffer;
        for(int i=1;i<nodes.Length;i++){
            NetNode n=nodes[i];
            if((n.m_flags&(NetNode.Flags.Created|NetNode.Flags.Deleted))!=NetNode.Flags.Created)continue;
            float dx=n.m_position.x-p.x,dz=n.m_position.z-p.z;
            if(dx*dx+dz*dz>1f)continue;
            if(info.m_class.m_service==ItemClass.Service.Road && Mathf.Abs(n.m_position.y-p.y)>=3f)continue;
            if(n.Info!=info && !(info.m_class.m_service==ItemClass.Service.Road && n.Info!=null &&
                n.Info.m_class.m_service==ItemClass.Service.Road))continue;
            point.m_node=(ushort)i;point.m_position=n.m_position;
            break;
        }
        return point;
    }
    static string Footprints() {
        var rows=new List<string>();
        var all=Buildings.m_buildings.m_buffer;
        for(int i=1;i<all.Length;i++){
            var b=all[i]; if(!Live(b)||!Owned(b.m_position,0))continue;
            rows.Add(String.Format(inv,"[{0},{1},{2},{3},{4},{5:0.0000},{6}]",i,Q(b.Info.m_cachedName),V(b.m_position),b.Width,b.Length,b.m_angle,Q(b.Info.m_class.m_service)));
        }
        return "{\"buildings\":["+String.Join(",",rows.ToArray())+"]}";
    }
    // Separating-axis test of the road corridor against oriented lots.
    static void ClearOfBuildings(Vector3 p,Vector3 q,float width,bool wire=false,bool joinedStart=false,bool joinedEnd=false) {
        var buildings=Buildings.m_buildings.m_buffer;
        var v=q-p;v.y=0;
        var dir=v.sqrMagnitude<0.01f?Vector3.right:v.normalized;
        var side=new Vector3(-dir.z,0,dir.x);
        // Existing junctions already occupy the end cap behind the node.
        float head=joinedStart?0:width,tail=joinedEnd?0:width;
        float len=(v.magnitude+head+tail)*.5f;
        for(int i=1;i<buildings.Length;i++){
            var b=buildings[i];if(!Live(b))continue;
            Vector3 r=b.m_position-p; r.y=0;
            if(wire && b.Info.m_cachedName=="Electricity Pole" && (r.sqrMagnitude<=1 || (r-v).sqrMagnitude<=1))continue;
            r-=v*.5f+dir*((tail-head)*.5f);
            float w=b.Width*4,h=b.Length*4;
            if(r.magnitude>len+width+w+h)continue;
            var x=new Vector3(Mathf.Cos(b.m_angle),0,Mathf.Sin(b.m_angle));
            var z=new Vector3(-x.z,0,x.x);
            float c=Mathf.Abs(Vector3.Dot(x,dir)),s=Mathf.Abs(Vector3.Dot(z,dir));
            if(Mathf.Abs(Vector3.Dot(r,dir))>=len+c*w+s*h-.05f ||
               Mathf.Abs(Vector3.Dot(r,side))>=width+s*w+c*h-.05f ||
               Mathf.Abs(Vector3.Dot(r,x))>=w+c*len+s*width-.05f ||
               Mathf.Abs(Vector3.Dot(r,z))>=h+s*len+c*width-.05f)continue;
            throw new InvalidOperationException("Near building "+i);
        }
    }
    class Work {
        public uint asset;
        public ushort block;
        public int offset;
        public string kind;
        public Vector3 p,q,control; public bool curved;
        public int cost;
        public ushort first,last,segment,building;
        public int production;
        public string Json(){
            return String.Format(inv,"{{\"kind\":{0},\"from\":{1},\"to\":{2},\"cost_cents\":{3},\"first\":{4},\"last\":{5},\"segment\":{6},\"building\":{7},\"production\":{8}}}",Q(kind),V(p),V(q),cost,first,last,segment,building,production);
        }
        public void Execute(bool write){
            if(kind=="wind" || kind=="tower" || kind=="civic" || kind=="shore") Site(write);
            else Line(write);
        }
        void Line(bool write) {
            var info=Network(kind);
            var a=Point(info,p);var b=Point(info,q);
            Vector3 d=b.m_position-a.m_position;d.y=0;
            Require(d.magnitude>=16 && d.magnitude<=320,"Leg length must be 16-320 m");
            Require(Owned(p,info.m_halfWidth+2)&&Owned(q,info.m_halfWidth+2),"Outside owned area");
            if(kind!="pipe" && !curved) ClearOfBuildings(a.m_position,b.m_position,info.m_halfWidth,kind=="power",
                kind!="power" && a.m_node!=0,kind!="power" && b.m_node!=0);
            var mid=new NetTool.ControlPoint();
            mid.m_position=(a.m_position+b.m_position)*.5f;
            mid.m_direction=a.m_direction=b.m_direction=d.normalized;
            if(curved){
                Require(info.m_class.m_service==ItemClass.Service.Road && Owned(control,info.m_halfWidth+2),"Invalid road control");
                Vector3 u=control-a.m_position,v=b.m_position-control;u.y=v.y=0;
                Require(u.magnitude>=16 && v.magnitude>=16 && u.magnitude+v.magnitude<=320 && Vector3.Dot(u.normalized,v.normalized)>=0,"Curve must turn at most 90 degrees");
                mid.m_position=control;mid.m_position.y=(a.m_position.y+b.m_position.y)*.5f;
                a.m_direction=u.normalized;b.m_direction=v.normalized;
                ClearOfBuildings(a.m_position,b.m_position,info.m_halfWidth);
                ClearOfBuildings(a.m_position,control,info.m_halfWidth);
                ClearOfBuildings(control,b.m_position,info.m_halfWidth);
            }
            first=a.m_node; last=b.m_node;
            int value;
            ushort f,l,s;
            var errors=NetTool.CreateNode(info,a,mid,b,new FastList<NetTool.NodePosition>(),32,
                !write,true,false,false,true,false,false,0,out f,out l,out s,out value,out production);
            if(write) {first=f;last=l;segment=s;}
            Require(errors==ToolBase.ToolErrors.None,kind+" "+errors);
            if(!write) {cost=value;Require(cost>0,"Invalid quote");}
            else Require(first!=0 && last!=0 && segment!=0,"Missing construction ids");
        }
        void Site(bool write) {
            string name=kind=="wind"?"Wind Turbine":"Water Tower";
            bool shore=kind=="shore";
            var info=shore?(asset<PrefabCollection<BuildingInfo>.LoadedCount()?PrefabCollection<BuildingInfo>.GetLoaded(asset):null):kind=="civic"?Asset(asset):PrefabCollection<BuildingInfo>.FindLoaded(name);
            Require(info!=null,"Missing "+name);
            var ai=info.m_buildingAI;
            Require(ai.CheckUnlocking() && Buildings.CheckLimits(),"Locked or building limit");
            int w=info.m_cellWidth,h=info.m_cellLength;
            float lo,hi,y,angle=0,waterLevel=0;
            if(shore){
                Require(ShoreAsset(info),"Not a shoreline water facility");
                Require(info.m_subBuildings==null || info.m_subBuildings.Length==0,"Complex water facility");
                Vector3 edge,dir;
                Require(Singleton<TerrainManager>.instance.GetShorePos(control,50,out edge,out dir,out waterLevel),"No shore within 50m");
                p=q=edge+dir.normalized*info.m_placementOffset;
                angle=Mathf.Atan2(dir.x,-dir.z);
                Require(p.y-waterLevel<=128,"Shore too high");
            }
            if(kind=="civic"){
                p=q=Locate(info,block,offset,out angle,out segment);
                Require(info.m_subBuildings==null || info.m_subBuildings.Length==0,"Complex asset");
            }
            float radius=4*Mathf.Sqrt(w*w+h*h);
            Require(Owned(p,radius+1),"Outside owned area");
            ClearOfBuildings(p,p,radius);
            Building.SampleBuildingHeight(p,angle,w,h,info,out lo,out hi,out y);
            if(shore){
                lo=Mathf.Min(waterLevel,lo);y=Mathf.Max(p.y,y);hi=y+info.m_collisionHeight;
                Require(y>waterLevel,"Submerged");
            }
            Vector3 pos=p;pos.y=y;
            Segment3 line=new Segment3();
            int value;
            var error=ai.CheckBuildPosition(0,ref pos,ref angle,waterLevel,0,ref line,out production,out value);
            Require(error==ToolBase.ToolErrors.None,"Position "+error);
            Require((pos.x-p.x)*(pos.x-p.x)+(pos.z-p.z)*(pos.z-p.z)<1,"Position shifted");
            if(shore){
                Require(production>0,"Dry or unsuitable shoreline");
                CheckSource((WaterFacilityAI)ai,pos,angle);
            }
            ulong[] sm=new ulong[(NetManager.MAX_SEGMENT_COUNT+63)/64],bm=new ulong[(BuildingManager.MAX_BUILDING_COUNT+63)/64];
            error=BuildingTool.CheckSpace(info,shore?BuildingInfo.PlacementMode.Shoreline:info.m_placementMode,0,pos,lo,hi,angle,w,h,true,sm,bm);
            Require(error==ToolBase.ToolErrors.None,"Site "+error);
            foreach(ulong mask in sm) Require(mask==0,"Network overlap");
            foreach(ulong mask in bm) Require(mask==0,"Building overlap");
            Require(value>0 && value==ai.GetConstructionCost(),"Unexpected asset price "+value);
            if(!write){cost=value;return;}
            Require(value==cost,"Price changed");
            Require(Buildings.CreateBuilding(out building,ref Sim.m_randomizer,info,pos,angle,h,Sim.m_currentBuildIndex),"CreateBuilding failed");
            if(shore)Buildings.m_buildings.m_buffer[building].m_flags |= Building.Flags.FixedHeight;
            Sim.m_currentBuildIndex++;
            Require(Money.FetchResource(Resource,value,info.m_class)==value,"Incomplete debit");
        }
    }

    class Plan {
        public string id=Guid.NewGuid().ToString("N");
        public long expiry=DateTime.UtcNow.AddMinutes(3).Ticks;
        public uint frame=Sim.m_currentFrameIndex,index=Sim.m_currentBuildIndex;
        public long cash=Money.InternalCashAmount;
        public List<Work> items=new List<Work>();
        public int total;
    }
    static Plan plan;
    static string Preview(string[] a) {
        plan=null;
        Require(Sim.SimulationPaused && a.Length>=4 && a.Length<=19,"Pause and provide 1-16 operations");
        Plan draft=new Plan();
        var rows=new List<string>();
        for(int i=3;i<a.Length;i++){
            string[] s=a[i].Split(',');
            Require(s.Length==5 || (s.Length==7 && s[0]!="civic" && s[0]!="wind" && s[0]!="tower"),"Expected kind,x,z,x2,z2");
            if(s[0]=="shore")Require(s.Length==5 && s[4]=="0" && a.Length==4,"Use one shore,asset,x,z,0");
            var job=s[0]=="shore"?new Work{kind="shore",asset=UInt32.Parse(s[1]),control=Ground(s[2],s[3])}:s[0]=="civic"?new Work{kind="civic",asset=UInt32.Parse(s[1]),block=UInt16.Parse(s[2]),offset=Int32.Parse(s[3])}:new Work{kind=s[0],p=Ground(s[1],s[2]),q=Ground(s[3],s[4])};
            if(s.Length==7){job.curved=true;job.control=Ground(s[5],s[6]);}
            try {job.Execute(false);}
            catch(Exception e){return Fail("Item "+(i-3)+": "+e.Message);}
            draft.total=checked(draft.total+job.cost);
            draft.items.Add(job); rows.Add(job.Json());
        }
        Require(Money.PeekResource(Resource,draft.total)>=draft.total,"Insufficient funds");
        plan=draft;
        return "{\"ticket\":"+Q(draft.id)+",\"total_cents\":"+draft.total+",\"items\":["+String.Join(",",rows.ToArray())+"]}";
    }
    static string Apply(string[] a) {
        Plan d=plan;
        Require(d!=null && a.Length==5 && a[3]==d.id,"No matching preview");
        plan=null;
        Require(Sim.SimulationPaused && d.expiry>=DateTime.UtcNow.Ticks && Sim.m_currentFrameIndex==d.frame &&
            Sim.m_currentBuildIndex==d.index && Money.InternalCashAmount==d.cash,"Stale preview");
        Require(Int32.Parse(a[4],inv)>=d.total && Money.PeekResource(Resource,d.total)>=d.total,"Over budget");
        var done=new List<string>();
        string stop="null";
        foreach(var job in d.items){
            try {
                Require(DateTime.UtcNow.Ticks<=Int64.Parse(a[1],inv),"Expired");
                int quote=job.cost;
                job.Execute(false);
                Require(job.cost==quote && Money.PeekResource(Resource,quote)>=quote,"Price or funds changed");
                long before=Money.InternalCashAmount;
                job.Execute(true);
                done.Add(job.Json());
                Require(before-Money.InternalCashAmount==quote,"Debit mismatch, inspect state");
            } catch(Exception e){stop=Q(e.Message);break;}
        }
        return "{\"completed\":["+String.Join(",",done.ToArray())+"],\"stop\":"+stop+",\"spent_cents\":"+(d.cash-Money.InternalCashAmount)+"}";
    }
 }
}
