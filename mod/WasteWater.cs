using System;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;

namespace RockCity {
 static partial class Bridge {
    static bool Draining(Building b){return (b.m_flags & Building.Flags.Downgrading)!=0;}
    static int Stored(Building b){return 1000*b.m_customBuffer1+b.m_garbageBuffer;}
    static bool Operating(Building b){return (b.m_flags & Building.Flags.Active)!=0 && b.m_productionRate>0;}
    static string Waste(){
        var rows=new List<string>();
        var arr=Buildings.m_buildings.m_buffer;
        var vehicles=Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
        for(int i=1;i<arr.Length;i++){
            Building b=arr[i];if(!Live(b))continue;
            var ai=b.Info.m_buildingAI as LandfillSiteAI;
            if(ai==null || !Owned(b.m_position,0))continue;
            int trucks=0;
            for(ushort v=b.m_ownVehicles;v!=0 && trucks<vehicles.Length;v=vehicles[v].m_nextOwnVehicle)trucks++;
            rows.Add(String.Format(inv,"{{\"id\":{0},\"build\":{1},\"name\":{2},\"xz\":{3},\"stored\":{4},\"capacity\":{5},\"processing\":{6},\"emptying\":{7},\"active\":{8},\"vehicles\":{9},\"base_trucks\":{10},\"alerts\":{11}}}",
                i,b.m_buildIndex,Q(b.Info.m_cachedName),V(b.m_position),Stored(b),ai.m_garbageCapacity,ai.m_garbageConsumption,Bool(Draining(b)),Bool(Operating(b)),trucks,ai.m_garbageTruckCount,Q(b.m_problems.m_Problems1)));
        }
        var d=Singleton<DistrictManager>.instance.m_districts.m_buffer[0];
        return "{\"sites\":["+String.Join(",",rows.ToArray())+"],\"piles\":"+d.GetGarbagePiles()+",\"generation\":"+d.GetGarbageAccumulation()+"}";
    }
    static string EmptySite(string[] a){
        Require(a.Length==6 && Sim.SimulationPaused && !Sim.ForcedSimulationPaused && deadline==0,"Pause first; supply id, build index, 0/1");
        var arr=Buildings.m_buildings.m_buffer;
        ushort id=UInt16.Parse(a[3]);
        Require(id>0 && id<arr.Length && Live(arr[id]) && arr[id].m_buildIndex==UInt32.Parse(a[4]) && Owned(arr[id].m_position,0),"Stale site");
        var ai=arr[id].Info.m_buildingAI as LandfillSiteAI;
        Require(ai!=null && ai.m_garbageConsumption==0 && ai.m_garbageCapacity>0 && (a[5]=="0"||a[5]=="1"),"Expected landfill and 0/1");
        bool on=a[5]=="1",change=Draining(arr[id])!=on;
        if(change && on){
            Require(Stored(arr[id])>0 && arr[id].m_productionRate>0 && arr[id].m_accessSegment!=0,"Empty, disabled or disconnected");
            bool receiver=false;
            for(int i=1;i<arr.Length;i++){
                var b=arr[i];if(i==id || !Live(b) || !Operating(b) || Draining(b) || b.m_accessSegment==0)continue;
                var other=b.Info.m_buildingAI as LandfillSiteAI;
                if(other!=null && Stored(b)<other.m_garbageCapacity && Owned(b.m_position,0)){receiver=true;break;}
            }
            Require(receiver,"No active receiver with free space");
        }
        if(change)ai.SetEmptying(id,ref arr[id],on);
        Require(Draining(arr[id])==on,"Recheck site");
        return "{\"id\":"+id+",\"emptying\":"+Bool(on)+",\"changed\":"+Bool(change)+",\"stored\":"+Stored(arr[id])+"}";
    }
    static bool ShoreAsset(BuildingInfo info){
        if(info==null || (info.m_placementMode!=BuildingInfo.PlacementMode.Shoreline && info.m_placementMode!=BuildingInfo.PlacementMode.ShorelineOrGround))return false;
        var ai=info.m_buildingAI as WaterFacilityAI;
        return ai!=null;
    }
    static string Waterfront(){
        var catalog=new List<string>();var sites=new List<string>();
        for(uint i=0;i<PrefabCollection<BuildingInfo>.LoadedCount();i++){
            var info=PrefabCollection<BuildingInfo>.GetLoaded(i);if(info==null || !(info.m_buildingAI is WaterFacilityAI))continue;
            var ai=(WaterFacilityAI)info.m_buildingAI;
            catalog.Add(String.Format(inv,"{{\"asset\":{0},\"name\":{1},\"intake\":{2},\"sewage\":{3},\"pollution\":{4},\"unlocked\":{5},\"cost_cents\":{6},\"mode\":{7},\"shore\":{8},\"children\":{9},\"ground\":{10}}}",i,Q(info.m_cachedName),ai.m_waterIntake,ai.m_sewageOutlet,ai.m_outletPollution,Bool(ai.CheckUnlocking()),ai.GetConstructionCost(),Q(info.m_placementMode),Bool(ShoreAsset(info)),info.m_subBuildings==null?0:info.m_subBuildings.Length,Bool(ai.m_useGroundWater)));
        }
        var arr=Buildings.m_buildings.m_buffer;
        for(int i=1;i<arr.Length;i++){
            var b=arr[i];if(!Live(b)|| !ShoreAsset(b.Info)|| !Owned(b.m_position,0))continue;
            var n=Net.m_nodes.m_buffer[b.m_netNode];
            sites.Add(String.Format(inv,"{{\"id\":{0},\"name\":{1},\"xz\":{2},\"node\":{3},\"pipe_xz\":{4},\"segments\":{5},\"active\":{6},\"alerts\":{7},\"rate\":{8},\"water_pollution\":{9}}}",i,Q(b.Info.m_cachedName),V(b.m_position),b.m_netNode,b.m_netNode==0?"null":V(n.m_position),n.CountSegments(),Bool(Operating(b)),Q(b.m_problems.m_Problems1),((WaterFacilityAI)b.Info.m_buildingAI).GetWaterRate((ushort)i,ref b),b.m_waterPollution));
        }
        return "{\"catalog\":["+String.Join(",",catalog.ToArray())+"],\"sites\":["+String.Join(",",sites.ToArray())+"]}";
    }
    static int WaterRisk(Vector3 p){
        var sim=Singleton<TerrainManager>.instance.WaterSimulation;
        var cells=sim.BeginRead();
        try {
            Require(cells.Length==1081*1081,"Unknown water grid");
            int x=Mathf.FloorToInt((p.x+8640)/16),z=Mathf.FloorToInt((p.z+8640)/16),risk=0;
            for(int j=z-2;j<=z+3;j++)for(int i=x-2;i<=x+3;i++)
                risk=Math.Max(risk,(int)cells[j*1081+i].m_pollution);
            return risk;
        }finally{sim.EndRead();}
    }
    static void CheckSource(WaterFacilityAI ai,Vector3 pos,float angle){
        var sample=Building.CalculatePosition(pos,angle,ai.m_waterLocationOffset);sample.y=0;
        Require(Singleton<TerrainManager>.instance.GetClosestWaterPos(ref sample,ai.m_maxWaterDistance*.5f),"No water");
        Require(Math.Abs(sample.x)<8500 && Math.Abs(sample.z)<8500,"Map edge");
        if(ai.m_waterIntake>0)Require(WaterRisk(sample)==0,"Polluted intake");
        var arr=Buildings.m_buildings.m_buffer;
        for(int i=1;i<arr.Length;i++){
            var b=arr[i];if(!Live(b) || (b.m_position-pos).sqrMagnitude>600*600)continue;
            var other=b.Info.m_buildingAI as WaterFacilityAI;
            if(other==null || !ShoreAsset(b.Info))continue;
            Require(!(ai.m_waterIntake>0 && other.m_sewageOutlet>0 || ai.m_sewageOutlet>0 && other.m_waterIntake>0),"Intake/outlet within 600m");
        }
    }
 }
}
