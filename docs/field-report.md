# A city crosses 20,000 residents

[Home](../README.md) · [Try a challenge](challenges.md)

The goal was to relieve waste pressure, connect a second district and grow without losing street greenery. This is one operator-assisted playthrough on Windows using **1.4.0-beta.1 and Bridge 4.6**. It predates the RC writer guard. The observations below are aggregates. No save or map is included.

![Three windows of traffic measurements](growth.svg)

## How to read the traffic samples

Each observation used a 24-second window at requested speed 3. Mean game traffic flow was 92.1%, 91.1% and 93.1%. Minimum flow was 91%, 90% and 92%. We counted the length of road segments with density at least 70 in at least two thirds of observations. A busy road can still move traffic well. Road length, population and travel demand all changed, so these windows cannot attribute an improvement to a particular upgrade.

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
