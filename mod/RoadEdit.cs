using System;
using System.Collections.Generic;
using ColossalFramework;
using UnityEngine;
namespace RockCity {
 static partial class Bridge {
    // Restrict both directions of a replacement to vanilla two-way surface streets.
    static bool Street(NetInfo n){
        return n!=null && !n.m_isCustomContent && n.m_netAI.GetType()==typeof(RoadAI)
            && n.m_class.m_service==ItemClass.Service.Road && !((RoadAI)n.m_netAI).m_highwayRules
            && n.m_hasPedestrianLanes && n.m_forwardVehicleLaneCount>0 && n.m_backwardVehicleLaneCount>0
            && n.m_halfWidth>=8 && n.m_halfWidth<=16 && n.m_cachedName.IndexOf("Road",StringComparison.OrdinalIgnoreCase)>=0
            && (n.m_laneTypes & NetInfo.LaneType.TransportVehicle)==0;
    }
    static bool UnlockedStreet(NetInfo n){
        var mile=n.GetUnlockMilestone();
        var unlock=Singleton<UnlockManager>.instance;
        return Street(n) && unlock.Unlocked(n.m_class.m_service) && (mile==null || unlock.Unlocked(mile));
    }
    static string RoadTypes(){
        var rows=new List<string>();
        for(uint i=0;i<PrefabCollection<NetInfo>.LoadedCount();i++){
            var n=PrefabCollection<NetInfo>.GetLoaded(i);
            if(!Street(n))continue;
            rows.Add(String.Format(inv,"[{0},{1},{2},{3},{4},{5}]",i,Q(n.m_cachedName),n.m_halfWidth*2,n.m_forwardVehicleLaneCount,n.m_backwardVehicleLaneCount,Bool(UnlockedStreet(n))));
        }
        return "{\"types\":["+String.Join(",",rows.ToArray())+"]}";
    }
    static bool Alternate(ushort skip,ushort from,ushort to){
        var queue=new Queue<ushort>();var seen=new HashSet<ushort>();
        queue.Enqueue(from);seen.Add(from);
        while(queue.Count>0){
            ushort u=queue.Dequeue();var n=Net.m_nodes.m_buffer[u];
            for(int k=0;k<8;k++){
                ushort id=n.GetSegment(k);if(id==0||id==skip)continue;
                var r=Net.m_segments.m_buffer[id];
                if(!Road(r)||!Street(r.Info)||(r.m_flags&(NetSegment.Flags.Collapsed|NetSegment.Flags.Blocked))!=0)continue;
                ushort v=r.m_startNode==u?r.m_endNode:r.m_startNode;
                if(v==to)return true;
                if(seen.Add(v))queue.Enqueue(v);
            }
        }
        return false;
    }
    static void Vacant(NetSegment r){
        foreach(ushort id in new ushort[]{r.m_blockStartLeft,r.m_blockEndLeft,r.m_blockStartRight,r.m_blockEndRight}){
            if(id==0)continue;
            var z=Singleton<ZoneManager>.instance.m_blocks.m_buffer[id];
            for(int row=0;row<z.RowCount;row++)for(int col=0;col<4;col++)
                Require(z.GetZone(col,row)==ItemClass.Zone.Unzoned,"Zoned frontage "+id);
        }
    }
    class Edit {
        public string ticket=Guid.NewGuid().ToString("N"),sid=session;
        public uint frame=Sim.m_currentFrameIndex,index=Sim.m_currentBuildIndex,build;
        public long cash=Money.InternalCashAmount,expiry=DateTime.UtcNow.AddMinutes(2).Ticks;
        public ushort id,start,end;
        public NetInfo old,target;
        public int cost,refund;
        public string Json(ushort result,bool done){
            return String.Format(inv,"{{\"ticket\":{0},\"segment\":{1},\"build\":{2},\"from\":{3},\"to\":{4},\"nodes\":[{5},{6}],\"cost_cents\":{7},\"refund_cents\":{8},\"applied\":{9},\"result_segment\":{10},\"cash_change_cents\":{11}}}",
                Q(ticket),id,build,Q(old.m_cachedName),target==null?"null":Q(target.m_cachedName),start,end,cost,refund,Bool(done),result,Money.InternalCashAmount-cash);
        }
        public ushort Execute(bool write){
            Require(Sim.SimulationPaused && !Sim.ForcedSimulationPaused && deadline==0 && sid==session,"Pause first and close modals");
            var r=Net.m_segments.m_buffer[id];
            Require(Road(r)&&r.m_buildIndex==build&&r.m_startNode==start&&r.m_endNode==end&&r.Info==old&&Street(old),"Stale or unsupported street");
            Require((r.m_flags&(NetSegment.Flags.Original|NetSegment.Flags.Untouchable|NetSegment.Flags.StopAll|NetSegment.Flags.Collapsed|NetSegment.Flags.CustomName|NetSegment.Flags.Flooded))==0 && r.m_eventRoute==0,"Protected, damaged, named or transit street");
            var u=Net.m_nodes.m_buffer[start];var v=Net.m_nodes.m_buffer[end];
            Require(((u.m_flags|v.m_flags)&(NetNode.Flags.Outside|NetNode.Flags.Underground|NetNode.Flags.LevelCrossing|NetNode.Flags.Untouchable))==0 && u.m_elevation==0 && v.m_elevation==0 && u.m_building==0 && v.m_building==0,"Protected or elevated node");
            var p=u.m_position;var q=v.m_position;
            float width=target==null?old.m_halfWidth:target.m_halfWidth;
            Require(Owned(p,width+1)&&Owned(q,width+1)&&Owned(r.m_middlePosition,width+1),"Not owned");
            if(target==null || width!=old.m_halfWidth){
                Vacant(r);
                Require(Vector3.Dot(r.m_startDirection,-r.m_endDirection)>.995f,"Only straight vacant streets for removal or resizing");
                ClearOfBuildings(p,q,Mathf.Max(width,old.m_halfWidth)+1);
                var arr=Buildings.m_buildings.m_buffer;
                for(int j=1;j<arr.Length;j++)if(Live(arr[j]))Require(arr[j].m_accessSegment!=id,"Building access "+j);
            }
            if(target==null){
                Require(u.CountSegments()==1||v.CountSegments()==1||Alternate(id,start,end),"Would sever road graph");
                int back=0;
                if(Sim.IsRecentBuildIndex(build)){
                    int price=old.m_netAI.GetConstructionCost(p,q,0,0);
                    back=price*3/4;
                    Money.m_EconomyWrapper.OnGetRefundAmount(price,ref back,old.m_class.m_service,old.m_class.m_subService,old.m_class.m_level);
                }
                if(!write){refund=back;return 0;}
                Require(refund==back && back>=0,"Refund changed");
                old.m_netAI.ManualDeactivation(id,ref Net.m_segments.m_buffer[id]);
                old.m_netAI.BulldozeSucceeded();
                Net.ReleaseSegment(id,false);
                Require(!Road(Net.m_segments.m_buffer[id]),"Removal unconfirmed");
                if(back>0)Money.AddResource(EconomyManager.Resource.RefundAmount,back,old.m_class);
                return 0;
            }
            Require(target!=old && UnlockedStreet(target) && old.m_netAI.CanUpgradeTo(target) && target.m_netAI.CanUpgradeFrom(id)==ToolBase.ToolErrors.None,"Incompatible or locked");
            var a=new NetTool.ControlPoint{m_node=start,m_position=p,m_direction=r.m_startDirection};
            var b=new NetTool.ControlPoint{m_node=end,m_position=q,m_direction=-r.m_endDirection};
            var mid=new NetTool.ControlPoint{m_segment=id,m_position=p+r.m_startDirection*(target.GetMinNodeDistance()+1),m_direction=r.m_startDirection};
            ushort f,l,s;int price2,prod;
            var error=NetTool.CreateNode(target,a,mid,b,new FastList<NetTool.NodePosition>(),32,!write,true,false,false,true,false,false,0,out f,out l,out s,out price2,out prod);
            Require(error==ToolBase.ToolErrors.None,"Road change "+error);
            if(!write){Require(price2>=0,"Bad price");cost=price2;return 0;}
            var changed=Net.m_segments.m_buffer[s];
            Require(s!=0&&Road(changed)&&changed.Info==target&&changed.m_startNode==start&&changed.m_endNode==end,"Inspect replacement before retry");
            target.m_netAI.UpgradeSucceeded();
            return s;
        }
    }
    static Edit edit;
    static string EditPreview(string[] a){
        edit=null;
        Require(a.Length==5,"Expected segment and target asset or remove");
        ushort id=UInt16.Parse(a[3]);Require(id>0&&id<Net.m_segments.m_buffer.Length,"Bad id");
        var r=Net.m_segments.m_buffer[id];Require(Road(r),"Not a road");
        var d=new Edit{id=id,build=r.m_buildIndex,start=r.m_startNode,end=r.m_endNode,old=r.Info};
        if(a[4]!="remove"){
            uint asset=UInt32.Parse(a[4]);Require(asset<PrefabCollection<NetInfo>.LoadedCount(),"Bad asset");
            d.target=PrefabCollection<NetInfo>.GetLoaded(asset);Require(Street(d.target),"Unsupported asset");
        }
        d.Execute(false);edit=d;return d.Json(0,false);
    }
    static string EditApply(string[] a){
        var d=edit;
        Require(d!=null && a.Length==7 && a[3]==d.ticket && a[4]==d.id.ToString() && a[6]==(d.target==null?"remove":"upgrade"),"Confirm exact edit and action");
        edit=null;
        Require(d.frame==Sim.m_currentFrameIndex&&d.index==Sim.m_currentBuildIndex&&d.expiry>=DateTime.UtcNow.Ticks&&d.cash==Money.InternalCashAmount,"Stale edit");
        int oldCost=d.cost,oldRefund=d.refund;d.Execute(false);
        Require(oldCost==d.cost && oldRefund==d.refund && d.cost<=Int32.Parse(a[5]) && d.cost<=d.cash && DateTime.UtcNow.Ticks<=Int64.Parse(a[1]),"Price or budget changed");
        plan=null;
        ushort result=d.Execute(true);
        Require(Money.InternalCashAmount-d.cash==d.refund-d.cost,"Cash mismatch, inspect before retry");
        return d.Json(result,true);
    }
 }
}
