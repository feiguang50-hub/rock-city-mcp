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
