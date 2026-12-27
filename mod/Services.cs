using System;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;
namespace RockCity {
 static partial class Bridge {
    static bool Civic(BuildingInfo info) {
        if(info==null||info.m_placementMode!=BuildingInfo.PlacementMode.Roadside || info.m_buildingAI==null)return false;
        switch(info.m_buildingAI.GetType().Name){
            case "DepotAI":
                var depot=(DepotAI)info.m_buildingAI;
                return depot.m_transportInfo!=null && depot.m_transportInfo.m_transportType==TransportInfo.TransportType.Bus
                    && depot.m_maxVehicleCount>0 && (info.m_subBuildings==null || info.m_subBuildings.Length==0);
            case "LandfillSiteAI":case "SchoolAI":case "HospitalAI":case "PoliceStationAI":case "FireStationAI":
            case "PowerPlantAI":case "SolarPowerPlantAI":case "CemeteryAI":case "ParkAI":return true;
        }
        return false;
    }
    static BuildingInfo Asset(uint id) {
        Require(id<PrefabCollection<BuildingInfo>.LoadedCount(),"Bad asset id");
        var info=PrefabCollection<BuildingInfo>.GetLoaded(id);
        Require(Civic(info),"Unsupported asset");
        return info;
    }
    static string Services(){
        var d=Singleton<DistrictManager>.instance.m_districts.m_buffer[0];
        var list=new List<string>();var built=new List<string>();var depots=new List<string>();
        for(uint i=0;i<PrefabCollection<BuildingInfo>.LoadedCount();i++){
            var info=PrefabCollection<BuildingInfo>.GetLoaded(i);
            if(!Civic(info))continue;
            var ai=info.m_buildingAI;
            if(ai.GetType().Name=="ParkAI" && !info.m_cachedName.ToLowerInvariant().Contains("park"))continue;
            list.Add(String.Format(inv,"[{0},{1},{2},{3},{4},{5},{6},{7}]",i,Q(info.m_cachedName),Q(ai.GetType().Name),info.m_cellWidth,info.m_cellLength,ai.GetConstructionCost(),ai.GetMaintenanceCost(),Bool(ai.CheckUnlocking())));
        }
        var arr=Buildings.m_buildings.m_buffer;
        for(int i=1;i<arr.Length;i++){
            Building b=arr[i];if(!Live(b)||!Owned(b.m_position,0)||!Civic(b.Info))continue;
            if(b.Info.m_buildingAI is DepotAI)depots.Add(i.ToString(inv));
            built.Add(String.Format(inv,"[{0},{1},{2},{3},{4},{5},{6},{7}]",i,Q(b.Info.m_cachedName),V(b.m_position),b.m_accessSegment,Q(b.m_flags),b.m_productionRate,b.m_ownVehicles,b.m_customBuffer1));
        }
        bool busUnlocked=true;
        try{BusInfo();}catch(InvalidOperationException){busUnlocked=false;}
        return "{\"bus_unlocked\":"+Bool(busUnlocked)+",\"bus_depots\":["+String.Join(",",depots.ToArray())+"],\"catalog\":["+String.Join(",",list.ToArray())+"],\"facilities\":["+String.Join(",",built.ToArray())+
          "],\"garbage\":["+d.GetGarbageAmount()+","+d.GetGarbageCapacity()+","+d.GetGarbagePiles()+","+d.GetGarbageAccumulation()+
          "],\"primary\":["+d.GetEducation1Need()+","+d.GetEducation1Capacity()+"],\"secondary\":["+d.GetEducation2Need()+","+d.GetEducation2Capacity()+
          "],\"workers\":["+d.GetWorkerCount()+","+d.GetWorkplaceCount()+","+d.GetUnemployment()+"],\"sick\":"+d.GetSickCount()+",\"happiness\":"+d.m_finalHappiness+",\"crime\":"+d.m_finalCrimeRate+"}";
    }
    static Vector3 Locate(BuildingInfo info,ushort id,int start,out float angle,out ushort seg){
        var blocks=Singleton<ZoneManager>.instance.m_blocks.m_buffer;
        Require(id>0 && id<blocks.Length,"Bad block");
        var z=blocks[id];Require(Usable(z) && start>=-8 && start<=8,"Bad roadside block");
        int w=info.m_cellWidth,h=info.m_cellLength;
        seg=z.m_segment; var road=Net.m_segments.m_buffer[seg];
        Require(Street(road.Info) && Mathf.Abs(road.Info.m_halfWidth-8f)<.01f &&
            (road.Info.m_cachedName.StartsWith("Basic Road") || road.Info.m_cachedName.StartsWith("Small 4 Lane Road")),
            "Use a standard 16m two-way street with sidewalks");
        Vector3 x=new Vector3(Mathf.Cos(z.m_angle),0,Mathf.Sin(z.m_angle));
        Vector3 y=new Vector3(x.z,0,-x.x);
        Vector3 p=z.m_position+(4f*h-32f)*x+(8f*start+4f*w-32f)*y;
        p.y=Singleton<TerrainManager>.instance.SampleRawHeightSmooth(p);
        angle=z.m_angle+Mathf.PI*.5f;
        if(Vector3.Dot(Building.CalculateSidewalkPosition(p,angle,h)-p,x)>0)angle+=Mathf.PI;
        var delta=road.GetClosestPosition(p)-p;delta.y=0;
        Require(Mathf.Abs(Vector3.Dot(delta,x)+4*h+road.Info.m_halfWidth)<1.5f,"Not roadside");
        Require(Mathf.Abs(Vector3.Dot(delta,y))<12,"Off segment");
        int off;
        // Roadside zoning extends four cells. BuildingTool checks the full footprint separately.
        int depth=Math.Min(h,4);
        Vector3 frontage=p-4f*(h-depth)*x;
        Require(Singleton<ZoneManager>.instance.CheckSpace(frontage,angle,w,depth,out off),"No grid space");
        return p;
    }
    static string Sites(string[] a) {
        Require(a.Length>=4,"Provide asset id and optional segment ids");
        var info=Asset(UInt32.Parse(a[3]));
        var filter=new HashSet<ushort>();
        for(int i=4;i<a.Length;i++)filter.Add(UInt16.Parse(a[i]));
        var rows=new List<string>();var seen=new HashSet<string>();
        var blocks=Singleton<ZoneManager>.instance.m_blocks.m_buffer;
        for(int i=1;i<blocks.Length && rows.Count<400;i++){
            var z=blocks[i];if(!Usable(z)||(filter.Count>0&&!filter.Contains(z.m_segment)))continue;
            for(int k=-info.m_cellWidth/2;k<z.RowCount-info.m_cellWidth/2;k++){
                try{
                    float angle;ushort seg;
                    var p=Locate(info,(ushort)i,k,out angle,out seg);
                    string key=V(p);if(!seen.Add(key))continue;
                    ClearOfBuildings(p,p,4*Mathf.Sqrt(info.m_cellWidth*info.m_cellWidth+info.m_cellLength*info.m_cellLength));
                    rows.Add(String.Format(inv,"[{0},{1},{2},{3},{4:0.0000}]",i,k,seg,key,angle));
                }catch(InvalidOperationException){}
            }
        }
        return "{\"sites\":["+String.Join(",",rows.ToArray())+"]}";
    }
 }
}
