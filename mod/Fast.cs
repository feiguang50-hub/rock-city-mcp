using System;
using System.Collections.Generic;
using ColossalFramework;
using ColossalFramework.UI;
namespace RockCity {
 static partial class Bridge {
    static int goal,flowFloor,maxLoad,cashFloor;
    static bool watching,autoMilestone;
    static long closeUntil, startupUntil;
    static void ResetWatch(){
        startupUntil=0;watching=false;autoMilestone=false;closeUntil=0;
    }
    static void BeginWatch(string[] a){
        Require((a.Length==10 || a.Length==11) && deadline==0 && Sim.SimulationPaused && !Sim.ForcedSimulationPaused,"Pause and close modals");
        int ms=int.Parse(a[3]),speed=int.Parse(a[4]);
        Require(ms>=100 && ms<=300000 && speed>=1 && speed<=3,"100-300000ms, speed 1-3");
        ResetWatch();
        goal=int.Parse(a[5]);flowFloor=int.Parse(a[6]);maxLoad=int.Parse(a[7]);cashFloor=int.Parse(a[8]);
        Require(goal>=0 && flowFloor>=0 && flowFloor<=100 && maxLoad>=1 && maxLoad<=100 && cashFloor>=0 && (a[9]=="0"||a[9]=="1"),"Invalid watch limits");
        if(a.Length==11){
            Require(a[10]=="startup" && ms<=30000 && cashFloor>0 &&
                Singleton<DistrictManager>.instance.m_districts.m_buffer[0].m_populationData.m_finalCount<500,
                "Startup requires population below 500, positive reserve and at most 30 seconds");
            startupUntil=DateTime.UtcNow.AddSeconds(8).Ticks;
        }
        watching=true;autoMilestone=a[9]=="1";reason="running";priorSpeed=Sim.SelectedSimulationSpeed;
        deadline=DateTime.UtcNow.AddMilliseconds(ms).Ticks;
        Sim.SelectedSimulationSpeed=speed; Sim.SimulationPaused=false;Guard();
    }
    static void CheckMilestone(){
        if(closeUntil==0)return;
        if(DateTime.UtcNow.Ticks>closeUntil || !Sim.ForcedSimulationPaused){closeUntil=0;return;}
        try{
            if(UIView.ModalInputCount()!=1)return;
            var top=UIView.GetModalComponent();
            var panel=top==null?null:top.GetComponent<UnlockingPanel>();
            if(panel==null || !top.isVisible)return;
            var field=typeof(UnlockingPanel).GetField("m_Congrats",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic);
            var congrats=field==null?null:field.GetValue(panel) as UIComponent;
            if(congrats!=null && congrats.isVisible){closeUntil=0;panel.Hide();}
        }catch(Exception){closeUntil=0;}
    }
    static string Summary(string[] a){
        Require(a.Length==3,"No arguments");var status=Run(new string[]{a[0],a[1],"state"});
        return "{\"state\":"+status+",\"traffic\":"+Roads()+",\"alerts\":"+Utilities()+",\"finance\":"+Budgets(a)+",\"transit\":"+Lines()+"}";
    }
    static string Batch(string[] a){
        Require(a.Length>=5 && a.Length<=20 && (a[3]=="preview"||a[3]=="apply") && Sim.SimulationPaused && !Sim.ForcedSimulationPaused && deadline==0,"Invalid batch or city not paused");
        var ids=new HashSet<ushort>();var tasks=new List<string[]>();
        var previews=new List<string>();var done=new List<string>();
        for(int j=4;j<a.Length;j++){
            var f=a[j].Split(',');
            Require(f.Length==4 && ids.Add(ushort.Parse(f[0])),"Bad or duplicate block");
            var z=new string[]{a[0],a[1],"zone",f[0],f[1],f[2],f[3],"preview"};
            string row=Zone(z);Require(!row.StartsWith("{\"error\""),"Block changed: "+f[0]);
            previews.Add(row);tasks.Add(z);
        }
        string stop="null";
        if(a[3]=="apply")foreach(var z in tasks){
            z[7]="apply";
            try{
                string row=Zone(z);
                if(row.StartsWith("{\"error\"")){stop=Q("Block changed: "+z[3]);break;}
                done.Add(row);
            }catch(Exception e){stop=Q(e.Message);break;}
        }
        return "{\"previews\":["+String.Join(",",previews.ToArray())+"],\"completed\":["+String.Join(",",done.ToArray())+"],\"stop\":"+stop+"}";
    }
 }
}
