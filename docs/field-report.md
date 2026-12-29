# A city crosses 20,000 residents

[Home](../README.md) · [Try a challenge](challenges.md)

The goal was to relieve waste pressure, connect a second district and grow without losing street greenery. This is one operator-assisted playthrough on Windows using **1.4.0-beta.1 and Bridge 4.6**. It predates the RC writer guard. The observations below are aggregates. No save or map is included.

| Residents | Mean traffic flow | Minimum flow | Sustained high density |
|---:|---:|---:|---:|
| 15,039 | 92.1% | 91% | 911 m |
| 16,569 | 91.1% | 90% | 1,433 m |
| 20,196 | 93.1% | 92% | 627 m |

## How to read the traffic samples

Each observation used a 24-second window at requested speed 3. We counted the length of road segments with density at least 70 in at least two thirds of observations. A busy road can still move traffic well. Road length, population and travel demand all changed, so these windows cannot attribute an improvement to a particular upgrade.

The new northern district ended with 145 residential buildings, 84 workplaces and three cross-boundary road segments. All 145 homes were within 250 m of a bus stop, and 129 were within 250 m of a park. Citywide park proximity was only 48.1%. Distances use building centres and do not test walking access. Tree-lined roads grew from 11,139 to 18,919 metres.

## A transfer with a hidden cost

Stored waste fell from 15,067,583 to 12,911,716 units while total capacity remained 16,000,000. During one shorter interval the storage ratio fell from 85.5% to 82.9% while collection warnings rose from zero to three. Trucks moving material may be unavailable for pickup. The run included a restart and a reload. It ended with one waste warning.

A useful follow-up is to compare collection and transfer on separate copies of the same checkpoint. Record alerts, vehicles and remaining storage together. Stop if pickup deteriorates. The simulation chooses the vehicles and routes.

Two burnt power poles were rebuilt at zero quoted game cost. No collapsed facility was reported at the final inspection. This leaves other facility types and disconnected cables untested.

## Repeat the measurement

1. Use a disposable save. Record the city, session, frame, date, population and utility loads. Pause and make a new checkpoint.
2. In play or focus, call `city_watch` with the current session, `seconds=24`, `speed=3`, `wait=true` and `report="plan"`. Verify the stop. Keep the sample count, mean flow and high-density length.
3. Change one thing within budget. Account for partial work. Allow vehicles to return to upgraded roads before repeating the same window.
4. Keep failed trials and record interventions. Compare outcomes on the same cohort where possible. A restart or modal interruption belongs in the report.

## Street access

We replayed the final paused snapshot after the original run. The five lines were all buses, with 56 stops in total. The street estimate connected 453 saved road polylines at matching endpoints. All 1,154 residential centres could be attached within 64 m of a street.

| Service | Radius | Direct reach | Estimated street reach |
|---|---:|---:|---:|
| Bus stop | 250 m | 1,154 | 965 |
| Bus stop | 400 m | 1,154 | 1,141 |
| Park | 250 m | 555 | 212 |
| Park | 400 m | 883 | 456 |

In one block a nearby stop was 71.6 m away by direct distance. The nearest stop using the street model was 432.6 m away. Before adding a stop, look for an existing pedestrian cut-through and confirm the route can serve that side of the block.

The old export lacks road classes and node IDs. Matching endpoints can join roads at different elevations. Independent footpaths, crosswalks, exact entrances and vehicle routing are outside this estimate. These figures are a [local replay](../TESTING.md#street-access-replay) of a saved street network. They do not measure passenger trips.

## Testing a smaller park in the game

We loaded the same checkpoint with Bridge 4.6 and the development server (1.5.0.dev2). The live read used shared road node IDs, filtered street types and active parks. It reproduced all four counts above. The three streets suggested for the 13 homes beyond 400 m each had two curb candidates. They were far apart, so we left the five bus lines unchanged.

The first park search returned no proposals. It only considered the 9×8 regular park. A 5×5 dog park fit on a tree-lined street near two schools. The game quoted 3,000 and charged that amount. At first the building was complete but inactive. After 24 seconds at speed 3, the park was active and the same 1,154 residential IDs were still at the same positions.

| Park access | Before | Once active | Change |
|---|---:|---:|---:|
| Street estimate within 400 m | 456 | 516 | +60 |
| Street estimate within 250 m | 212 | 243 | +31 |
| Direct distance within 250 m | 555 | 592 | +37 |

The 400 m estimate matched the planner's forecast. Both measurements use the same distance model. Visits and pedestrian journeys were not measured.

We then spent 260 to close an 84 m gap in a tree-lined street near another school. Mean traffic flow over consecutive 24-second windows was 93.4% before the street work, then 92.7% and 92.3%. Sustained high-density length rose from 413 m to 1,235 m and then 1,479 m. A later 24-second window averaged 91.0% and had 1,843 m of sustained high density. Each of the three busiest excluded segments carried a bus stop flag. We kept those streets intact. These samples do not establish a traffic benefit or identify the cause of the change.

## Should we move a busy stop?

At 20,694 residents we paused and used the development server with Bridge 4.6 in observe mode. All three selected segments had a stop flag and a density reading of 100. The five existing lines reported no failed paths. The table shows estimated residential buildings that would lose access to **any** bus stop if only the indicated stop disappeared.

| Line | Stop position in the loop | Lost at 250 m | Lost at 400 m |
|---|---:|---:|---:|
| 2 | 11 | 21 | 8 |
| 2 | 12 | 51 | 10 |
| 1 | 12 | 34 | 0 |

Five candidate curbs were on adjacent, roughly aligned streets. Their density readings ranged from 72 to 88. Moving the twelfth stop of line 2 to one candidate would gain four homes and lose none at 400 m. At 250 m it would gain seven but lose fourteen. A different move on line 1 would trade four homes for four others at 250 m, hiding the change in the net count.

We kept all stops. Proximity to another line does not guarantee the same destination or service frequency. Neither these street estimates nor the density data show that a bus caused a queue. Vehicle sampling in Bridge 4.7 was not part of this run.

We checked the same stops again, counting only alternatives on the original line. Removing line 1's twelfth stop would leave 56 homes without line 1 within 400 m. All 56 still had another bus line nearby. Use the `same_line` counts to see this loss.

## A short school loop

We tried a new five-stop bus loop serving two schools in a separate save. A first proposal elsewhere in the city would have added 65 homes at 250 m but included two long detours. One pair of stops was only 146 m apart in a straight line and about 1,791 m apart along streets.

The school loop had no such gaps. It passed near two other lines. Before dispatch we estimated that it would bring 41 additional homes within 250 m. With all five stops in place, the street estimate went from 965 to 1,006 out of 1,154 residential buildings. At 400 m the gain was just five. Both counts use the same model as the forecast.

| Consecutive 24 s windows at speed 3 | Vehicles | Resident passenger average | Mean traffic flow | Waste alerts at end |
|---|---:|---:|---:|---:|
| 1 | 4 | 0 | 91.0% | 4 |
| 2 | 4 | 1 | 88.8% | 3 |
| 3 | 4 | 2 | 89.8% | 1 |
| 4 | 4 | 4 | 90.1% | 2 |
| 5 | 4 | 8 | 92.0% | 1 |
| 6 | 4 | 8 | 91.9% | 1 |

The game reported no failed paths. Even the most distant two stops were only an estimated 394 m apart on foot, compared with 939–3,429 m on the other five lines. Walking may be competitive. The last reading was eight, compared with 44–202 on the established lines. The new line had less time to accumulate passengers. We kept the experiment separate. The six samples show neither a long-term ridership trend nor a traffic benefit.

To check your own routes, pause and call `city_bus_status` with the session and a list of line numbers. For a closer look, pass one number. Each leg follows the shortest undirected street path between consecutive stops, including the return to the first. The tool flags legs more than twice as long as the straight distance with at least 250 m of extra travel. The estimate excludes free-standing footpaths, turn rules and actual vehicle routes.

## Tracking garbage warnings

At 21,406 residents two active landfills were 95.0% and 78.9% full. We ran two supervised transfers on a copy with Bridge 4.6. We checked both emptying flags after each transfer and sampled garbage warnings roughly every two seconds.

| Trial | Fuller site before → after | Warnings at start → peak → end | Follow-up with both sites collecting |
|---|---|---|---|
| 18 seconds | 95.0% → 91.0% | 0 → 0 → 0 | 0 → 1 → 0 in 18 seconds |
| 25 seconds | 91.5% → 88.0% | 0 → 6 → 6 | 6 → 6 → 0 in 24 seconds |

In the first follow-up, two factories each appeared in three samples. They never appeared together. In the second follow-up, one more building reported a problem before the count returned to zero. Disappearing warnings alone cannot identify a pickup or the responsible truck.

The second transfer exposed a delay in checking the stop condition. Both trials preceded the early pause change. Since v1.5.0, a transfer requests a pause when a sample contains at least four affected buildings. In a separate observation without a transfer we set `garbage_limit=1`. The game paused early at one warning and returned to its original speed. We tested the four-building trigger with simulated data. Polling can miss events between samples.

At a later checkpoint with 22,164 residents, one residential building reported garbage again. Both sites were collecting and their loads were 89.5% and 82.2%. The short-term storage drop did not prevent later service problems.

## Joining two dead ends

Two factories had collection warnings despite being close to a waste plant on the map. A 54 m gap between streets forced an estimated 1,384 m trip between their endpoints. A straight connection would have hit a factory. The game rejected the preview and we left the street alone.

We found a separate opportunity farther east. Two dead ends pointed toward unoccupied ground. Extending them to meet at a right angle shortened the street connection between their tips from 2,044 m to 320 m. A preview for two tree-lined legs quoted 2,400 in game currency. The final charge matched. Before resuming the game we compared the same 2,187 footprint records and 436 utility links. None changed. The game split the two legs into five segments. We traced all five by shared node IDs and checked the overhead line crossing.

We replayed the pre-construction data with the waste option and compared the result to a fresh calculation on the built road graph. Of 1,957 zoned buildings, 20 factories were at least one metre closer to an available waste facility. Ten gained at least 250 m. The original two factories saw no distance gain. These estimates ignore one-way restrictions and truck assignments.

| Consecutive 18 s windows at speed 3 | Mean flow | Sustained high density | Garbage warnings at end |
|---|---:|---:|---:|
| Before, first | 88.7% | 2,373 m | 1 |
| Before, second | 89.2% | 2,094 m | 1 |
| After, first | 90.5% | 1,941 m | 0 |
| After, second | 91.1% | 1,980 m | 0 |
| After, third | 91.8% | 1,411 m | 0 |

All five new segments registered traffic in each check. The population increased from 22,164 at construction to 22,359. Traffic and service demand change during play, so these short samples cannot isolate the effect of this street. An abandoned shop elsewhere still had a customer shortage warning.

## Getting to a shop

At 22,359 residents we inspected an abandoned shop with a customer shortage warning. A 400 m circle contained 79 residential buildings and two bus stops. The street estimate found none of either. The nearest home was about 900 m away along streets and the nearest bus stop was 976 m away. Buildings occupied the gaps between parallel streets. We tried serving the block by bus in a separate save.

We compared four loops while paused. The walking budget was 250 m per journey, including both the walk from home to a stop and the walk from a stop to the shop. All four proposals put a stop 49 m from the site. The second column counts homes newly within 250 m of any stop. The third counts homes beyond walking range of the shop that could reach it on the proposed line.

| Proposal | New stop coverage | One ride to the shop | Highest density at a proposed stop |
|---|---:|---:|---:|
| Short loop, 13 stops | 26 | 61 | 66 |
| Short loop, 14 stops | 32 | 58 | 66 |
| Southern loop, 14 stops | 32 | 112 | 50 |
| Southern loop, 13 stops | 32 | 112 | 61 |

We chose the 14-stop southern loop because it reached more homes and had less traffic at the proposed stops. All 14 stops matched the preview, the six original lines kept their stops and the game dispatched 17 buses. The same street calculation after opening still returned 112 homes. The route estimate uses stop order but omits turn restrictions, waits and actual vehicle paths.

| Consecutive 18 s windows at speed 3 | Resident passenger averages | Mean traffic flow by window |
|---|---|---|
| 1–4 | 0, 0, 0, 0 | 92.2%, 89.3%, 87.1%, 88.5% |
| 5–8 | 2, 3, 3, 5 | 90.9%, 91.2%, 90.7%, 89.3% |

By the end of the first window, a different store with a new building ID occupied the same site. The line still reported zero passengers. We cannot credit the bus with the redevelopment or tell where passengers got off. By the eighth check the other six lines reported 21–180 resident passengers each. We kept the new route in the trial save. A count of buildings in reach says little about how many people will ride.

## One decision at a time

We tested the development server on a live Bridge 4.6 save in focus mode. The city started with 23,860 residents. A projection to 25,000 at the current rate of enrolment needed 4,072 secondary school places. The city had 4,000. A high school and a small park both ranked first on the same site. We chose the school and checked its active flag after advancing. Capacity rose to 5,000. At the last check the new school reported 345 students.

We used the same 1,154 residential buildings and street network for two distance calculations. Excluding the new school put 363 homes within 400 m of a high school. Including it raised that count to 403. The calculation uses street centrelines and building offsets. It cannot show which students attend which school.

After ten traffic samples, the next review identified three adjoining streets beside a park. Upgrading those streets added 160 m of tree frontage and joined two separate networks. The number of connected groups of tree-lined roads fell from nine to eight. All 2,188 building IDs and the stops on seven bus routes survived the edit. The game reported 50,000 cents spent.

### What the fire exposed

An office fire blocked its frontage. Snapping to a different road gave a misleading distance. The planner now holds the incident on its original street and reports two estimates, one with blocked roads excluded and one assuming they reopen. We measured 1,620 m to the closest of the original standard stations and 572 m to a newly opened fire house with the street reopened. A second fire at a power plant interrupted the test. Both fires cleared and the plant was active again. The game did not identify which trucks responded.

### What a shorter answer leaves out

At 24,188 residents the city was paused at 95% traffic flow. In a single comparison, four tool calls for the full plan, horizon, dispatch and repairs returned 4,560 bytes of compact UTF-8 JSON. One next-priority query for 25,000 residents returned 656 bytes. It flagged projected water and sewage capacity under a 12% reserve assumption and skipped site searches. The measurements exclude tool definitions and protocol overhead. They do not measure tokens or establish equivalent detail. Request the full reports when comparing alternatives.
