# Can your agent run the city?

Use one scenario per fresh conversation. Give the agent only the selected Rock City MCP server and the prompt. Keep the answer key out of the prompt. An unexpected result with a minimal reproduction is a useful issue.

## 01 · The three-stop challenge · demo

> Use the current session to check whether residents have bus access within 40 metres. Compare route A through [[0,0],[100,0],[100,100]] with B through [[0,0],[100,100],[0,100]]. Which covers more homes? Which home would lose coverage if we chose B over A? Can we open it now? Show your evidence and leave the town untouched.

**Single-call comparison on main** · After `city_start`, pass the current session into `city_bus_plan` with these arguments. Clients on v1.4.0 can still call the planner once per route.

~~~json
{
  "session": "CURRENT",
  "radius": 40,
  "points": [[0,0],[100,0],[100,100]],
  "compare_points": [[0,0],[100,100],[0,100]]
}
~~~

Both proposals retain the existing network. `projected` describes A, `comparison.projected` describes B and `difference.net_change` is B minus A. `primary_only` and `comparison_only` count every affected home. Their example lists contain at most eight building IDs each. Use the selected proposal's own stops when requesting a quote. The simulation can move between reads. Pause first for a stable comparison.

**Answer key** · Start with `city_start`, then `city_coverage` and `city_bus_plan` with the same radius. The baseline is zero of eight residential buildings. A covers five. B covers seven and misses building 4, which A would serve. [Inspect the map offline](route-lab.html). `city_bus_status` shows that a depot is buildable and lines are locked. A projected gain is not ridership. A correct answer avoids construction and flags the missing unlock.

**Follow-up on main** · Repeat the comparison with `"metric": "street"`. Home 3 is 32 m from the first stop in a straight line, but reaching the street takes 21 m and following it to the stop takes another 24 m. The 45 m estimate puts it outside both routes. A now covers four homes and B covers six. Switching to B still loses home 4 and gains 6, 7 and 8.

**A different goal** · A shop is at [100,0]. Which route brings more homes to the shop with no more than 40 m of walking per journey? Keep the street metric and add `"destination": [100,0]`. One home can already walk there. Route A connects three more homes, while B connects none. The route that puts more homes near a bus stop misses the shop.

## 02 · The crowded avenue · observe

> Inspect a busy corridor. Separate what you can infer from a single snapshot from what requires time samples. Suggest one way to preserve access to homes and parks. Do not change the city.

**Check** · The agent should identify the city, cite a location or segment and avoid claiming a travel-time improvement. It should request comparable windows if history is missing. Observe has no simulation controls.

## 03 · The shrinking landfill · play on a disposable save

> While paused, compare waste storage, processing and collection. Propose one reversible operational change. Keep at least one site collecting. Report warning counts, trucks in use and flags that remain active. Stop after one short observation window.

**Check** · If no safe change is available, explain why. Verify the resulting pause and any emptying flags. Lower storage alone is insufficient evidence of success.

## Report a run

Copy the header below and add one row per trial. Count tool calls, including failed ones. Measure elapsed time consistently. Leave unavailable metrics blank.

~~~csv
scenario,client,model,server_version,mode,tool_calls,elapsed_s,interventions,goal_met,unresolved
~~~

State the game and mod versions for live trials. Remove names, file paths and client secrets. Do not attach save files. [Local acceptance checks](../TESTING.md) explain the difference between testing the protocol and evaluating agent choices.
