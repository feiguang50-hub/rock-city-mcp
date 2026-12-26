using System;
using System.Collections.Generic;
using UnityEngine;
using ColossalFramework;

namespace RockCity {
 static partial class Bridge {
    static TransportManager TM {get{return Singleton<TransportManager>.instance;}}
    static string Lines(){
        var rows=new List<string>();
        var lines=TM.m_lines.m_buffer;
        for(ushort i=1;i<lines.Length;i++){
            var l=lines[i];
            if((l.m_flags&(TransportLine.Flags.Created|TransportLine.Flags.Deleted|TransportLine.Flags.Temporary))!=TransportLine.Flags.Created)continue;
            var stops=new List<string>();int waiting=0,failed=0;
            ushort p=l.m_stops;
            while(p!=0 && stops.Count<256){
                bool bad;
                if(l.Complete && l.Info.m_transportType==TransportInfo.TransportType.Bus && !l.CheckPrevPath(stops.Count,out bad)){
                    if(bad) failed++; else waiting++;
                }
                stops.Add(V(Net.m_nodes.m_buffer[p].m_position));
                p=TransportLine.GetNextStop(p);
                if(p==l.m_stops)break;
            }
            rows.Add("{\"id\":"+i+",\"number\":"+l.m_lineNumber+",\"type\":"+Q(l.Info.m_transportType)+
                ",\"bus_waiting\":"+waiting+",\"bus_failed\":"+failed+",\"flags\":"+Q(l.m_flags)+",\"vehicles\":"+l.CountVehicles(i)+",\"residents\":"+l.m_passengers.m_residentPassengers.m_averageCount+
                ",\"tourists\":"+l.m_passengers.m_touristPassengers.m_averageCount+",\"stops\":["+String.Join(",",stops.ToArray())+"]}");
        }
        return "{\"lines\":["+String.Join(",",rows.ToArray())+"]}";
    }
    static string RoadInfo(string[] a){
        Require(a.Length>=4 && a.Length<=67,"Provide 1-64 segments");
        var rows=new List<string>();
        for(int k=3;k<a.Length;k++){
            var seg=Net.m_segments.m_buffer[ushort.Parse(a[k])];
            Require(Road(seg),"Not a road");
            var p=Net.m_nodes.m_buffer[seg.m_startNode];var q=Net.m_nodes.m_buffer[seg.m_endNode];
            Require(Owned(p.m_position,0)||Owned(q.m_position,0),"Outside area");
            rows.Add("["+ushort.Parse(a[k])+","+Q(seg.Info.m_cachedName)+","+Q(seg.m_flags)+","+V(seg.m_startDirection)+","+V(seg.m_endDirection)+","+V(seg.m_middlePosition)+","+seg.m_trafficDensity+"]");
        }
        return "{\"roads\":["+String.Join(",",rows.ToArray())+"]}";
    }
    class BusPlan {
        public string ticket=Guid.NewGuid().ToString("N");
        public uint frame=Sim.m_currentFrameIndex,build=Sim.m_currentBuildIndex;
        public long expiry=DateTime.UtcNow.AddMinutes(3).Ticks;
        public List<Vector3> stops=new List<Vector3>();
        public List<string> inputs=new List<string>();
        public int rgb;
    }
    static BusPlan route;
    static TransportInfo BusInfo(){
        var info=TM.GetTransportInfo(TransportInfo.TransportType.Bus);
        var unlock=Singleton<UnlockManager>.instance;
        Require(info!=null && unlock.Unlocked(ItemClass.SubService.PublicTransportBus) &&
           (info.GetUnlockMilestone()==null || unlock.Unlocked(info.GetUnlockMilestone())),"Bus unavailable");
        return info;
    }
    // Resolve the sidewalk first, then the corresponding vehicle lane, as in TransportTool.
    static Vector3 StopPoint(string input,TransportInfo info){
        var s=input.Split(',');Require(s.Length==3,"Use segment,x,z (near intended curb)");
        ushort id=ushort.Parse(s[0]);var seg=Net.m_segments.m_buffer[id];
        Require(Road(seg),"Not road");
        Vector3 hit=Ground(s[1],s[2]),side,pos,dir;uint walk,lane;int index;float offset;
        Require(Owned(hit,0),"Outside city");
        Require(seg.GetClosestLanePosition(hit,NetInfo.LaneType.Pedestrian,VehicleInfo.VehicleType.None,
            info.vehicleCategory,info.m_vehicleType,out side,out walk,out index,out offset),"No bus sidewalk");
        Require((side-hit).sqrMagnitude<144 && offset>0.1f && offset<0.9f,"Target sidewalk near segment midpoint");
        var flags=Net.m_lanes.m_buffer[walk].m_flags;
        Require((flags & (ushort)NetLane.Flags.Stops)==0,"Stop already present");
        Require(seg.GetClosestLanePosition(side,NetInfo.LaneType.Vehicle|NetInfo.LaneType.TransportVehicle,info.m_vehicleType,
            info.vehicleCategory,out pos,out lane,out index,out offset),"No vehicle lane");
        float delta=seg.Info.m_lanes[index].m_stopOffset;
        if((seg.m_flags&NetSegment.Flags.Invert)!=0)delta=-delta;
        Net.m_lanes.m_buffer[lane].CalculateStopPositionAndDirection(128f/255f,delta,out pos,out dir);
        Require(Owned(pos,0) && (pos-hit).sqrMagnitude<400,"Target within 20 m of stop midpoint");
        return pos;
    }
    static string Candidates(string[] a){
        Require(a.Length>=4 && a.Length<=67,"Supply 1-64 street IDs");
        var info=BusInfo();var rows=new List<string>();
        for(int k=3;k<a.Length;k++){
            ushort id=ushort.Parse(a[k]);var seg=Net.m_segments.m_buffer[id];
            if(!Road(seg) || !Owned(seg.m_middlePosition,0))continue;
            uint lane=seg.m_lanes;var lanes=seg.Info.m_lanes;
            for(int i=0;i<lanes.Length && lane!=0;i++,lane=Net.m_lanes.m_buffer[lane].m_nextLane){
                if((lanes[i].m_laneType&NetInfo.LaneType.Pedestrian)==0)continue;
                Vector3 p=Net.m_lanes.m_buffer[lane].CalculatePosition(.5f);
                try{
                    Vector3 stop=StopPoint(id+","+p.x.ToString("0.0",inv)+","+p.z.ToString("0.0",inv),info);
                    rows.Add("["+id+","+V(p)+","+V(stop)+"]");
                }catch(InvalidOperationException){}
            }
        }
        return "{\"candidates\":["+String.Join(",",rows.ToArray())+"]}";
    }
    static string BusPreview(string[] a){
        route=null;
        Require(Sim.SimulationPaused && a.Length>=7 && a.Length<=28,"Pause, provide RGB hex and 3-24 stops");
        var info=BusInfo();
        Require(a[3].Length==6,"Use six hex digits");
        var draft=new BusPlan{rgb=int.Parse(a[3],System.Globalization.NumberStyles.HexNumber,inv)};
        var rows=new List<string>();
        for(int i=4;i<a.Length;i++){
            Vector3 p=StopPoint(a[i],info);
            foreach(var old in draft.stops)Require((old-p).sqrMagnitude>=64,"Duplicate stops");
            draft.inputs.Add(a[i]);draft.stops.Add(p);rows.Add(V(p));
        }
        route=draft;
        return "{\"ticket\":"+Q(draft.ticket)+",\"stops\":["+String.Join(",",rows.ToArray())+"],\"routing\":\"pending\"}";
    }
    static string BusApply(string[] a){
        var d=route;
        Require(a.Length==4 && d!=null && d.ticket==a[3],"Preview first");
        route=null;
        Require(Sim.SimulationPaused && d.frame==Sim.m_currentFrameIndex && d.build==Sim.m_currentBuildIndex &&
            d.expiry>=DateTime.UtcNow.Ticks,"Stale bus preview");
        var info=BusInfo();
        for(int i=0;i<d.stops.Count;i++)Require((StopPoint(d.inputs[i],info)-d.stops[i]).sqrMagnitude<0.01f,"Stop changed");
        ushort id;
        Require(TM.CreateLine(out id,ref Sim.m_randomizer,info,true),"Line limit");
        var lines=TM.m_lines.m_buffer;
        try{
            for(int i=0;i<=d.stops.Count;i++){
                Vector3 p=d.stops[i%d.stops.Count];
                Require(lines[id].AddStop(id,-1,p,true),"Rejected stop "+i);
            }
            Require(lines[id].Complete && lines[id].CountStops(id)==d.stops.Count,"Loop incomplete");
            lines[id].m_color=new Color32((byte)(d.rgb>>16),(byte)(d.rgb>>8),(byte)d.rgb,255);
            lines[id].m_flags|=TransportLine.Flags.CustomColor;
            TM.UpdateLine(id);
        }catch{TM.ReleaseLine(id);throw;}
        return "{\"id\":"+id+",\"routing\":\"pending\"}";
    }
 }
}
