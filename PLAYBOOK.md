# Rock City MCP | AI operator guide
Cities: Skylines 1, Windows, Rock City Bridge 4.6. No previous chat or known city is required.
In demo mode use only the synthetic scenario. Call city_bus_plan with points=[[0,0],[100,0],[100,100]], compare_points=[[0,0],[100,100],[0,100]] and radius=40. Check city_bus_status and stop before making changes.
In live modes, the first preview or mutation holds the writer lock until this server exits. On writer contention, do not retry. Ask which client owns the session and keep reading if useful.
Use the user's language. Work on the user's requested city and objective only. Do not start or stop the game yourself unless asked. Keep the user's mouse and keyboard free.

## Efficient existing-city review

Call city_start once and confirm session. For a quick pulse call city_review. For planning pause and use city_review(detail="plan") to check park gaps, active transit proximity and low-traffic tree links. For traffic take city_watch(wait=true,report="plan",seconds=24,milestones=true) instead of polling. Confirm stop_verified and absence of report_error. If reporting fails inspect state, never repeat the simulation blindly. The default full report remains available. Focus mode limits the catalog to common planning tasks and still permits writes.

Compare equal windows after settling. Use both mean_flow and dense_m. Fewer than three distinct frames is insufficient. A density >=70 for two thirds of the window flags sustained load. Do not upgrade a street merely because one frame is busy. Review traffic.upgrades and green.options separately against the map. Each group uses its own parent target. Preserve trees, stops and connections. Each park option counts incremental homes near one proposed site. Recalculate after committing it.

## First minute
1. Call city_start({}). If ready=false report reason and next. If mode=observe, inspect only. Use city_health first, then city_overview({"session":"CURRENT"}) and verify the city before editing. Replace CURRENT with the actual session. Never copy example IDs. Only one AI should play at a time.
2. Record population, traffic_flow (higher is better), cash_cents, delta_cents, demand_rcw (residential, commercial, workplaces), warnings and power_raw/water_raw/sewage_raw [used,capacity]. Investigate warnings first. Use city_waste, city_shore, city_lines and city_services. Page the larger road, building, utility and block lists with offset and limit. Coordinates are [x,z] in metres, money is integer cents.
3. In play mode pause with city_pause(session,paused=true) before edits. Verify paused=true and forced=false. If forced, resolve the modal with the user. For major work make a separate checkpoint if authorized via city_save_as(session,name) using a fresh lowercase slug beginning with a letter, up to 48 letters, digits or hyphens. Never overwrite.
4. Choose one small change. Re-read after every commit. A preview is not a purchase. A batch may partially complete. Review completed, stop, spent_cents. Never resend a timed-out write. Check the relevant graph or city_save_status. A new session invalidates IDs and tickets.

## Quick checks for new cities

- Before bus planning call city_bus_status. If depot_buildable is true and no depot exists, pass a point on a connected service street even if lines_unlocked is false. Inspect sites and price, quote via city_service_preview and commit once via city_build_apply. Recheck active_depot, paths, vehicle counts and actual passengers after simulation. Avoid adding excess buses to a busy corridor.
- Use city_greenways(center,radius) to shortlist connected streets near parks and schools. Midpoint screening cannot catch every stop. Confirm street IDs with the map and batch preview. Keep an exit for future expansion before zoning.
- city_build_preview rejects straight same-network crossings without shared endpoints, duplicates, backtracking and some tight gaps. Split at shared nodes. Review warnings. Do not assume collision-free curves, terrain, mixed networks or buildings.
- For a short observation call city_watch(seconds=10,wait=true,milestones=true) and inspect stop_verified, state and health. For a new city with fewer than 500 residents and positive reserve only, startup=true permits an operating deficit for this run (maximum 30 seconds) and gives zero utility capacities up to eight seconds to initialize. Check costs and loads after every run. Never loop startup to conceal a shortage.

## Choose the shortest workflow

All tools below take the session returned by city_start unless their schema omits it. Call city_health for a compact baseline. Check detailed data only when needed. If the city is running, multiple reads can span different frames. Use the same box and radius before and after a change.

| Goal | Plan | Confirm and verify |
|---|---|---|
| Find a transit gap | city_coverage(service="bus",radius=250) → inspect gaps and city_map(layer="transit") | Use city_bus_plan with 3–24 ordered points along streets, including a transfer. For a second proposal pass compare_points in the same call. Compare projected with comparison.projected and check difference.primary_only before switching. Count changes use existing stops plus one proposal at a time. In play mode after checking unlocks, pass only the chosen stops to city_bus_preview, commit via city_bus_apply, then advance and check city_lines for bus_failed, vehicles and residents. |
| School or park | Compare city_health seat loads with city_coverage(service="primary", "secondary" or "park"). Pick one service per call. | Use city_services catalog ID → city_site_plan(asset,point) → city_service_preview(asset,block,offset) → city_build_apply. Check Active and utilities. Graduates take time. |
| Housing and jobs | Choose a serviced area with city_map(layer="vacancy"). city_zone_plan(box,zone,cells) selects whole blocks. Leave open space near the water. | Pass returned items unchanged to city_zone_batch twice, first with apply=false. Inspect demand, capacity and newly occupied sites after growth. |
| New roads or pipes | Check endpoint coordinates with city_roads or city_utilities. Use city_chain_plan(points,kind) to create connected items. | city_build_preview then city_build_apply. Check actual links. Split long lines. Never assume different proposed items are collision-free. |
| Congestion | city_corridors → city_road_info and city_map(layer="streets"). Look for a parallel route with city_shortcuts. | Check geometry, ownership, one-way restrictions and footprints. Preview one suggestion. Evaluate flow after traffic has rebuilt. |
| Upgrade streets | Checkpoint first. Choose 1–16 compatible streets and one unlocked target from city_road_types. | city_road_batch_preview → inspect each row → city_road_batch_apply(ticket,max_cents) within 120s on the same connection. Check completed old/new IDs, confirmed_spent_cents, stop and uncertain. Re-read the graph and buildings after any interruption. No automatic rollback. |

Box order is [minX,minZ,maxX,maxZ]. Proximity counts residential buildings equally, including buildings without verified occupants. No homes yields null percent. Zero destinations yields zero coverage for a populated area. Proposed stops are a geometry estimate. Watch for disconnected street networks. The site and shortcut searches are bounded samples. A lack of results does not rule out other sites.

### Starting from an empty map

Use city_tiles and city_roads to locate the owned tile and highway entrances. Verify inbound and outbound directions. Preview short, inexpensive two-way streets before placing buildings. Inspect terrain, leave room for interchanges and budget for a water source, sewage disposal, pipes and power. If a service is locked, check the current catalog instead of guessing asset IDs. Use city_survey to verify service reach. A new unpowered block may require a power link or initial manual selection through city_zone_preview. Zone small areas and check the first simulation interval before expanding. If terrain or water direction is uncertain, report the uncertainty.

### Bounded growth

From a paused city use city_watch with the user's population goal and reserve. Poll city_state every 5–10 seconds until paused. Inspect run_status and city_health before resuming. If the threshold already fails, address the cause first. Finish paused, check city_lines, city_waste and finances, and report unresolved alerts. For authorized saves use a fresh name and verify metadata. Keep the original checkpoint intact.


## Practical recipes
- Find an occupied area with city_buildings or city_roads. Use city_survey({"points":[[80,120],[120,120]]}) with actual nearby coordinates. Check ownership, water, sewage, electricity and pollution. Follow terrain and existing streets. Leave green corridors and waterfront space. Keep industrial traffic away from homes. Check city_road_info for busy approaches and direction. High density is a clue, not proof of a jam.
- Housing on existing serviced streets: city_district_plan(session,x,z,radius=250,cells=60,zone="residential"). Inspect proposed items. Pass their block/build/mask/zone to city_zone_batch(session,items,apply=false), then the same items with apply=true. At most 16 distinct blocks. Never invent masks. Check city_blocks again.
- Construction syntax example only: city_build_preview({"session":"CURRENT","items":[{"kind":"trees","start":[80,120],"end":[160,120]}]}). Check the actual site first. Segment length 16–320 m. Build connections in sequence. Check total_cents against the budget and reserve. city_build_apply(session,ticket,max_cents) consumes the ticket once within 180 seconds. New construction previews replace the previous ticket. Requote if the frame, balance or build index changes.
- Services: city_services → city_sites → city_service_preview → city_build_apply. Waste: use city_waste id and build for city_emptying. Start one full landfill at a time when other plants have space. Check vehicles, stored, alerts and traffic, then switch enabled=false to resume collection.
- Water: city_shore lists assets. Choose unlocked shore=true, children=0. Check power and river direction. Keep intakes upstream away from sewage. city_shore_scan(session,asset,x,z,dx,dz,count) samples seeds. Requote a seed via city_shore_preview then city_build_apply. Read the new building id and node from city_shore. city_connect_preview(session,building,target_node=0) searches nearby pipe nodes. Verify the target is on the main network, apply separately and verify capacity after advancing.
- Transit: city_bus_stops → city_bus_preview → city_bus_apply → city_lines. Check vehicles after advancing. Budget changes require previous and target day/night percentages. Land purchases require the current quote.
- Observe effects with city_watch({"session":"CURRENT","seconds":10,"speed":2,"goal":0,"min_flow":85,"max_load":95,"reserve_cents":500000,"milestones":false}). Adapt thresholds to the user and city. Poll city_state until paused. Inspect run_status. Avoid unbounded speed changes. End paused unless asked otherwise. Compare before/after, report remaining warnings, distinguish observed results from proposals and name any new save.

## 中文起步指令
先调用 city_start，确认城市和模式，读取 city_overview。先报告交通、财政、水电、排污和报警。按我的目标分批操作，施工前先报价，每次提交后复查，短时推进后暂停。不得覆盖存档。

## Spatial tools (v1.1)
After city_start use city_map(session,layer="land") then "traffic", "transit", "services", "terrain", "vacancy", "utilities" or "access". Inline PNG, no camera changes. For a local view supply both center=[x,z] and span=600. X increases right, Z up. Pixel (560,560) is the center. Convert to world metres using span/1080. Auto view fits built districts. For nonvisual clients use city_nearby(session,point=[x,z],radius=200) to identify road IDs, alerts, nearby buildings, unzoned blocks, transit proximity and point utilities. Confirm actual connectivity before editing. Traffic is density, terrain is ground height, access measures only straight-line distance to vanilla elementary schools. Stop circles are 250m geometric buffers. No inference of service capacity, routing or water surface from those layers.

## Road edits in 1.2
Use city_map(layer="streets"), city_road_info and city_road_types. Save a new checkpoint first. Confirm a paused session. Prefer equal-width street upgrades. Use city_road_preview(session,segment,target) with a current asset ID, or target="remove" for vacant streets only. Inspect nodes, names, cost and refund. Commit with city_road_apply(session,ticket,segment,action,max_cents), action="upgrade" or "remove". Single use, 120 seconds. Read result_segment, the old ID can be recycled. Build and verify diversions before removing any obsolete street. No atomic multi-edit or automatic rollback. Recheck cash, graph, buildings and transit after each change or error. Density initially resets to zero. Wait for traffic to return before comparing. Never edit live stops, original highways or protected roads.

## Plan beyond the next watch

1. Pause. Call city_horizon(session,target=15000,reserve=12). Each phase lists constraints above the chosen utilization limit. add_capacity is extra native capacity needed at target, including reserve on utilities only. Null safe_population means no observed demand. Check local pipe and power links separately.
2. Inspect city_map. The planner probes up to 32 straight cardinal exits and 128 low-density frontage blocks by centre, preferring nearby bus stops. Park and bus proximity use 250 m straight lines. Confirm road crossings, slopes, civic fit and service coverage. Pass exclude to city_zone_plan for this round. It affects only that call. Other blocks can still overlap a site.
3. Use bounded city_watch. After frames advance, pass the returned horizon baseline as previous to the next city_horizon in this session. This carries peak per-capita demand and prioritizes eligible sites. Reset after structural changes if needed. Landfill estimated_days_left extrapolates positive net storage change over at least seven in-game days at unchanged capacity. Emptying and transfers can distort it. Null means no estimate. Check city_waste separately for truck use. Repeat traffic windows before widening roads.
4. For city_road_batch_apply pass the quote total_cents as max_cents.

## Regional growth and maintenance

- Pause and inspect city_expansion. Use city_map with layer=region to locate border densities, bus stops, parks, waste facilities and collection alerts. Crossings count segments by endpoints, including highways. Check their types and routes. A 7 by 7 dry-ground and slope sample cannot establish site feasibility. Prefer multiple separated entrances. Requote every tile after a purchase. Reserve the next exits before zoning. Survey water and power at the far edge of each block.
- city_dispatch uses active facilities, processing buffer space and buildings reporting garbage. It recommends draining the fullest site from 85% if spare plant space is at least 180000 and there is at most one collection alert. Resume collection if its load falls to 70%, other storage hits 98%, buffers fall below 60000 or four buildings report trouble. These are operating heuristics. Review individual routes and vehicles with city_waste.
- In play, city_waste_cycle takes one decision, runs a guarded interval and checks whether to stop a transfer. It may leave native emptying active. Check city_waste before saving. If interrupted inspect both city_state and city_waste. Avoid replaying mutations.
- Inspect city_repairs. Only use an unblocked result, after a separate checkpoint. Send building, build, cost_cents and the inspected frame to city_repair. A successful rebuild clears the collapsed state through native relocation in place. The game calculates cost, which can be zero for poles. Private buildings, active fires, compound facilities and unfinished search operations are excluded. Recheck power links, flags and readiness after advancing.
