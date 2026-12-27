using System;
using System.Collections.Generic;
using System.Text;
using ColossalFramework;
using UnityEngine;

namespace RockCity {
 static partial class Bridge {
    sealed class RoadCounts {
        public int other, stationary, blocked, buses, dwelling;
    }

    // A path can be ahead of the physical vehicle at a junction. Discard distant matches.
    static ushort CurrentRoad(ref Vehicle v, Vector3 here) {
        if (v.m_path == 0 || v.m_pathPositionIndex == 255 ||
            (v.m_flags & Vehicle.Flags.WaitingPath) != 0) return 0;
        var paths = Singleton<PathManager>.instance.m_pathUnits.m_buffer;
        PathUnit.Position pos;
        if (v.m_path >= paths.Length ||
            !paths[v.m_path].GetPosition(v.m_pathPositionIndex >> 1, out pos)) return 0;
        var segments = Net.m_segments.m_buffer;
        if (pos.m_segment == 0 || pos.m_segment >= segments.Length) return 0;
        var segment = segments[pos.m_segment];
        if (!Road(segment)) return 0;
        float radius = segment.Info.m_halfWidth + 4f;
        return (here - segment.GetClosestPosition(here)).sqrMagnitude <= radius * radius
            ? pos.m_segment : (ushort)0;
    }

    // A bus loading passengers may have no usable path. Match a unique nearby
    // stop-bearing road by its 3D midpoint, never a parallel street without a stop.
    static ushort StoppedAt(Vector3 here, List<ushort> stops) {
        ushort match = 0;
        foreach (ushort id in stops) {
            if ((Net.m_segments.m_buffer[id].m_middlePosition - here).sqrMagnitude > 400f) continue;
            if (match != 0) return 0;
            match = id;
        }
        return match;
    }

    static string Motion(string[] a) {
        Require(a.Length == 3, "No arguments");
        var status = Run(new string[] { a[0], a[1], "state" });
        var stops = new List<ushort>();
        var segments = Net.m_segments.m_buffer;
        for (int i = 1; i < segments.Length; ++i) {
            if ((segments[i].m_flags & (NetSegment.Flags.StopLeft | NetSegment.Flags.StopRight)) != 0
                && Road(segments[i])) stops.Add((ushort)i);
        }
        var counts = new Dictionary<ushort, RoadCounts>();
        var vehicles = Singleton<VehicleManager>.instance.m_vehicles.m_buffer;
        int observed = 0, unmatched = 0;
        const Vehicle.Flags mask = Vehicle.Flags.Created | Vehicle.Flags.Spawned |
            Vehicle.Flags.Deleted | Vehicle.Flags.Parking;
        for (int i = 1; i < vehicles.Length; ++i) {
            var v = vehicles[i];
            if ((v.m_flags & mask) != (Vehicle.Flags.Created | Vehicle.Flags.Spawned)
                || v.m_leadingVehicle != 0) continue;
            var info = v.Info;
            if (info == null || (info.m_vehicleType & VehicleInfo.VehicleType.Car) == 0) continue;
            observed++;
            bool bus = info.m_vehicleAI is BusAI;
            bool dwelling = bus && v.m_transportLine != 0 && (v.m_flags & Vehicle.Flags.Stopped) != 0;
            Vector3 here = v.GetLastFramePosition();
            ushort segment = dwelling ? StoppedAt(here, stops) : CurrentRoad(ref v, here);
            if (segment == 0) { unmatched++; continue; }
            RoadCounts row;
            if (!counts.TryGetValue(segment, out row)) counts.Add(segment, row = new RoadCounts());
            if (bus) {
                row.buses++;
                if (dwelling) row.dwelling++;
            } else {
                row.other++;
                if (v.GetLastFrameVelocity().sqrMagnitude < 0.01f) {
                    row.stationary++;
                    if (v.m_blockCounter > 0) row.blocked++;
                }
            }
        }
        var b = new StringBuilder("{\"state\":").Append(status).Append(",\"traffic\":").Append(Roads());
        b.Append(",\"motion\":{\"observed\":").Append(observed)
            .Append(",\"unmatched\":").Append(unmatched).Append(",\"rows\":[");
        foreach (var pair in counts) {
            if (b[b.Length - 1] != '[') b.Append(',');
            var v = pair.Value;
            b.Append('[').Append(pair.Key).Append(',').Append(v.other).Append(',')
                .Append(v.stationary).Append(',').Append(v.blocked).Append(',')
                .Append(v.buses).Append(',').Append(v.dwelling).Append(']');
        }
        return b.Append("]}}").ToString();
    }
 }
}
