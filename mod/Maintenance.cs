using System;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;
namespace RockCity {
 static partial class Bridge {
    static string Landscape(string[] a){
        Require(a.Length>=5 && a.Length<=67 && a.Length%2==1,"1-32 points");
        var rows=new List<string>();
        for(int i=3;i<a.Length;i+=2){
            Vector3 p=Ground(a[i],a[i+1]);
            float surface=Singleton<TerrainManager>.instance.SampleRawHeightSmoothWithWater(p,false,0f);
            rows.Add(String.Format(inv,"[{0},{1:0.00},{2:0.00},{3}]",V(p),p.y,Math.Max(0,surface-p.y),Bool(Owned(p,0))));
        }
        return "{\"points\":["+String.Join(",",rows.ToArray())+"]}";
    }
    static string RepairBlock(Building b){
        if(!Live(b)||!Owned(b.m_position,0)||(b.m_flags&Building.Flags.Collapsed)==0)return "Not owned collapsed structure";
        var info=b.Info;
        if(b.m_fireIntensity!=0||b.m_parentBuilding!=0||b.m_subBuilding!=0||
           (info.m_subBuildings!=null && info.m_subBuildings.Length>0))return "Fire or compound building";
        if(info.m_buildingAI is PowerPoleAI)return "";
        if(!(info.m_buildingAI is PlayerBuildingAI)||(b.m_flags&Building.Flags.Untouchable)!=0)return "Unsupported asset";
        if(b.m_levelUpProgress!=255)return "Await disaster search";
        return "";
    }
    static string Repairs(){
        var rows=new List<string>();
        var arr=Buildings.m_buildings.m_buffer;
        for(int i=1;i<arr.Length;i++){
            var b=arr[i];
            if(!Live(b)||!Owned(b.m_position,0)||(b.m_flags&Building.Flags.Collapsed)==0)continue;
            string reason=RepairBlock(b);
            int cost=reason==""?b.Info.m_buildingAI.GetRelocationCost():-1;
            rows.Add(String.Format(inv,"{{\"building\":{0},\"build\":{1},\"name\":{2},\"point\":{3},\"cost_cents\":{4},\"blocked\":{5}}}",i,b.m_buildIndex,Q(b.Info.m_cachedName),V(b.m_position),cost,Q(reason)));
        }
        return "{\"items\":["+String.Join(",",rows.ToArray())+"]}";
    }
    static string Repair(string[] a){
        Require(a.Length==7 && Sim.SimulationPaused && !Sim.ForcedSimulationPaused && deadline==0,"Pause first");
        ushort id=UInt16.Parse(a[3],inv);
        var arr=Buildings.m_buildings.m_buffer;
        Require(id>0 && id<arr.Length,"Bad building");
        var b=arr[id];string why=RepairBlock(b);Require(why=="",why);
        Require(b.m_buildIndex==UInt32.Parse(a[4],inv)&&Sim.m_currentFrameIndex==UInt32.Parse(a[6],inv),"Reinspect building and frame");
        int cost=b.Info.m_buildingAI.GetRelocationCost();
        Require(cost>=0 && cost==Int32.Parse(a[5],inv) && Money.PeekResource(Resource,cost)>=cost,"Quote changed or insufficient funds");
        if(cost>0)Require(Money.FetchResource(Resource,cost,b.Info.m_class)==cost,"Incomplete charge, verify funds");
        Buildings.RelocateBuilding(id,b.m_position,b.m_angle);
        bool ok=Live(arr[id]) && arr[id].Info==b.Info && (arr[id].m_flags&Building.Flags.Collapsed)==0;
        return String.Format(inv,"{{\"building\":{0},\"restored\":{1},\"spent_cents\":{2}}}",id,Bool(ok),cost);
    }
 }
}
