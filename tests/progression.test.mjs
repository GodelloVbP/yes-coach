import { createRequire } from 'module';
import assert from 'assert';
const require = createRequire(import.meta.url);
const P = require('../progression.js');
let n = 0;
const t = (name, fn) => { fn(); n += 1; };
const H = (date, loads, reps, extra = {}) => ({ date, sets: loads.map((l, i) => Object.assign({ n: i + 1, load: l, reps: Array.isArray(reps) ? reps[i] : reps }, extra)) });
const base = { unit: 'kg', reps: '8', sets: 3, inc: 2.5, uw: 'kg', today: '2026-11-05' };
const S = (o) => P.suggest(Object.assign({}, base, o));

t('parseReps', () => {
  assert.deepEqual(P.parseReps('8'), { mode: 'fixed', n: 8 });
  assert.deepEqual(P.parseReps('10 per arm'), { mode: 'fixed', n: 10 });
  assert.deepEqual(P.parseReps('8-12'), { mode: 'range', lo: 8, hi: 12 });
  assert.deepEqual(P.parseReps('8 to 12'), { mode: 'range', lo: 8, hi: 12 });
  assert.deepEqual(P.parseReps('Max'), { mode: 'max' });
  assert.equal(P.parseReps(''), null);
  assert.equal(P.parseReps('until it burns'), null);
  // typed the way the app shows it in the other languages, and with a long dash
  for (const w of ['8 tot 12', '8 bis 12', '8 a 12', '8 à 12', '8 – 12', '8—12', '8 TOT 12', '8 bis 12 pro Arm']) assert.deepEqual(P.parseReps(w), { mode: 'range', lo: 8, hi: 12 }, w);
  assert.deepEqual(P.parseReps('Máx'), { mode: 'max' });
  assert.deepEqual(P.parseReps('8 al lado'), { mode: 'fixed', n: 8 });
  assert.equal(S({ reps: '8 bis 12', history: [H('2026-11-02', [60, 60, 60], 8)] }).load, 60); // 8 is the bottom of the range, not the goal
});
t('default increments', () => {
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', group: 'Legs', name: 'Squat' }), 2.5); // the smallest jump, also for the big lifts
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', group: 'Back', name: 'Deadlift' }), 2.5);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', minPlate: 0.5 }), 1); // two of the smallest plate
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', minPlate: 2.5 }), 5);
  assert.equal(P.defaultInc({ unit: 'kg', load_basis: 'per_side', minPlate: 2.5 }), 2.5);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', group: 'Chest', name: 'Bench press' }), 2.5);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Dumbbell', group: 'Chest' }), 2);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Plate-loaded machine', load_basis: 'per_side' }), 1.25);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Cable' }), 2.5);
  assert.equal(P.defaultInc({ unit: 'stack', equipment: 'Machine' }), 1);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', inc: 1 }), 1);
});
t('no history or no plan reps: nothing to say', () => {
  assert.equal(S({ history: [] }), null);
  assert.equal(S({ reps: '', history: [H('2026-11-02', [60, 60, 60], 8)] }), null);
  assert.equal(S({ unit: 'min', history: [H('2026-11-02', [60], 8)] }), null);
});
t('plan target newer than the last session wins; an older one does not', () => {
  const h = [H('2026-11-02', [60, 60, 60], 8)];
  assert.equal(S({ history: h, target: '65', targetAt: '2026-11-04' }), null);
  assert.equal(S({ history: h, target: '65' }), null);
  const r = S({ history: h, target: '65', targetAt: '2026-10-30' });
  assert.equal(r.load, 62.5);
});
t('one set: the sentence speaks of your set', () => {
  assert.equal(S({ sets: 1, history: [H('2026-11-02', [60], 8)] }).reason, '+2.5 kg: your set reached 8 last time');
  assert.equal(S({ sets: 1, unit: 'assist', inc: 5, history: [H('2026-11-02', [30], 8)] }).reason, '-5 kg: your set reached 8 last time');
});
t('the new weight missed, then the sets done lighter: no step up', () => {
  const day = (d) => H(d, [62.5, 60, 60], [6, 8, 8]);
  for (const history of [[day('2026-11-02')], [day('2026-11-02'), day('2026-10-30'), day('2026-10-27'), day('2026-10-24')]]) {
    const r = S({ history }); assert.equal(r.load, 60); assert.equal(r.kind, 'same'); assert.equal(r.reason, 'Same weight again: not every set reached 8');
  }
  assert.equal(S({ history: [H('2026-11-02', [70, 60, 60, 60], [3, 8, 8, 8])] }).load, 62.5); // a top set first, and then every planned set
  assert.equal(S({ history: [H('2026-11-02', [60, 60, 70], [8, 8, 3])] }).load, 62.5); // and one at the end
});
t('what is also done with dumbbells or an EZ-bar can go below the bar', () => {
  const at = (equipment, more) => S(Object.assign({ today: '2026-12-20', grid: P.gridOf(Object.assign({ unit: 'kg', equipment, bar: 20 }, more)), history: [H('2026-11-02', [20, 20, 20], 8)] })).load;
  assert.equal(at('Barbell'), 20);
  for (const e of ['Dumbbells or barbell', 'EZ-bar', 'Barbell or cable', 'Barbell or machine']) assert.ok(at(e) < 20, e + ' ' + at(e));
  assert.equal(at('EZ-bar', { ownBar: true }), 20); // the bar the person chose for it
});
t('fixed reps, every set reached: add the step', () => {
  const r = S({ history: [H('2026-11-02', [60, 60, 60], 8)] });
  assert.equal(r.load, 62.5); assert.equal(r.reps, 8); assert.equal(r.kind, 'up'); assert.equal(r.delta, 2.5);
  assert.equal(r.reason, '+2.5 kg: all 3 sets reached 8 last time');
});
t('more reps than planned still counts as reached', () => {
  assert.equal(S({ history: [H('2026-11-02', [60, 60, 60], [9, 8, 10])] }).load, 62.5);
});
t('fewer sets than planned: hold, no increase', () => {
  const r = S({ history: [H('2026-11-02', [60, 60], 8)] });
  assert.equal(r.load, 60); assert.equal(r.kind, 'same'); assert.match(r.reason, /2 of 3 sets/);
});
t('a set short for the first time: same weight', () => {
  const r = S({ history: [H('2026-11-02', [60, 60, 60], [8, 8, 6]), H('2026-10-30', [60, 60, 60], 8)] });
  assert.equal(r.load, 60); assert.equal(r.kind, 'same'); assert.match(r.reason, /not every set reached 8/);
});
t('short at the same weight twice: stuck', () => {
  const r = S({ history: [H('2026-11-02', [60, 60, 60], [8, 7, 6]), H('2026-10-29', [60, 60, 60], [8, 6, 6])] });
  assert.equal(r.load, 60); assert.equal(r.reason, 'Stuck at 60 kg: same weight again');
});
t('short at the same weight three times: ten percent down, to a loadable weight', () => {
  const sh = (d) => H(d, [60, 60, 60], [8, 6, 6]);
  const r = S({ history: [sh('2026-11-02'), sh('2026-10-29'), sh('2026-10-26')] });
  assert.equal(r.load, 55); assert.equal(r.kind, 'down'); // 54: whole steps of 2.5 from 60
  const r2 = S({ inc: 5, history: [sh('2026-11-02'), sh('2026-10-29'), sh('2026-10-26')] });
  assert.equal(r2.load, 55);
  const r3 = S({ inc: 1, history: [sh('2026-11-02'), sh('2026-10-29'), sh('2026-10-26')] });
  assert.equal(r3.load, 54);
});
t('a different weight in between breaks the run of misses', () => {
  const r = S({ history: [H('2026-11-02', [60, 60, 60], [8, 6, 6]), H('2026-10-29', [57.5, 57.5, 57.5], [8, 6, 6])] });
  assert.match(r.reason, /not every set reached/);
});
t('range: all sets at the top goes up and drops to the bottom', () => {
  const r = S({ reps: '8-12', history: [H('2026-11-02', [40, 40, 40], 12)] });
  assert.equal(r.load, 42.5); assert.equal(r.reps, 8); assert.equal(r.kind, 'up');
});
t('range: inside the range, one more rep per set up to the top', () => {
  const r = S({ reps: '8-12', history: [H('2026-11-02', [40, 40, 40], [12, 10, 9])] });
  assert.equal(r.load, 40); assert.deepEqual(r.repsBySet, [12, 11, 10]); assert.equal(r.reps, 12);
});
t('range: below the bottom is short', () => {
  const r = S({ reps: '8-12', history: [H('2026-11-02', [40, 40, 40], [9, 8, 7])] });
  assert.equal(r.load, 40); assert.match(r.reason, /not every set reached 8/);
});
t('low reps in the last logged RIR: no increase', () => {
  const r = S({ history: [H('2026-11-02', [60, 60, 60], 8, { rir: 0 })] });
  assert.equal(r.load, 60); assert.equal(r.kind, 'same'); assert.match(r.reason, /close to failure/);
  assert.equal(S({ history: [H('2026-11-02', [60, 60, 60], 8, { rir: 2 })] }).load, 62.5);
});
t('15 to 28 days off: same weight, no increase', () => {
  const r = S({ history: [H('2026-10-15', [60, 60, 60], 8)] });
  assert.equal(r.load, 60); assert.equal(r.kind, 'same'); assert.equal(r.reason, 'Back after 21 days: same weight as last time');
});
t('14 days is still normal', () => {
  assert.equal(S({ history: [H('2026-10-22', [60, 60, 60], 8)] }).load, 62.5);
});
t('over 28 days off: ten percent down', () => {
  const r = S({ history: [H('2026-09-20', [60, 60, 60], 8)] });
  assert.equal(r.load, 55); assert.equal(r.kind, 'down'); assert.equal(r.reason, 'Down to 55 kg: 46 days since your last session');
});
t('time off counts from the last time in any workout', () => {
  assert.equal(S({ seen: '2026-11-03', history: [H('2026-09-20', [60, 60, 60], 8)] }).load, 62.5);
  assert.match(S({ seen: '2026-10-15', history: [H('2026-09-20', [60, 60, 60], 8)] }).reason, /^Back after 21 days/);
  assert.match(S({ seen: '2026-08-01', history: [H('2026-09-20', [60, 60, 60], 8)] }).reason, /46 days/); // an older day says nothing
});
t('a heavier set on top of the working sets is no miss', () => {
  const day = (d) => H(d, [80, 80, 80, 90], [8, 8, 8, 3]);
  const up = S({ history: [day('2026-11-02'), day('2026-10-29'), day('2026-10-26')] });
  assert.equal(up.load, 82.5); assert.equal(up.reason, '+2.5 kg: all 3 sets reached 8 last time');
  assert.equal(S({ history: [H('2026-11-02', [80, 80, 80, 90], [8, 8, 8, 8])] }).reason, '+2.5 kg: all 4 sets reached 8 last time');
  // a miss at the working weight stays a miss, and heavier sets still fill the number of sets
  assert.match(S({ history: [H('2026-11-02', [80, 80, 80, 90], [8, 8, 6, 8])] }).reason, /not every set reached 8/);
  assert.equal(S({ history: [H('2026-11-02', [80, 80, 90], [8, 8, 3])] }).load, 82.5);
  // the reps to do next are counted from the working sets, and so is how hard it was
  assert.deepEqual(S({ reps: '8 to 12', history: [H('2026-11-02', [80, 80, 80, 90], [10, 9, 9, 3])] }).repsBySet, [11, 10, 10]);
  const hard = H('2026-11-02', [80, 80, 80, 90], [8, 8, 8, 3], { rir: 2 }); hard.sets[3].rir = 0; hard.sets[0].rir = 1; hard.sets[1].rir = 0.5;
  assert.equal(S({ history: [hard] }).load, 82.5);
  // assistance: less help than the working sets is the heavier set
  assert.equal(S({ unit: 'assist', inc: 5, history: [H('2026-11-02', [30, 30, 30, 20], [8, 8, 8, 3])] }).load, 25);
});
t('max reps: last best plus one, same weight', () => {
  const r = S({ reps: 'max', sets: 1, history: [H('2026-11-02', [20], 11)] });
  assert.equal(r.load, 20); assert.equal(r.reps, 12);
});
t('bodyweight: one more rep per set, then add load', () => {
  const r = S({ unit: 'bw', reps: '8-12', history: [H('2026-11-02', [null, null, null], [10, 9, 8])] });
  assert.deepEqual(r.repsBySet, [11, 10, 9]); assert.equal(r.load, null);
  const top = S({ unit: 'bw', reps: '8-12', history: [H('2026-11-02', [null, null, null], 12)] });
  assert.match(top.reason, /add some weight/); assert.equal(top.reps, 12);
  const cap = S({ unit: 'bw', reps: '8-12', history: [H('2026-11-02', [null, null, null], [12, 11, 12])] });
  assert.deepEqual(cap.repsBySet, [12, 12, 12]);
});
t('assistance: less help when the target is met', () => {
  const r = S({ unit: 'assist', inc: 5, history: [H('2026-11-02', [30, 30, 30], 8)] });
  assert.equal(r.load, 25); assert.equal(r.reason, '-5 kg: all 3 sets reached 8 last time');
  assert.equal(S({ unit: 'assist', inc: 5, history: [H('2026-11-02', [3, 3, 3], 8)] }).load, 0);
  assert.equal(S({ unit: 'assist', inc: 5, history: [H('2026-11-02', [30, 30, 30], [8, 8, 5])] }).load, 30);
});
t('warm-up, drop and test sets are ignored', () => {
  const h = H('2026-11-02', [60, 60, 60], 8);
  h.sets.push({ n: 4, load: 20, reps: 10, kind: 'warmup' }, { n: 5, load: 40, reps: 3, kind: 'drop' }, { n: 6, load: 80, reps: 1, kind: 'test' });
  assert.equal(S({ history: [h] }).load, 62.5);
});
t('steps that do not fit the plates are rounded', () => {
  assert.equal(S({ inc: 2, uw: 'kg', history: [H('2026-11-02', [20, 20, 20], 8)] }).load, 22);
  assert.equal(S({ unit: 'stack', inc: 1, uw: 'pin', history: [H('2026-11-02', [7, 7, 7], 8)] }).reason, '+1 pin: all 3 sets reached 8 last time');
});
t('the step the log shows', () => {
  assert.equal(P.learnInc([40, 40, 45, 45, 50, 50], 2.5), 5); // a machine that goes in fives
  assert.equal(P.learnInc([60, 60, 61, 61], 2.5), 1); // small plates
  assert.equal(P.learnInc([20, 20, 24, 24, 24], 2), 4); // two dumbbells, counted together
  assert.equal(P.learnInc([40, 40, 41, 45, 45], 2.5), 5); // one set at 41 is a slip
  assert.equal(P.learnInc([40, 40, 60, 60], 2.5), null); // a jump over weights, not a step
  assert.equal(P.learnInc([40, 40, 40], 2.5), null);
  assert.equal(P.learnInc([], 2.5), null);
  assert.equal(P.learnInc([null, '', 'x', 40, 40], 2.5), null);
});
t('where the step comes from', () => {
  assert.deepEqual(P.resolveInc({ unit: 'kg', inc: 2.3 }, [40, 40, 45, 45]), { inc: 2.3, from: 'set' });
  assert.deepEqual(P.resolveInc({ unit: 'kg' }, [40, 40, 45, 45]), { inc: 5, from: 'log' });
  assert.deepEqual(P.resolveInc({ unit: 'kg' }, [40, 40]), { inc: 2.5, from: 'usual' });
  assert.deepEqual(P.resolveInc({ unit: 'stack' }, [5, 5, 6, 6]), { inc: 1, from: 'log' });
  assert.deepEqual(P.resolveInc({ unit: 'bw' }, [5, 5, 6, 6]), { inc: 2.5, from: 'usual' });
  // a log made in kg, read in lb: 57.5 and 60 kg become 126.77 and 132.28 lb, a gap of 5.51
  assert.deepEqual(P.resolveInc({ unit: 'kg', lb: true }, [126.77, 126.77, 132.28, 132.28]), { inc: 5, from: 'log' });
  assert.deepEqual(P.resolveInc({ unit: 'kg', lb: true }, [100, 100, 102.5, 102.5]), { inc: 2.5, from: 'log' });
  assert.deepEqual(P.resolveInc({ unit: 'assist', lb: true }, [22.05, 22.05, 33.07, 33.07]), { inc: 10, from: 'log' });
});
t('big jumps: more reps first, about 1 per 3% above 10%, at most 4; only ranges on kg and assistance', () => {
  assert.equal(P.bigJumpReps('kg', { mode: 'range', lo: 8, hi: 12 }, 2.5, 60), 0); // 4%: a normal step
  assert.equal(P.bigJumpReps('kg', { mode: 'range', lo: 8, hi: 12 }, 2.5, 20), 1); // 12.5%
  assert.equal(P.bigJumpReps('kg', { mode: 'range', lo: 8, hi: 12 }, 2, 10), 4); // 20%
  assert.equal(P.bigJumpReps('kg', { mode: 'range', lo: 8, hi: 12 }, 2, 8), 4); // 25%, capped
  assert.equal(P.bigJumpReps('kg', { mode: 'fixed', n: 10 }, 2, 8), 0);
  assert.equal(P.bigJumpReps('stack', { mode: 'range', lo: 8, hi: 12 }, 1, 3), 0);
  assert.equal(P.bigJumpReps('bw', { mode: 'range', lo: 8, hi: 12 }, 2.5, 0), 0);
  // 8 kg dumbbells at the top of 10 to 15: not yet 10 kg, 4 more reps first, one rep more a set at a time
  const r = S({ reps: '10 to 15', inc: 2, history: [H('2026-11-02', [8, 8, 8], [15, 15, 15])] });
  assert.equal(r.load, 8); assert.equal(r.kind, 'same'); assert.deepEqual(r.repsBySet, [16, 16, 16]);
  assert.equal(r.reason, 'Same weight: the next step (+2 kg) is a big one, so 19 reps on every set first');
  const r2 = S({ reps: '10 to 15', inc: 2, history: [H('2026-11-02', [8, 8, 8], [19, 18, 17])] });
  assert.deepEqual(r2.repsBySet, [19, 19, 18]);
  // there: up
  const r3 = S({ reps: '10 to 15', inc: 2, history: [H('2026-11-02', [8, 8, 8], [19, 19, 19])] });
  assert.equal(r3.load, 10); assert.equal(r3.kind, 'up');
  // a normal step goes up at the top of the range as before
  assert.equal(S({ reps: '8 to 12', history: [H('2026-11-02', [60, 60, 60], 12)] }).load, 62.5);
  // hard at the top still holds the weight
  assert.equal(S({ reps: '10 to 15', inc: 2, history: [H('2026-11-02', [8, 8, 8], [15, 15, 15], { rir: 0 })] }).reason, P.REASONS.at_limit);
  // assistance: 10 kg less help from 20 kg is a big step
  const a = S({ unit: 'assist', reps: '6 to 10', inc: 10, history: [H('2026-11-02', [20, 20, 20], 10)] });
  assert.equal(a.load, 20); assert.equal(a.repsBySet[0], 11);
});
t('bodyweight under 5 reps twice: the assisted version is named', () => {
  const two = [H('2026-11-02', [null, null, null], [3, 2, 2]), H('2026-10-30', [null, null, null], [4, 3, 2])];
  const r = S({ unit: 'bw', reps: '5 to 8', history: two });
  assert.equal(r.reason, P.REASONS.bw_assist); assert.deepEqual(r.repsBySet, [4, 3, 3]);
  assert.equal(S({ unit: 'bw', reps: 'Max', history: two }).reason, P.REASONS.bw_assist);
  assert.equal(S({ unit: 'bw', reps: '5 to 8', history: [two[0]] }).reason, P.REASONS.bw_up); // once is not twice
  assert.equal(S({ unit: 'bw', reps: '5 to 8', history: [two[0], H('2026-10-30', [null, null], [5, 4])] }).reason, P.REASONS.bw_up);
});
t('pounds: usual lb steps, and the suggestion is a weight in lb', () => {
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', lb: true }), 5); // two 2.5 lb plates
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Barbell', lb: true, minPlate: 1.25 }), 2.5);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Dumbbell', lb: true }), 5);
  assert.equal(P.defaultInc({ unit: 'kg', equipment: 'Cable', lb: true }), 5);
  assert.equal(P.defaultInc({ unit: 'assist', lb: true }), 10);
  assert.equal(P.defaultInc({ unit: 'stack', lb: true }), 1); // a pin is a pin
  const up = S({ inc: 5, uw: 'lb', lb: true, history: [H('2026-11-02', [135, 135, 135], 8)] });
  assert.equal(up.load, 140); assert.equal(up.reason, '+5 lb: all 3 sets reached 8 last time');
  const off = S({ inc: 5, uw: 'lb', lb: true, today: '2026-12-20', history: [H('2026-11-02', [135, 135, 135], 8)] });
  assert.equal(off.load, 120); assert.match(off.reason, /^Down to 120 lb/); // 90% of 135, in the 5 lb steps that exist
});
t('the weights that exist', () => {
  assert.deepEqual(P.gridOf({ unit: 'kg', equipment: 'Barbell' }), { by: 2.5, from: 20 });
  assert.deepEqual(P.gridOf({ unit: 'kg', equipment: 'Barbell', bar: 15, minPlate: 0.5 }), { by: 1, from: 15 });
  assert.deepEqual(P.gridOf({ unit: 'kg', plates: true, lb: true }), { by: 5, from: 45 });
  assert.deepEqual(P.gridOf({ unit: 'kg', equipment: 'Dumbbell', lb: true }), { by: 5, from: 0 });
  assert.deepEqual(P.gridOf({ unit: 'assist', lb: true }), { by: 10, from: 0 });
  for (const e of [{ unit: 'kg', equipment: 'Dumbbell' }, { unit: 'stack', lb: true }, { unit: 'assist' }, { unit: 'kg', equipment: 'Plate-loaded machine', load_basis: 'per_side' }]) assert.equal(P.gridOf(e), null);
});
t('a new weight can be loaded, and the reason names that weight', () => {
  const sh = (L, d) => H(d, [L, L, L], [8, 6, 6]);
  const LB = 0.45359237;
  const run = (ex, L, o = {}) => S(Object.assign({ inc: P.resolveInc(ex, []).inc, grid: P.gridOf(ex), lb: ex.lb, unit: ex.unit, uw: ex.lb ? 'lb' : 'kg' }, o, { history: (o.days || ['2026-11-02', '2026-10-29', '2026-10-26']).map((d) => (o.up ? H(d, [L, L, L], 8) : sh(L, d))) }));
  const bar = { unit: 'kg', equipment: 'Barbell' }, db = { unit: 'kg', equipment: 'Dumbbell' };
  for (let L = 20; L <= 120; L += 2.5) {
    const r = run(bar, L);
    assert.ok((r.load - 20) % 2.5 === 0 && r.load >= 20 && (r.load < L || L === 20), L + ' -> ' + r.load);
    assert.ok(r.reason.includes(' ' + r.load + ' kg'), r.reason);
  }
  for (let L = 4; L <= 40; L += 2) { const r = run(db, L); assert.ok(r.load % 2 === 0 && r.load < L && r.load > 0, L + ' -> ' + r.load); }
  // an empty bar has nothing under it: the weight stays, with a reason that fits
  assert.equal(run(bar, 20).reason, 'Stuck at 20 kg: same weight again');
  assert.equal(run(bar, 20, { days: ['2026-09-20'] }).reason, 'Back after 46 days: same weight as last time');
  assert.equal(run(db, 2).load, 2);
  // a bar the app does not know (61 on it): steps from the last weight
  assert.equal(run(bar, 61, { up: true }).load, 63.5);
  // logged in lb (135), now in kg: the plates make 65, not 63.73, and the reason says how much more that is
  const kg = run(bar, 61.23, { up: true });
  assert.equal(kg.load, 65); assert.equal(kg.reason, '+3.77 kg: all 3 sets reached 8 last time');
  // logged in kg (60), now in lb
  const lbBar = { unit: 'kg', equipment: 'Barbell', lb: true };
  const lb = run(lbBar, 132.3, { up: true });
  assert.equal(lb.load, 140); assert.equal(lb.reason, '+7.7 lb: all 3 sets reached 8 last time');
  // an own step of 2.5 kg reads 5.51 lb
  const own = run(Object.assign({ inc: 2.5 / LB }, lbBar), 135, { up: true });
  assert.equal(own.load, 140); assert.equal(own.reason, '+5 lb: all 3 sets reached 8 last time');
  assert.equal(run(Object.assign({ inc: 5 * LB }, bar), 60, { up: true }).load, 62.5); // and 5 lb reads 2.27 kg
  assert.deepEqual(P.resolveInc(bar, [61.23, 61.23, 63.5, 63.5]), { inc: 2.5, from: 'usual' }); // a log in lb teaches no step in kg
});
t('assistance: easier is more help, and the words say so', () => {
  const sh = (d) => H(d, [30, 30, 30], [8, 6, 6]);
  const more = S({ unit: 'assist', inc: 5, history: [sh('2026-11-02'), sh('2026-10-29'), sh('2026-10-26')] });
  assert.equal(more.load, 35); assert.equal(more.reason, 'More help, 35 kg: you missed reps at this weight three sessions in a row');
  const off = S({ unit: 'assist', inc: 10, uw: 'lb', lb: true, grid: P.gridOf({ unit: 'assist', lb: true }), history: [H('2026-09-20', [33.07, 33.07, 33.07], 8)] });
  assert.equal(off.load, 40); assert.equal(off.reason, 'More help, 40 lb: 46 days since your last session');
  // less than a whole step left: the reason names what is left, and at 0 there is nothing left to take away
  const last = S({ unit: 'assist', inc: 5, history: [H('2026-11-02', [3, 3, 3], 8)] });
  assert.equal(last.load, 0); assert.equal(last.reason, '-3 kg: all 3 sets reached 8 last time');
  const none = S({ unit: 'assist', inc: 5, history: [H('2026-11-02', [0, 0, 0], 8)] });
  assert.equal(none.load, 0); assert.equal(none.kind, 'same'); assert.match(none.reason, /add some weight/);
});
console.log('progression ok,', n, 'groups');
