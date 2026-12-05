// Plate maths. Run: node tests/plates.test.mjs
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const { plan, PLATES, BARS, PLATES_LB, BARS_LB, warmups } = createRequire(import.meta.url)('../plates.js');
let n = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); n += 1; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); n += 1; };

eq(PLATES, [25, 20, 15, 10, 5, 2.5, 1.25], 'default plates');
eq(BARS, [20, 15, 10], 'bars');
eq(plan(100, 20).side, [25, 15], '100 kg on a 20 kg bar: 25 + 15 a side (two plates)');
eq(plan(60, 20).side, [20], '60 kg: one 20 a side');
eq(plan(20, 20).side, [], 'the empty bar');
ok(plan(20, 20).exact, 'the empty bar is exact');
eq(plan(62.5, 20).side, [20, 1.25], '62.5 kg: 20 + 1.25 a side');
eq(plan(142.5, 20).side.reduce((a, b) => a + b, 0), 61.25, '142.5 kg is 61.25 a side');
eq(plan(40, 15).side, [10, 2.5], '40 kg on a 15 kg bar: 12.5 a side');
eq(plan(30, 10).side, [10], '30 kg on a 10 kg bar');
// below the bar
ok(plan(15, 20).below, '15 kg is lighter than the bar');
// not buildable: 61 kg needs 20.5 a side; the nearest loads are 60 and 62.5
let r = plan(61, 20);
ok(!r.exact, '61 kg cannot be built');
eq([r.lower.total, r.upper.total], [60, 62.5], 'nearest loads around 61 kg');
// custom plate sets
r = plan(60, 20, [25, 15]);
ok(!r.exact, '60 kg cannot be built with 25 and 15 only (20 a side)');
eq(r.side, [], 'no plates for an unbuildable load');
r = plan(60, 20, [25, 10, 5]);
ok(r.exact, 'but 20 a side builds from 10 + 10 when 10 is there');
eq(r.side, [10, 10], '60 kg with 25, 10, 5: 10 + 10');
// the greedy choice would fail here: 30 a side from 25 and 10 and 20 is 20 + 10, not 25 + 5
eq(plan(80, 20, [25, 20, 10]).side, [20, 10], '80 kg with 25, 20, 10: 20 + 10');
// 40 a side from 25 and 20 and 10 prefers fewer plates
eq(plan(100, 20, [25, 20, 10]).side, [20, 20], '100 kg: 20 + 20 rather than 25 + 10 + 5');
ok(plan(100, 20, [25, 20, 10]).side.length === 2, 'fewest plates');
// junk in
ok(plan(0, 20) === null && plan('x', 20) === null && plan(NaN, 20) === null, 'junk gives null');
// a load with an odd decimal
r = plan(61.1, 20);
ok(!r.exact && r.lower.total <= 61.1 && r.upper.total >= 61.1, 'in between lower and upper');
// totals always add up
for (const total of [20, 22.5, 25, 47.5, 87.5, 102.5, 137.5, 182.5, 200, 227.5]) {
  const p = plan(total, 20);
  ok(p.exact, total + ' kg builds');
  eq(20 + 2 * p.side.reduce((a, b) => a + b, 0), total, total + ' kg adds up');
}
// warm-up ramp
const ramp = (t, b) => warmups(t, b).map((w) => w.load + 'x' + w.reps).join(' ');
eq(ramp(100, 20), '20x10 50x5 70x3 85x1', '100 kg ramp');
eq(ramp(60, 20), '20x10 30x5 42.5x3 50x1', '60 kg ramp rounds to 2.5');
eq(ramp(40, 20), '20x10 27.5x3 35x1', '40 kg: 50% is the bar, so it is skipped');
eq(ramp(39.5, 20), '', 'under 40 kg: none');
eq(ramp(100, null), '50x5 70x3 85x1', 'no bar: starts at 50%');
eq(ramp(100, 15), '15x10 50x5 70x3 85x1', 'bar of 15');
eq(ramp('x', 20), '', 'junk gives none');
eq(warmups(100, 20, true).map((w) => w.load + 'x' + w.reps).join(' '), '60x5 80x2', 'short ramp: two sets, no bar');
eq(warmups(40, 20, true).map((w) => w.load + 'x' + w.reps).join(' '), '25x5 32.5x2', 'short ramp at 40 kg');
ok(warmups(200, 20).every((w, i, a) => !i || w.load > a[i - 1].load), 'always climbing');
// pounds: lb plates and bars, the same maths
eq(PLATES_LB, [45, 35, 25, 10, 5, 2.5], 'lb plates');
eq(BARS_LB, [45, 35, 25, 15], 'lb bars');
eq(plan(225, 45, PLATES_LB).side, [45, 45], '225 lb on a 45 lb bar: two 45s a side');
eq(plan(185, 45, PLATES_LB).side, [45, 25], '185 lb: 45 + 25 a side');
eq(plan(140, 45, PLATES_LB).side, [45, 2.5], '140 lb: 45 + 2.5 a side');
const lb = plan(137, 45, PLATES_LB);
ok(!lb.exact && lb.lower.total === 135 && lb.upper.total === 140, '137 lb: nearest 135 and 140');
eq(warmups(225, 45, false, true).map((w) => w.load + 'x' + w.reps).join(' '), '45x10 115x5 160x3 190x1', 'lb ramp rounds to 5 lb');
eq(warmups(85, 45, false, true), [], 'under 90 lb: none');
console.log(n + ' checks passed');
