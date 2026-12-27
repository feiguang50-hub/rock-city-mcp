using System;
using System.IO;
using System.Text;
using System.Globalization;
using ICities;
using ColossalFramework;
using UnityEngine;

namespace RockCity {
 public class Mod : IUserMod {
    public string Name { get { return "Rock City Bridge 4.7"; } }
    public string Description { get { return "Local MCP: transit, traffic, budgets, construction, guarded simulation and local saves."; } }
 }
 public class Loader : LoadingExtensionBase {
    public override void OnLevelLoaded(LoadMode mode) {
        if (mode == LoadMode.LoadGame || mode == LoadMode.NewGame) Bridge.Start();
    }
    public override void OnLevelUnloading() { Bridge.Stop(); }
 }
 public class Tick : ThreadingExtensionBase {
    public override void OnAfterSimulationFrame(){Bridge.Frame();}
    public override void OnUpdate(float real, float sim) { Bridge.Poll(); }
 }
 static partial class Bridge {
    static readonly string dir=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"RockCityBridge");
    static readonly CultureInfo inv=CultureInfo.InvariantCulture;
    static SimulationManager Sim { get {return Singleton<SimulationManager>.instance;} }
    public static volatile string session;
    static long next;
    static volatile bool pending;
    static void Put(string file,string value) {
        string path=Path.Combine(dir,file);
        File.WriteAllText(path+".tmp",value);
        if(File.Exists(path)) File.Delete(path);
        File.Move(path+".tmp",path);
    }
    public static void Start() {
        try {
            Directory.CreateDirectory(dir);
            pending=false;
            plan=null; InitOps();
            session=Guid.NewGuid().ToString("N");
            Put("session",session);
            Debug.Log("[RockCityBridge] v4.7 loaded");
        } catch(Exception e) { session=null; Debug.LogError(e); }
    }
    static string Q(object val) {
        var b=new StringBuilder("\"");
        foreach(char c in Convert.ToString(val,inv)) {
            if(c=='\\'||c=='"') b.Append('\\').Append(c);
            else if(c<32) b.Append("\\u").Append(((int)c).ToString("x4"));
            else b.Append(c);
        }
        return b.Append('"').ToString();
    }
    static string V(Vector3 v) {return String.Format(inv,"[{0:0.0},{1:0.0}]",v.x,v.z);}
    static string Fail(string reason) {return "{\"error\":"+Q(reason)+"}";}
    public static void Poll() {
        var id=session;
        long now=DateTime.UtcNow.Ticks;
        if(id==null || pending || now<next) return;
        CheckMilestone();
        if(deadline!=0 && (now>=deadline||Sim.ForcedSimulationPaused||Sim.SimulationPaused)){
            pending=true;
            Sim.AddAction(delegate(){try{if(session==id)Guard();}finally{pending=false;}});
            return;
        }
        next=now+200000;
        try {
            foreach(string path in Directory.GetFiles(dir,"*.req")) {
                string key=Path.GetFileNameWithoutExtension(path);
                if(key.Length!=32 || new FileInfo(path).Length>2048) continue;
                string[] a=File.ReadAllText(path).Trim().Split('|');
                File.Delete(path);
                long end;
                if(a.Length<3 || a[0]!=id || !Int64.TryParse(a[1],out end) || end<now || end>now+100000000) {
                    Put(key+".json",Fail("expired or different session")); return;
                }
                if(a[2]=="save"||a[2]=="savestatus"){
                    string reply;
                    try {reply=Save(a);} catch(Exception e){reply=Fail(e.Message);}
                    Put(key+".json",reply);return;
                }
                pending=true;
                Sim.AddAction(delegate() {
                    try {
                        string result;
                        try { result=(session!=id || DateTime.UtcNow.Ticks>end) ? Fail("expired") : Run(a); }
                        catch(Exception e) { result=Fail(e.GetType().Name+" "+e.Message); }
                        Put(key+".json",result);
                    } catch(Exception e) { Debug.LogError(e); }
                    finally {pending=false;}
                });
                break;
            }
        } catch(Exception e) { pending=false; next=now+10000000; Debug.LogError(e.Message); }
    }
    static string Run(string[] a) {
        var s=Sim;
        if(deadline!=0)Guard();
        if(s.ForcedSimulationPaused && (a[2]=="busapply"||a[2]=="buildapply"||a[2]=="zone"||a[2]=="run"||((a[2]=="tiles"||a[2]=="budgets")&&a.Length>3))) return Fail("Modal or forced pause");
        if(SavePanel.isSaving && a[2]!="state")return Fail("Save in progress");
        switch(a[2]) {
            case "landscape":return Landscape(a);case "repairs":return Repairs();case "repair":return Repair(a);
            case "zones": return Batch(a);
            case "watch": BeginWatch(a);break;
            case "motion": return Motion(a);
            case "summary": return Summary(a);
            case "tiles": return Tiles(a);
            case "budgets": return Budgets(a);
            case "busstops":return Candidates(a);
            case "lines": return Lines();
            case "buspreview":return BusPreview(a);
            case "busapply":return BusApply(a);
            case "roadinfo":return RoadInfo(a);
            case "run":
                Require(deadline==0,"Run already active");
                ResetWatch();
                Require(a.Length==5&&s.SimulationPaused&&!s.ForcedSimulationPaused&&deadline==0,"Pause and close modals");
                int ms=int.Parse(a[3]), speed=int.Parse(a[4]);
                Require(ms>=100 && ms<=60000 && speed>=1 && speed<=3,"100-60000ms, speed 1-3");
                priorSpeed=s.SelectedSimulationSpeed;reason="running";
                deadline=DateTime.UtcNow.AddMilliseconds(ms).Ticks;
                s.SelectedSimulationSpeed=speed;s.SimulationPaused=false;break;
            case "footprints": return Footprints();
            case "survey": return Survey(a); case "services": return Services(); case "sites":return Sites(a);
            case "waste":return Waste();case "emptying":return EmptySite(a);case "shore":return Waterfront();
            case "utilities": return Utilities();
            case "buildpreview": return Preview(a);
            case "buildapply": return Apply(a);
            case "roadtypes":return RoadTypes();case "roadpreview":return EditPreview(a);case "roadapply":return EditApply(a);case "roads": return Roads();
            case "blocks": return Blocks();
            case "zone": return Zone(a);
            case "pause": if(a[3]!="0"&&a[3]!="1") return Fail("invalid pause");
                EndRun("manual");s.SimulationPaused=a[3]=="1"; break;
            case "speed": int n=Int32.Parse(a[3]); if(n<1||n>3) return Fail("speed 1-3"); EndRun("manual");
                s.SelectedSimulationSpeed=n; break;
            case "state": break;
            default: return Fail("unknown command");
        }
        var d=Singleton<DistrictManager>.instance.m_districts.m_buffer[0];
        var e=Singleton<EconomyManager>.instance;
        var z=Singleton<ZoneManager>.instance;
        return "{\"version\":4,\"revision\":7,\"effective_speed\":"+s.FinalSimulationSpeed+",\"traffic_flow\":"+Singleton<VehicleManager>.instance.m_lastTrafficFlow+",\"run_status\":"+Q(reason)+",\"session\":"+Q(session)+",\"city\":"+Q(s.m_metaData.m_CityName)+",\"date\":"+Q(s.m_currentGameTime.ToString("yyyy-MM-dd",inv))+
          ",\"frame\":"+s.m_currentFrameIndex+",\"paused\":"+(s.SimulationPaused?"true":"false")+",\"speed\":"+s.SelectedSimulationSpeed+
          ",\"forced\":"+Bool(s.ForcedSimulationPaused)+",\"population\":"+d.m_populationData.m_finalCount+",\"cash_cents\":"+e.InternalCashAmount+",\"delta_cents\":"+e.LastCashDelta+
          ",\"demand_rcw\":["+z.m_residentialDemand+","+z.m_commercialDemand+","+z.m_workplaceDemand+"]"+
          ",\"power_raw\":["+d.GetElectricityConsumption()+","+d.GetElectricityCapacity()+"]"+
          ",\"water_raw\":["+d.GetWaterConsumption()+","+d.GetWaterCapacity()+"]"+
          ",\"sewage_raw\":["+d.GetSewageAccumulation()+","+d.GetSewageCapacity()+"]}";
    }
    static bool Road(NetSegment r) {
        return (r.m_flags & (NetSegment.Flags.Created|NetSegment.Flags.Deleted))==NetSegment.Flags.Created &&
            r.Info!=null && r.Info.m_class.m_service==ItemClass.Service.Road;
    }
    static string Roads() {
        var net=Singleton<NetManager>.instance;
        var segments=net.m_segments.m_buffer;
        var nodes=net.m_nodes.m_buffer;
        var b=new StringBuilder("{\"segments\":[");
        for(int i=1;i<segments.Length;i++) {
            var r=segments[i]; if(!Road(r)) continue;
            var p=nodes[r.m_startNode].m_position; var q=nodes[r.m_endNode].m_position;
            if(Singleton<GameAreaManager>.instance.PointOutOfArea(p) && Singleton<GameAreaManager>.instance.PointOutOfArea(q)) continue;
            if(b[b.Length-1]!='[') b.Append(',');
            b.AppendFormat(inv,"[{0},{1},{2},{3},{4},{5},{6:0.0}]",i,r.m_startNode,r.m_endNode,V(p),V(q),r.m_trafficDensity,r.m_averageLength);
        }
        return b.Append("]}").ToString();
    }
    static bool Usable(ZoneBlock z) {
        return (z.m_flags & (ZoneBlock.FLAG_CREATED | ZoneBlock.FLAG_DELETED))==ZoneBlock.FLAG_CREATED &&
          z.m_segment!=0 && Road(Singleton<NetManager>.instance.m_segments.m_buffer[z.m_segment]) &&
          !Singleton<GameAreaManager>.instance.PointOutOfArea(z.m_position,50f);
    }
    static string Free(ZoneBlock z) {
        var b=new StringBuilder();
        for(int row=0;row<z.RowCount;row++) for(int x=0;x<4;x++) {
            int bit=row*8+x; ulong mask=1UL<<bit;
            if((z.m_valid & ~(z.m_shared|z.m_occupied1|z.m_occupied2) & mask)!=0 && z.GetZone(x,row)==ItemClass.Zone.Unzoned)
                b.Append(bit.ToString("x2"));
        }
        return b.ToString();
    }
    static string Blocks() {
        var arr=Singleton<ZoneManager>.instance.m_blocks.m_buffer;
        var b=new StringBuilder("{\"blocks\":[");
        for(int i=1;i<arr.Length;i++) {
            var z=arr[i]; if(!Usable(z)) continue;
            string free=Free(z); if(free.Length==0) continue;
            if(b[b.Length-1]!='[') b.Append(',');
            b.AppendFormat(inv,"[{0},{1},{2},{3},{4}]",i,z.m_segment,V(z.m_position),z.m_buildIndex,Q(free));
        }
        return b.Append("]}").ToString();
    }
    static string Zone(string[] a) {
        if(!Sim.SimulationPaused || a.Length!=8) return Fail("pause first and use exact preview");
        ushort id=UInt16.Parse(a[3]); var arr=Singleton<ZoneManager>.instance.m_blocks.m_buffer;
        var z=arr[id];
        if(!Usable(z)||z.m_buildIndex.ToString()!=a[4]||Free(z)!=a[5]||a[5].Length==0) return Fail("block changed");
        ItemClass.Zone kind;
        switch(a[6]) {
            case "residential":kind=ItemClass.Zone.ResidentialLow;break;
            case "commercial":kind=ItemClass.Zone.CommercialLow;break;
            case "office":kind=ItemClass.Zone.Office;break;
            case "densehome":kind=ItemClass.Zone.ResidentialHigh;break;
            case "denseshop":kind=ItemClass.Zone.CommercialHigh;break;
            case "industrial":kind=ItemClass.Zone.Industrial;break;
            default:return Fail("unsupported zone");
        }
        Require(Singleton<UnlockManager>.instance.Unlocked(kind),"Zone locked");
        bool apply=a[7]=="apply";
        int count=0;
        for(int k=0;k<a[5].Length;k+=2) {
            int bit=Convert.ToInt32(a[5].Substring(k,2),16);
            if(z.SetZone(bit%8,bit/8,kind)) count++;
        }
        if(apply) { arr[id]=z; arr[id].RefreshZoning(id); }
        return "{\"block\":"+id+",\"zone\":"+Q(a[6])+",\"cells\":"+count+",\"applied\":"+(apply?"true":"false")+"}";
    }
 }
}
