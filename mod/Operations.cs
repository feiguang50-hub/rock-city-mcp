using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using ColossalFramework;
using ColossalFramework.UI;
using UnityEngine;

namespace RockCity {
 static partial class Bridge {
    static string savingName, saveStage;
    static bool prevBackground;
    static long deadline;
    static int priorSpeed;
    static string reason;
    static void InitOps(){
        prevBackground=Application.runInBackground;
        Application.runInBackground=true;
        savingName=null; saveStage="idle"; deadline=0; reason="idle"; route=null;ResetWatch();
    }
    public static void Stop(){
        var old=session;
        session=null;
        if(old==null)return;
        Application.runInBackground=prevBackground;
        try {
            var path=Path.Combine(dir,"session");
            if(File.Exists(path)&&File.ReadAllText(path)==old)File.Delete(path);
        } catch(Exception e){Debug.LogWarning(e.Message);}
    }
    // Only called by the Unity update hook. Never touch UI objects on the simulation thread.
    static string Save(string[] a){
        if(a[2]=="save"){
            Require(a.Length==4 && Regex.IsMatch(a[3],@"\A[a-z][a-z0-9-]{0,47}\z"),"Use a fresh lowercase save slug");
            Require(Sim.SimulationPaused && !Sim.ForcedSimulationPaused && !SavePanel.isSaving && deadline==0,"Pause first, no modal or save in progress");
            string path=Path.Combine(ColossalFramework.IO.DataLocation.saveLocation,a[3]+".crp");
            Require(!File.Exists(path),"Save already exists");
            var panel=UIView.library.Get<SavePanel>("SavePanel");
            Require(panel!=null && !panel.GetComponent<UIComponent>().isVisible,"Save panel unavailable or in use");
            Require(session==a[0] && DateTime.UtcNow.Ticks<=long.Parse(a[1],inv),"Expired save request");
            Require(panel.SaveGame(a[3]),"Native save busy");
            savingName=a[3];saveStage="started";
        }
        long size=0;
        if(savingName!=null){
            var file=new FileInfo(Path.Combine(ColossalFramework.IO.DataLocation.saveLocation,savingName+".crp"));
            if(file.Exists)size=file.Length;
            if(!SavePanel.isSaving)saveStage=size>0?"written":"failed";
        }
        return "{\"name\":"+Q(savingName??"")+",\"status\":"+Q(saveStage)+",\"bytes\":"+size+",\"busy\":"+Bool(SavePanel.isSaving)+"}";
    }
    static void EndRun(string why){
        if(deadline==0)return;
        Sim.SelectedSimulationSpeed=priorSpeed;
        Sim.SimulationPaused=true;
        deadline=0;reason=why;
    }
    public static void Frame(){
        if(session!=null && deadline!=0 && (Sim.m_currentFrameIndex%32==0 || DateTime.UtcNow.Ticks>=deadline))Guard();
    }
    static void Guard(){
        if(deadline==0)return;
        if(Sim.ForcedSimulationPaused||Sim.SimulationPaused){
            if(Sim.ForcedSimulationPaused && autoMilestone) closeUntil=DateTime.UtcNow.AddSeconds(3).Ticks;
            EndRun("paused");return;
        }
        if(DateTime.UtcNow.Ticks>=deadline){EndRun("elapsed");return;}
        var d=Singleton<DistrictManager>.instance.m_districts.m_buffer[0];
        if(Money.InternalCashAmount<0){EndRun("cash");return;}
        if(watching){
            if(goal>0 && d.m_populationData.m_finalCount>=goal){EndRun("population");return;}
            if(Singleton<VehicleManager>.instance.m_lastTrafficFlow<flowFloor){EndRun("traffic");return;}
            if(Money.InternalCashAmount<cashFloor){EndRun("reserve");return;}
        }
        bool startup=watching && startupUntil!=0 && d.m_populationData.m_finalCount<500;
        bool warming=startup && DateTime.UtcNow.Ticks<startupUntil;
        long limit=watching?maxLoad:100;
        if(100L*d.GetElectricityConsumption()>limit*d.GetElectricityCapacity() &&
           !(warming && d.GetElectricityCapacity()==0))EndRun("electricity");
        else if(100L*d.GetWaterConsumption()>limit*d.GetWaterCapacity() &&
           !(warming && d.GetWaterCapacity()==0))EndRun("water");
        else if(100L*d.GetSewageAccumulation()>limit*d.GetSewageCapacity() &&
           !(warming && d.GetSewageCapacity()==0))EndRun("sewage");
        else if(watching && !startup && Money.LastCashDelta<0)EndRun("deficit");
    }
    static string Budgets(string[] a){
        var services=new Dictionary<string,ItemClass.Service>{
            {"electricity",ItemClass.Service.Electricity},{"water",ItemClass.Service.Water},
            {"fire",ItemClass.Service.FireDepartment},{"police",ItemClass.Service.PoliceDepartment},
            {"health",ItemClass.Service.HealthCare},{"waste",ItemClass.Service.Garbage},
            {"roads",ItemClass.Service.Road},{"bus",ItemClass.Service.PublicTransport}};
        if(a.Length!=3){
            Require(a.Length==8 && Sim.SimulationPaused && services.ContainsKey(a[3]),"Expected service, old day/night, new day/night while paused");
            var s=services[a[3]];var sub=a[3]=="bus"?ItemClass.SubService.PublicTransportBus:ItemClass.SubService.None;
            int day=int.Parse(a[6]),night=int.Parse(a[7]);
            Require(day>=50 && day<=150 && night>=50 && night<=150,"Budget 50-150");
            Require(Money.GetBudget(s,sub,false)==int.Parse(a[4]) && Money.GetBudget(s,sub,true)==int.Parse(a[5]),"Budget changed");
            Money.SetBudget(s,sub,day,false); Money.SetBudget(s,sub,night,true);
        }
        var rows=new List<string>();
        foreach(var p in services){
            var sub=p.Key=="bus"?ItemClass.SubService.PublicTransportBus:ItemClass.SubService.None;
            rows.Add(Q(p.Key)+":["+Money.GetBudget(p.Value,sub,false)+","+Money.GetBudget(p.Value,sub,true)+"]");
        }
        return "{\"budgets\":{"+String.Join(",",rows.ToArray())+"}}";
    }
    static string Tiles(string[] a){
        var g=Singleton<GameAreaManager>.instance;
        if(a.Length!=3){
            Require(Sim.SimulationPaused && a.Length==5,"Pause and supply tile and exact price");
            int id=int.Parse(a[3]);Require(id>=0&&id<25 && g.CanUnlock(id%5,id/5),"Not purchasable");
            int price=g.CalculateTilePrice(id);
            const EconomyManager.Resource land=EconomyManager.Resource.LandPrice;
            long before=Money.InternalCashAmount;
            Require(price>0 && price==int.Parse(a[4]) && before>=price && Money.PeekResource(land,price)==price,"Price changed or insufficient funds");
            Require(Money.FetchResource(land,price,ItemClass.Service.None,ItemClass.SubService.None,(ItemClass.Level)0)==price,"Check debit");
            Require(g.UnlockArea(id) && before-Money.InternalCashAmount==price,"Check ownership and debit before continuing");
        }
        var rows=new List<string>();
        for(int id=0;id<25;id++){
            int x=id%5,z=id/5;
            bool can=g.CanUnlock(x,z);
            rows.Add("["+id+","+g.GetArea(x,z)+","+Bool(can)+","+(can?g.CalculateTilePrice(id):0)+","+V(g.GetAreaPositionSmooth(x,z))+"]");
        }
        return "{\"tiles\":["+String.Join(",",rows.ToArray())+"]}";
    }
 }
}
