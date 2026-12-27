// Run from the repository root with Node.js and the official MCP JS SDK.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StdioClientTransport} from '@modelcontextprotocol/sdk/client/stdio.js';

const transport = new StdioClientTransport({
  command: process.argv[2] || 'python',
  args: ['-B', '-X', 'utf8', resolve('app/server.py'), '--demo'],
  stderr: 'inherit',
});
const client = new Client({name: 'rock-city-route-comparison', version: '1.0.0'});
try {
  await client.connect(transport);
  const {tools} = await client.listTools();
  assert.equal(tools.length, 10);
  assert(tools.every(tool => tool.annotations?.readOnlyHint));
  assert((await client.readResource({uri:'rockcity://guide'})).contents[0].text.includes('synthetic'));
  assert((await client.getPrompt({name:'play_city', arguments:{goal:'Compare routes'}})).messages.length);
  async function call(name, args = {}) {
    const result = await client.callTool({name, arguments:args});
    assert(!result.isError, result.content[0]?.text);
    const data = JSON.parse(result.content[0].text);
    if (result.structuredContent) assert.deepEqual(result.structuredContent, data);
    return data;
  }
  const {session, mode, synthetic} = await call('city_start');
  assert(mode === 'demo' && synthetic && session);
  const brief = await call('city_review', {session, detail:'next', target:40});
  assert.match(brief.reason, /utility/);
  assert(!brief.inspect);
  const query = {session, radius:40};
  const before = await call('city_coverage', query);
  const routes = [];
  const loops = [[[0,0],[100,0],[100,100]], [[0,0],[100,100],[0,100]]];
  const pair = await call('city_bus_plan', {...query, points:loops[0], compare_points:loops[1]});
  assert.deepEqual(pair.before, before);
  assert.equal(pair.difference.net_change, 2);
  assert.deepEqual(pair.difference.primary_only_examples, [4]);
  assert.deepEqual(pair.difference.comparison_only_examples, [6,7,8]);
  for (const [index, points] of loops.entries()) {
    const plan = await call('city_bus_plan', {...query, points});
    assert.deepEqual(plan.before, before);
    assert.equal(plan.stops.length, 3);
    const paired = index === 0 ? pair : pair.comparison;
    assert.deepEqual(plan.stops, paired.stops);
    assert.deepEqual(plan.projected, paired.projected);
    assert.deepEqual(plan.snapped, paired.snapped);
    routes.push({stops:plan.snapped, homes:plan.projected.covered,
      misses:plan.projected.gaps.map(g => g.building).sort((a,b) => a-b)});
  }
  const status = await call('city_bus_status', {session, point:[0,0]});
  assert.deepEqual(routes.map(r => r.homes), [5,7]);
  assert.deepEqual(routes[1].misses, [4]);
  assert.equal(status.lines_unlocked, false);
  assert.equal(status.depot_buildable, true);
  const denied = await client.callTool({name:'city_coverage', arguments:{...query, session:'stale'}});
  assert(denied.isError && denied.content[0].text.includes('Session changed'));
  assert.deepEqual(await call('city_coverage', query), before);
  const sample = {
    radius:before.radius, homes:before.gaps.map(g => [g.building, ...g.point]).sort((a,b)=>a[0]-b[0]),
    routes, linesUnlocked:status.lines_unlocked, depotBuildable:status.depot_buildable
  };
  const html = readFileSync('docs/route-lab.html', 'utf8');
  const recorded = JSON.parse(html.split('<script type="application/json" id="sample">')[1].split('</script>')[0]);
  assert.deepEqual(sample, recorded, 'Update the offline route lab after reviewing the demo response');
  console.log(JSON.stringify(sample));
} finally {
  await client.close();
}
