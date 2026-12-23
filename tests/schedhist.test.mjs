// Schedule history and consistency (schedhist.js): the scheduling cases of the handover, on fixed fixtures. Run: node tests/schedhist.test.mjs
// Dates are real: 2027-01-04 is a Monday. "today" is Wednesday 2027-02-03 unless a case says otherwise, so the four weeks counted are
// the weeks of 01-04, 01-11, 01-18 and 01-25.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const SH = createRequire(import.meta.url)('../schedhist.js');
let n = 0;
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); n += 1; };

const TODAY = '2027-02-03';
const W = ['2027-01-04', '2027-01-11', '2027-01-18', '2027-01-25']; // the Mondays of the four weeks
const at = (ws, i) => SH.addDays(ws, i); // Mon 0 .. Sun 6
const fixed = (days) => ({ v: 1, mode: 'fixed', days });
const rotation = (days, per) => ({ v: 1, mode: 'rotation', days, per });
const MWF = fixed(['Mon', 'Wed', 'Fri']);
const hist = (e = MWF, from = W[0]) => ({ [from]: e });
// one finished workout: 10 of 10 planned working sets unless said otherwise
const done = (date, work = 10, planned = 10, extra = {}) => Object.assign({ date, tpl: 'push', adhoc: false, work, planned }, extra);
// the three workouts of a Mon/Wed/Fri week
const mwf = (ws) => [0, 2, 4].map((i) => done(at(ws, i)));
const full = () => W.flatMap(mwf);
const run = (o) => SH.consistency(Object.assign({ hist: hist(), weeks: {}, sessions: [], today: TODAY, n: 4 }, o));
const pick = (r) => [r.completed, r.planned, r.partial, r.missed, r.skipped];

// ---- the weekly cases
eq(pick(run({ sessions: full() })), [12, 12, 0, 0, 0], 'three fixed workouts a week, all done: 12 of 12');
eq(pick(run({ sessions: full().filter((s) => s.date !== at(W[1], 2)) })), [11, 12, 0, 1, 0], 'one missed: 11 of 12');
eq(pick(run({ sessions: full().filter((s) => s.date !== at(W[1], 2)), weeks: { [W[1]]: { moves: { 'push@Wed': 'skip' } } } })), [11, 11, 0, 0, 1], 'one skipped on purpose: 11 of 11, 1 skipped');
{
  const s = full().map((x) => (x.date === at(W[2], 4) ? done(x.date, 3, 10) : x));
  eq(pick(run({ sessions: s })), [11, 12, 1, 0, 0], 'one partial: 11 of 12, 1 partial');
  // the workout carries the sets it planned (plan_sets), so a plan changed afterwards is never read again: a partial one stays partial
  eq(SH.isPartial(4, 10), true, '4 of 10 is partial');
  eq(SH.isPartial(5, 10), false, '5 of 10 is half: complete');
  eq(SH.isPartial(0, 0), false, 'a workout with no planned sets (an import, a log with no training day) is complete');
}
{
  const h = { [W[0]]: MWF, [W[2]]: fixed(['Mon', 'Tue', 'Thu', 'Sat']) };
  const r = run({ hist: h });
  eq([r.planned, r.missed], [14, 14], 'two weeks of three and two of four: 14 planned');
}
{
  // rotation: the configured number a week, else the number of training days
  const tpls = { a: {}, b: {} };
  const sc = { enabled: true, mode: 'rotation', days: ['Mon', 'Wed', 'Fri', 'Sat'], rotation: ['a', 'b'] };
  eq(SH.effective(Object.assign({ per_week: 3 }, sc), tpls).per, 3, 'rotation with per_week: that number');
  eq(SH.effective(sc, tpls).per, 4, 'rotation without per_week: the training days');
  eq(SH.effective(Object.assign({ per_week: 6 }, sc), tpls).per, 4, 'more sessions than days cannot be placed: the days');
  eq(run({ hist: hist(rotation(['Mon', 'Wed', 'Fri', 'Sat'], 3)) }).planned, 12, 'rotation, 3 a week, 4 weeks: 12');
}
// the application unopened: the history alone says what was asked
{
  const h = { [W[0]]: MWF, [W[3]]: fixed(['Mon', 'Tue', 'Wed', 'Fri']) };
  const r = run({ hist: h, sessions: [] });
  eq(r.planned, 13, 'a schedule change after unopened weeks keeps the earlier weeks as they were');
  eq(r.missed, 13, 'and nothing logged is missed, not forgotten');
}

// ---- moves between weeks
{
  const sun = fixed(['Mon', 'Wed', 'Sun']);
  const wk1 = [done(at(W[0], 0)), done(at(W[0], 2))]; // the Sunday workout of week 1 is not done there
  const wk2 = [done(at(W[1], 0)), done(at(W[1], 0), 10, 10, { tpl: 'pull' }), done(at(W[1], 2)), done(at(W[1], 6))]; // Monday carries two
  const base = { hist: hist(sun), today: '2027-01-20', n: 2, sessions: wk1.concat(wk2) };
  const moved = run(Object.assign({}, base, { weeks: { [W[0]]: { moves: { 'push@Sun': at(W[1], 0) } } } }));
  eq(pick(moved), [6, 6, 0, 0, 0], 'Sunday moved to Monday: 2 of 2 and 4 of 4, the obligation went with it');
  eq(pick(run(Object.assign({}, base, { weeks: {} }))), [5, 6, 0, 1, 0], 'unmoved, the same log is a miss in week 1 and the extra of week 2 covers nothing');
  // moved again: only the last destination counts, once
  const twice = run(Object.assign({}, base, { weeks: { [W[0]]: { moves: { 'push@Sun': at(W[1], 2) } } } }));
  eq([twice.planned, twice.completed], [6, 6], 'moved again, the final destination counts once');
  // moved back into its own week
  const back = run(Object.assign({}, base, { weeks: { [W[0]]: { moves: { 'push@Sun': at(W[0], 5) } } } }));
  eq([back.planned, back.missed], [6, 1], 'moved back into its own week: no transfer, the Sunday workout is asked for in week 1 again');
  // moved, then skipped: excluded once, from the week it was planned in
  const skip = run(Object.assign({}, base, { weeks: { [W[0]]: { moves: { 'push@Sun': 'skip' } } } }));
  eq([skip.planned, skip.skipped, skip.missed], [5, 1, 0], 'moved then skipped: out of the count once, 5 planned, 1 skipped');
  // moved to the next week and then replaced there (Replace with writes the skip and the marker in the week the workout was planned
  // in, and the new workout in the week it is trained in): the obligation went with it, the replacement fills it
  const replaced = { [W[0]]: { moves: { 'push@Sun': 'skip', 'repl:push@Sun': at(W[1], 0) } }, [W[1]]: { adds: { [at(W[1], 0)]: ['pull'] } } };
  eq(pick(run(Object.assign({}, base, { weeks: replaced }))), [6, 6, 0, 0, 0], 'moved to the next week, then replaced there: 2 of 2 and 4 of 4, not 2 of 3 and 4 of 3');
  // the same, and the replacement is not done: the miss is in the week the workout was moved to
  const noRepl = wk1.concat([done(at(W[1], 0)), done(at(W[1], 2)), done(at(W[1], 6))]);
  eq(pick(run(Object.assign({}, base, { sessions: noRepl, weeks: replaced }))), [5, 6, 0, 1, 0], 'and not done there: the miss belongs to the week it moved to');
  eq(SH.weekMoves(SH.weekPlan(hist(sun), W[0]), replaced[W[0]]).out.map((o) => o.to), [at(W[1], 0)], 'a replaced workout is handed to the date of its replacement');
  // replaced within its own week: it stays in that week
  eq(SH.weekMoves(SH.weekPlan(hist(sun), W[0]), { moves: { 'push@Sun': 'skip', 'repl:push@Sun': at(W[0], 3) } }).inweek.map((o) => o.to), [at(W[0], 3)], 'replaced the same week: the obligation stays in the week');
  // a workout moved in from a week before the history began is not asked for
  const before = run(Object.assign({}, base, { weeks: { '2026-12-28': { moves: { 'push@Mon': at(W[1], 1) } } } }));
  eq(before.planned, 6, 'a move out of an unknown week adds nothing');
  // a move across the edge of the window: the obligation leaves the window with it
  const out = run({ hist: hist(sun), today: '2027-01-20', n: 2, sessions: wk1.concat([done(at(W[1], 0)), done(at(W[1], 2))]), weeks: { [W[1]]: { moves: { 'push@Sun': at(W[2], 0) } } } });
  eq(out.planned, 5, 'moved to a week after the window: not counted in it');
}

// ---- other cases
{
  // extras never lift the figure, and a surplus in one week covers no miss in another
  const s = mwf(W[0]).concat([done(at(W[0], 1)), done(at(W[0], 5))], mwf(W[1]).slice(0, 2), mwf(W[2]), mwf(W[3]));
  const r = run({ sessions: s });
  eq([r.completed, r.planned, r.missed], [11, 12, 1], 'extra workouts add nothing and do not cover a miss elsewhere');
  // a custom workout or one with no training day is no qualifying workout
  eq(run({ sessions: [done(at(W[0], 0), 10, 10, { adhoc: true }), done(at(W[0], 2), 10, 10, { tpl: null })] }).completed, 0, 'custom and imported workouts are not planned workouts');
  // a replaced workout is not a skip: the new one was trained in its place
  const rep = run({ sessions: full(), weeks: { [W[1]]: { moves: { 'push@Wed': 'skip', 'repl:push@Wed': at(W[1], 2) }, adds: { [at(W[1], 2)]: ['pull'] } } } });
  eq(pick(rep), [12, 12, 0, 0, 0], 'replaced, not skipped: still 12 of 12');
  // the replacement as the app logs it: another training day, put on the date with adds. It fills the slot, it is no extra
  const repWed = full().map((x) => (x.date === at(W[1], 2) ? done(x.date, 10, 10, { tpl: 'pull' }) : x));
  eq(pick(run({ sessions: repWed, weeks: { [W[1]]: { moves: { 'push@Wed': 'skip', 'repl:push@Wed': at(W[1], 2) }, adds: { [at(W[1], 2)]: ['pull'] } } } })), [12, 12, 0, 0, 0], 'a replacement of another training day fills the replaced slot');
  eq(pick(run({ sessions: repWed })), [12, 12, 0, 0, 0], 'without the markers the Wednesday workout is simply the planned one');
  // replaced, and the replacement is not trained: the replaced workout's slot is open, missed
  eq(pick(run({ sessions: full().filter((s) => s.date !== at(W[1], 2)), weeks: { [W[1]]: { moves: { 'push@Wed': 'skip', 'repl:push@Wed': at(W[1], 2) }, adds: { [at(W[1], 2)]: ['pull'] } } } })), [11, 12, 0, 1, 0], 'replaced and not trained: a miss, not a skip');

  // Extras. "Change today's workout" on a Monday whose planned day is not the one chosen: the chosen day is added on the Monday and the
  // planned workout moves to Tuesday. Training the added day on Monday, then Wednesday and Friday, does not do Tuesday's workout.
  const swapWeek = { [W[1]]: { moves: { 'push@Mon': at(W[1], 1) }, adds: { [at(W[1], 0)]: ['pull'] } } };
  const swapped = (tue) => full().filter((s) => s.date !== at(W[1], 0)).concat([done(at(W[1], 0), 10, 10, { tpl: 'pull' })], tue ? [done(at(W[1], 1))] : []);
  eq(pick(run({ sessions: swapped(false), weeks: swapWeek })), [11, 12, 0, 1, 0], 'the added workout covers no miss: Tuesday is missed, 11 of 12, not 12 of 12');
  eq(pick(run({ sessions: swapped(true), weeks: swapWeek })), [12, 12, 0, 0, 0], 'trained on the Tuesday it moved to, and the added workout is still no extra obligation: 12 of 12');
  // an added workout on a rest day, with a planned workout missed in the same week
  const restAdd = { [W[0]]: { adds: { [at(W[0], 1)]: ['pull'] } } };
  const noMon = full().filter((s) => s.date !== at(W[0], 0)).concat([done(at(W[0], 1), 10, 10, { tpl: 'pull' })]);
  eq(pick(run({ sessions: noMon, weeks: restAdd })), [11, 12, 0, 1, 0], 'a workout added on a rest day does not cover a miss in the week');
  // a workout of the week done on another day than planned, with no move and nothing added, is the planned one done late (as the week view reads it)
  eq(pick(run({ sessions: noMon.map((s) => (s.date === at(W[0], 1) ? Object.assign({}, s, { tpl: 'push' }) : s)) })), [12, 12, 0, 0, 0], 'a planned workout done a day late without moving it is done');
  // one workout is one workout: the same date and training day listed twice fills one slot, not two
  eq(pick(run({ sessions: full().filter((s) => s.date !== at(W[0], 2)).concat([done(at(W[0], 0))]) })), [11, 12, 0, 1, 0], 'a date and training day listed twice counts once');
  // partial workouts fill their own slot as partial and never cover another slot
  eq(pick(run({ sessions: full().filter((s) => s.date !== at(W[0], 2)).concat([done(at(W[0], 1), 2, 10)]) })), [11, 12, 1, 0, 0], 'a partial workout on a day off fills the open slot as partial');
  // rotation weeks have no dates for their slots: the week's number, filled by workouts that are no extras
  {
    const rot = hist(rotation(['Mon', 'Wed', 'Fri', 'Sat'], 3));
    const wk3 = (ws) => [0, 2, 4].map((i) => done(at(ws, i)));
    const rest = W.slice(1).flatMap(wk3);
    eq(pick(run({ hist: rot, sessions: wk3(W[0]).concat([done(at(W[0], 5))], rest) })), [12, 12, 0, 0, 0], 'rotation: a fourth workout in a week of three adds nothing');
    const two = [done(at(W[0], 0)), done(at(W[0], 2))];
    eq(pick(run({ hist: rot, sessions: two.concat([done(at(W[0], 1), 10, 10, { tpl: 'pull' })], rest), weeks: { [W[0]]: { adds: { [at(W[0], 1)]: ['pull'] } } } })), [11, 12, 0, 1, 0], 'rotation: a workout added on a day the rotation cannot use covers no miss');
    eq(pick(run({ hist: rot, sessions: two.concat([done(at(W[0], 4), 10, 10, { tpl: 'pull' })], rest), weeks: { [W[0]]: { adds: { [at(W[0], 4)]: ['pull'] } } } })), [12, 12, 0, 0, 0], 'rotation: a workout added on a rotation day takes the place of a rotation workout');
  }
  // stale keys: a day the schedule does not have, an extra, a marker
  const stale = run({ sessions: full(), weeks: { [W[0]]: { moves: { 'push@Tue': 'skip', 'add:pull:2027-01-05': 'skip', 'push@2027-01-04': 'skip' } } } });
  eq([stale.planned, stale.skipped], [12, 0], 'keys that are not planned workouts of that week change nothing');
  // everything skipped on purpose: no 0 of 0
  const moves = { 'push@Mon': 'skip', 'push@Wed': 'skip', 'push@Fri': 'skip' };
  const all = run({ weeks: Object.fromEntries(W.map((w) => [w, { moves }])) });
  eq([all.ok, all.planned, all.skipped], [true, 0, 12], 'a whole period skipped: nothing to count, 12 skipped');
}

// ---- a replacement that was removed or moved on; a rotation workout moved into a rotation week; makeups by training day
{
  const wed = at(W[1], 2);
  const lacking = full().filter((s) => s.date !== wed);
  // Replace Wednesday's Push with Pull, then Remove the Pull: a deliberate removal, a skip and not a miss
  const gone = { [W[1]]: { moves: { 'push@Wed': 'skip', 'repl:push@Wed': wed, ['add:pull:' + wed]: 'skip' }, adds: { [wed]: ['pull'] } } };
  eq(pick(run({ sessions: lacking, weeks: gone })), [11, 11, 0, 0, 1], 'replaced, then the replacement removed: 1 skipped, not 1 missed');
  // the replacement is still there (not removed): the obligation stays on its date
  const kept = { [W[1]]: { moves: { 'push@Wed': 'skip', 'repl:push@Wed': wed }, adds: { [wed]: ['pull'] } } };
  eq(pick(run({ sessions: lacking, weeks: kept })), [11, 12, 0, 1, 0], 'replaced and left in the plan: still asked for, missed when not trained');
  // removed, but another workout is added on the same date and stays: the obligation is not erased on a guess
  const two = { [W[1]]: { moves: { 'push@Wed': 'skip', 'repl:push@Wed': wed, ['add:pull:' + wed]: 'skip' }, adds: { [wed]: ['pull', 'legs'] } } };
  eq(pick(run({ sessions: lacking, weeks: two })), [11, 12, 0, 1, 0], 'one of two added workouts removed, one stays: the obligation stays');
  // the replacement moved to another week: the obligation follows it there, in that week it is asked for and done
  const tue2 = at(W[2], 1);
  const away = { [W[1]]: { moves: { 'push@Wed': 'skip', 'repl:push@Wed': wed, ['add:pull:' + wed]: tue2 }, adds: { [wed]: ['pull'] } } };
  const sAway = lacking.concat([done(tue2, 10, 10, { tpl: 'pull' })]);
  eq(pick(run({ sessions: sAway, weeks: away })), [12, 12, 0, 0, 0], 'the replacement moved to the next week: week 2 has 2, week 3 has 4, the total is whole');
  eq(pick(run({ sessions: lacking, weeks: away })), [11, 12, 0, 1, 0], 'and not trained there: the miss is in the week it moved to');
  eq(SH.weekMoves(SH.weekPlan(hist(), W[1]), away[W[1]], away).out.map((o) => o.to), [tue2], 'weekMoves follows the replacement to its new date when given the weeks');
  eq(SH.weekMoves(SH.weekPlan(hist(), W[1]), away[W[1]]).out.map((o) => o.to), [], 'without the weeks the marker date is taken as it is (in the week)');
}
{
  // Rotation of three on Mon/Wed/Fri: Friday of week 1 moved to Monday of week 2, a day the rotation uses. Train puts the moved day there
  // and does not offer a Move target that would push that day's own workout out (the app refuses it), so a history that holds such a move
  // keeps the obligation: week 1 asks for 2, week 2 for 3 and the moved one, 12 in all, nothing dropped.
  const rot = hist(rotation(['Mon', 'Wed', 'Fri'], 3));
  const moved = { [W[0]]: { moves: { ['push@' + at(W[0], 4)]: at(W[1], 0) } } };
  const wk = (ws, ix) => ix.map((i) => done(at(ws, i)));
  const all4 = wk(W[0], [0, 2]).concat(wk(W[1], [0, 2, 4]), [done(at(W[1], 0), 10, 10, { tpl: 'pull' })], wk(W[2], [0, 2, 4]), wk(W[3], [0, 2, 4]));
  eq(pick(run({ hist: rot, weeks: moved, sessions: all4 })), [12, 12, 0, 0, 0], 'rotation: a workout moved into the next week is asked for there on top of the three');
  const three = wk(W[0], [0, 2]).concat(wk(W[1], [0, 2, 4]), wk(W[2], [0, 2, 4]), wk(W[3], [0, 2, 4]));
  eq(pick(run({ hist: rot, weeks: moved, sessions: three })), [11, 12, 0, 1, 0], 'and the usual three alone do not hide it: one missed');
}
{
  // Fixed weeks that name their training days: a day trained early or late covers only its own template
  const named = hist(Object.assign(fixed(['Mon', 'Wed', 'Fri']), { week: { Mon: 'push', Wed: 'pull', Fri: 'legs' } }));
  const wkOf = (ws) => [done(at(ws, 0)), done(at(ws, 2), 10, 10, { tpl: 'pull' }), done(at(ws, 4), 10, 10, { tpl: 'legs' })];
  const rest = W.slice(2).flatMap(wkOf);
  // Monday's Push missed, Legs trained on the Tuesday, then Wednesday and Friday as planned
  const s = [done(at(W[1], 1), 10, 10, { tpl: 'legs' }), done(at(W[1], 2), 10, 10, { tpl: 'pull' }), done(at(W[1], 4), 10, 10, { tpl: 'legs' })].concat(wkOf(W[0]), rest);
  eq(pick(run({ hist: named, sessions: s })), [11, 12, 0, 1, 0], 'a rest-day Legs does not cover the missed Push: 11 of 12');
  eq(pick(run({ hist: hist(), sessions: s })), [12, 12, 0, 0, 0], 'an entry from before the training days were kept names none: any workout of the week still covers it');
  // the same template trained a day late (no move) still makes its own workout up
  const late = [done(at(W[1], 1)), done(at(W[1], 2), 10, 10, { tpl: 'pull' }), done(at(W[1], 4), 10, 10, { tpl: 'legs' })].concat(wkOf(W[0]), rest);
  eq(pick(run({ hist: named, sessions: late })), [12, 12, 0, 0, 0], 'Push done on Tuesday makes up Monday\'s Push');
  // a moved workout keeps its template: Monday's Push moved to Thursday is still a Push slot
  const mv = { moves: { 'push@Mon': at(W[1], 3) } };
  const pl = SH.weekPlan(named, W[1]);
  eq(SH.weekSlots(pl, SH.weekMoves(pl, mv)).map((x) => [x.date, x.tpl]), [[at(W[1], 3), 'push'], [at(W[1], 2), 'pull'], [at(W[1], 4), 'legs']], 'slots carry their training day, a moved one too');
}
{
  // the entry keeps the training day of each weekday, and only reassigning one makes a new version
  const tplsA = { push: { items: ['bench'] }, pull: { items: ['row'] }, legs: { items: ['squat'] } };
  const fx = { enabled: true, mode: 'fixed', week: { Mon: 'push', Wed: 'pull', Fri: 'legs' } };
  const e = SH.effective(fx, tplsA);
  eq(e.week, { Mon: 'push', Wed: 'pull', Fri: 'legs' }, 'a fixed entry names the training day of each weekday');
  let h = SH.reconcile({}, e, '2027-01-04', 'app', 1);
  eq(SH.reconcile(h, SH.effective(fx, { push: { items: ['bench', 'fly'] }, pull: {}, legs: { items: [] } }), '2027-01-20', 'app', 2), null, 'editing exercises writes no new version');
  eq(SH.reconcile(h, SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'push', Wed: 'legs', Fri: 'legs' } }, tplsA), '2027-01-20', 'app', 3)['2027-01-20'].week.Wed, 'legs', 'giving a weekday another training day does');
  // an entry from before the days were kept names none: it needs no new version for that alone
  eq(SH.reconcile({ '2027-01-04': MWF }, e, '2027-01-20', 'app', 4), null, 'an older entry with the same weekdays stays');
  // the database merges the week map key by key: a weekday that left is written as null and the stored entry still equals the schedule
  const merge = (a, b) => (a && b && typeof a === 'object' && typeof b === 'object' && !Array.isArray(a) && !Array.isArray(b)
    ? Object.keys(Object.assign({}, a, b)).reduce((o, k) => { o[k] = k in b ? (k in a ? merge(a[k], b[k]) : b[k]) : a[k]; return o; }, {}) : b);
  const mon = SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'push', Fri: 'legs' } }, tplsA);
  const p = SH.reconcile(h, mon, '2027-01-04', 'app', 5); // the same day as the initial entry
  eq(p['2027-01-04'].week.Wed, null, 'a weekday that left the week is written as null');
  const d = merge(h, p);
  eq(SH.same(d['2027-01-04'], mon), true, 'merged, the entry equals the schedule');
  eq(SH.reconcile(d, mon, '2027-01-04', 'app', 6), null, 'and a second write finds nothing to do');
  eq(SH.weekPlan(d, '2027-01-04').tpls, { 0: 'push', 4: 'legs' }, 'null days are no days');
}

// ---- when there is no figure
{
  const initial = run({ hist: { '2027-01-06': Object.assign({ src: 'initial' }, MWF) } }); // first use on a Wednesday: coverage from the next Monday
  eq([initial.ok, initial.covered], [false, 3], 'the first week is not whole: three covered weeks, no four-week figure');
  eq(SH.coverageStart({ '2027-01-06': MWF }), '2027-01-11', 'coverage starts on the Monday after the first entry');
  eq(SH.coverageStart({ '2027-01-04': MWF }), '2027-01-04', 'an entry on a Monday covers that week');
  eq(SH.weekPlan({ '2027-01-06': MWF }, '2027-01-04'), null, 'nothing is invented for the week before the first entry');
  eq(run({ hist: {} }).ok, false, 'no history: no figure');
  eq(run({ hist: { [W[0]]: MWF, [W[2]]: { v: 1, mode: 'none', days: [] } } }).ok, false, 'a stretch with no valid schedule is not counted');
  eq(run({ today: '2027-01-27' }).ok, false, 'a window that reaches back before the first entry has no figure');
  eq(run({ today: '2027-02-08' }).ok, true, 'the week after, the four weeks of 01-11 to 02-01 are known');
}

// ---- schedule changes in the middle of a week
{
  const h = { [W[0]]: MWF, [at(W[1], 2)]: fixed(['Mon', 'Tue', 'Wed', 'Fri']) };
  eq(SH.weekPlan(h, W[1]).planned, 3, 'a fixed change on Wednesday: Tuesday before it was no obligation');
  eq(SH.weekPlan(h, W[2]).planned, 4, 'and the new week applies from the next one');
  const r = { [W[0]]: rotation(['Mon', 'Wed', 'Fri', 'Sat'], 3), [at(W[1], 2)]: rotation(['Mon', 'Wed', 'Fri', 'Sat'], 4) };
  eq([SH.weekPlan(r, W[1]).planned, SH.weekPlan(r, W[2]).planned], [3, 4], 'rotation: the week keeps its target, the next one takes the new number');
  // a switch between the modes midweek: the week keeps what its Monday established, the new mode starts on the next Monday
  const sw = { [W[0]]: MWF, [at(W[1], 2)]: rotation(['Mon', 'Wed', 'Fri'], 2) };
  eq(SH.weekPlan(sw, W[1]).planned, 3, 'fixed to rotation midweek: the week keeps its three fixed days (Monday, Wednesday, Friday)');
  eq(SH.weekPlan(sw, W[2]).planned, 2, 'and the rotation number applies from the next Monday');
  const rs = { [W[0]]: rotation(['Mon', 'Wed', 'Fri', 'Sat'], 3), [at(W[1], 2)]: fixed(['Mon', 'Tue', 'Wed', 'Thu', 'Fri']) };
  eq(SH.weekPlan(rs, W[1]).planned, 3, 'rotation to fixed midweek: the week keeps its rotation number, not the five new days');
  eq(SH.weekPlan(rs, W[2]).planned, 5, 'and the fixed days apply from the next Monday');
  // fixed to fixed stays prospective: the days before the change keep the old schedule, the days from it on the new one
  const ff = { [W[0]]: MWF, [at(W[1], 4)]: fixed(['Mon', 'Tue', 'Sat']) };
  eq(SH.weekPlan(ff, W[1]).planned, 3, 'fixed to fixed on Friday: Monday and Wednesday as established, Friday is no longer asked for, Saturday is');
  eq(SH.weekPlan(ff, W[1]).slots, [0, 2, 5], 'the slots of that week: Mon, Wed and the new Saturday');
  // the skips follow the same days as the count
  const skipsOf = (h, key, ws = W[1]) => SH.weekMoves(SH.weekPlan(h, ws), { moves: { [key]: 'skip' } }).skipped;
  eq(skipsOf(sw, 'push@Wed'), 1, 'fixed to rotation: a fixed skip on Wednesday counts, Wednesday is one of the three days');
  eq(skipsOf(sw, 'push@' + at(W[1], 2)), 1, 'a rotation skip dated Wednesday counts too');
  eq(skipsOf(sw, 'push@' + at(W[1], 1)), 0, 'a rotation skip dated Tuesday does not: Tuesday was no obligation of that week');
  eq(skipsOf(sw, 'push@Tue'), 0, 'nor does a fixed skip on Tuesday');
  eq(skipsOf(rs, 'push@Tue'), 0, 'rotation to fixed: a fixed skip on Tuesday is ignored, the week is a rotation week');
  eq(skipsOf(rs, 'push@Wed'), 0, 'also on Wednesday, where the fixed entry starts');
  eq(skipsOf(rs, 'push@' + at(W[1], 1)), 1, 'a rotation skip counts in a rotation week');
  eq(skipsOf(ff, 'push@Fri'), 0, 'fixed to fixed: a skip on the Friday that the new schedule dropped is stale');
  eq(skipsOf(ff, 'push@Sat'), 1, 'and one on the new Saturday counts');
  // the full figure: Mon/Wed/Fri, then a rotation of two from Wednesday of the second week; one fixed Wednesday skipped
  const swr = run({ hist: sw, weeks: { [W[1]]: { moves: { 'push@Wed': 'skip' } } } });
  eq([swr.planned, swr.skipped, swr.missed], [9, 1, 9], 'three, three, two and two planned (10), the skipped Wednesday out once');
}

// ---- writing the history
{
  const tpls = { a: {}, b: {} };
  const fx = { enabled: true, mode: 'fixed', week: { Mon: 'a', Wed: 'b' } };
  const e = SH.effective(fx, tpls);
  eq([e.mode, e.days], ['fixed', ['Mon', 'Wed']], 'a fixed week reads as its weekdays');
  const p1 = SH.reconcile({}, e, '2027-01-04', 'app', 1);
  eq(Object.keys(p1), ['2027-01-04'], 'no history: the first entry is today');
  eq(p1['2027-01-04'].src, 'initial', 'and it says it is the initial one');
  let h = Object.assign({}, p1);
  eq(SH.reconcile(h, e, '2027-01-04', 'reconcile'), null, 'opened again: nothing written');
  eq(SH.reconcile(h, e, '2027-01-20', 'reconcile'), null, 'weeks later with the same schedule: nothing written');
  eq(SH.reconcile({}, SH.effective(null, {}), '2027-01-04', 'app'), null, 'no schedule and no days: no entry to start with');
  const e2 = SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'a', Wed: 'b', Fri: 'a' } }, tpls);
  const p2 = SH.reconcile(h, e2, '2027-01-20', 'app', 2);
  eq(Object.keys(p2), ['2027-01-20'], 'a change is written on the day it was made, never before');
  h = Object.assign({}, h, p2);
  eq(SH.entryAt(h, '2027-01-19').days, ['Mon', 'Wed'], 'the earlier version is kept for the days before the change');
  eq(SH.entryAt(h, '2027-01-20').days, ['Mon', 'Wed', 'Fri'], 'and the new one applies from the day');
  eq(SH.entryAt(h, '2027-01-03'), null, 'nothing before the first entry');
  // changed and changed back on the same day: today's entry goes
  eq(SH.reconcile(h, e, '2027-01-20', 'app'), { '2027-01-20': null }, 'undone the same day: the entry is removed');
  // changed twice on the same day: the last one stands
  const e3 = SH.effective({ enabled: true, mode: 'fixed', week: { Tue: 'a' } }, tpls);
  eq(SH.reconcile(h, e3, '2027-01-20', 'app', 3)['2027-01-20'].days, ['Tue'], 'two changes on one day: one entry, the last');
  // The database merges maps key by key (jsonb_deep_merge): a key the patch leaves out stays. Same-day rotation to fixed, written twice.
  {
    const merge = (a, b) => (a && b && typeof a === 'object' && typeof b === 'object' && !Array.isArray(a) && !Array.isArray(b)
      ? Object.keys(Object.assign({}, a, b)).reduce((o, k) => { o[k] = k in b ? (k in a ? merge(a[k], b[k]) : b[k]) : a[k]; return o; }, {}) : b);
    const rot = SH.effective({ enabled: true, mode: 'rotation', rotation: ['a', 'b'], days: ['Mon', 'Wed', 'Fri'], per_week: 3 }, tpls);
    let d = { '2027-02-01': MWF };
    d = merge(d, SH.reconcile(d, rot, '2027-02-10', 'app', 5));
    eq(d['2027-02-10'].per, 3, 'a rotation entry carries its number');
    const fixed = SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'a', Thu: 'b' } }, tpls);
    const pf = SH.reconcile(d, fixed, '2027-02-10', 'app', 6);
    eq(pf['2027-02-10'].per, null, 'rotation to fixed on the same day: the old number is written as null');
    d = merge(d, pf);
    eq(SH.same(d['2027-02-10'], fixed), true, 'the stored entry is the fixed schedule, whatever per is left on it');
    eq(SH.reconcile(d, fixed, '2027-02-10', 'app', 7), null, 'the same schedule again: nothing written, the entry is not restamped');
    eq(SH.same({ mode: 'fixed', days: ['Mon'], per: 3 }, { mode: 'fixed', days: ['Mon'] }), true, 'a stale per does not make a fixed entry differ');
    eq(SH.same({ mode: 'rotation', days: ['Mon'], per: 3 }, { mode: 'rotation', days: ['Mon'], per: 2 }), false, 'a rotation with another number is a change');
    eq(SH.same({ mode: 'rotation', days: ['Mon'], per: 3 }, { mode: 'rotation', days: ['Mon'] }), false, 'a rotation with no number differs from one with a number');
    eq(SH.reconcile({ '2027-02-01': MWF }, fixed, '2027-02-10', 'app', 8)['2027-02-10'].per, undefined, 'an entry that never had a number needs no null');
  }
  // a training day deleted changes the obligations without a schedule write
  eq(SH.effective(fx, { a: {} }).days, ['Mon'], 'a deleted training day leaves the week');
  eq(SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'gone' } }, tpls).mode, 'none', 'a week of deleted days is no schedule');
  // no schedule: the days own weekdays are the obligations
  eq(SH.effective(null, { a: { weekday: 'Monday' }, c: { weekday: 'Tue', adhoc: true } }).days, ['Mon'], 'without a schedule: a day on its own weekday, a custom one never');
  // stale keys left by the merge in a fixed week do not matter
  eq(SH.same(SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'a' }, days: ['Tue'], per_week: 5 }, tpls), SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'a' } }, tpls)), true, 'old rotation fields on a fixed week are ignored');
  // an entry from a clock ahead is left alone
  eq(SH.reconcile({ '2027-03-01': MWF }, e2, '2027-01-20', 'app'), null, 'history dated ahead of this clock is not touched');
  // an entry stored as null is not an entry
  eq(SH.dates({ '2027-01-04': null, '2027-01-05': MWF }), ['2027-01-05'], 'null is no entry');
}

// ---- backup and restore
{
  const have = { '2027-02-01': fixed(['Mon']) };
  const bk = { '2027-01-04': MWF, '2027-01-18': MWF, '2027-02-01': MWF, '2027-02-10': MWF };
  eq(Object.keys(SH.restoreEntries(have, bk, '2027-02-20', '2027-03-01')), ['2027-01-04', '2027-01-18'], 'a backup adds only dates before the first entry here');
  eq(SH.restoreEntries(have, { '2027-02-01': MWF }, '2027-02-20', '2027-03-01'), null, 'it never replaces an entry');
  eq(Object.keys(SH.restoreEntries({}, bk, '2027-03-01', '2027-03-01')).length, 4, 'into an account with no history, everything made by the day of the backup comes back');
  eq(SH.restoreEntries(have, null, '2027-02-20', '2027-03-01'), null, 'a backup from before the history adds nothing');

  // A backup made in January, restored in June into an account whose own history starts in June: the backup's last entry knows nothing
  // about February to May. That stretch is unknown, not "Mon/Wed/Fri with nothing logged" (which read as 0 of 12).
  const june = { '2027-06-01': Object.assign({ src: 'initial' }, MWF) };
  const out = SH.restoreEntries(june, { '2027-01-04': MWF }, '2027-01-20', '2027-06-01', 7);
  eq(Object.keys(out).sort(), ['2027-01-04', '2027-01-21'], 'the backup entry comes back, and the day after the backup starts an unknown stretch');
  eq([out['2027-01-21'].mode, out['2027-01-21'].src], ['none', 'restore'], 'marked as no known schedule');
  const merged = Object.assign({}, june, out);
  eq(SH.weekPlan(merged, '2027-01-04').planned, 3, 'the whole week of the backup stays known');
  eq(SH.weekPlan(merged, '2027-01-18'), null, 'the week the backup was made in is only known to its Wednesday: not a whole week');
  eq(SH.weekPlan(merged, '2027-03-01'), null, 'February to May are unknown');
  eq(SH.entryAt(merged, '2027-05-31').mode, 'none', 'the entry in force there is "none", not the backup\'s schedule');
  eq(SH.weekPlan(merged, '2027-06-07').planned, 3, 'from the account\'s own first entry on, its own history counts');
  const lost = SH.consistency({ hist: merged, weeks: {}, sessions: [], today: '2027-06-30', n: 4 });
  eq([lost.ok, lost.covered], [false, 3], 'no four-week figure across the unknown stretch');
  // the same restore without the account having any history: the gap runs until the account writes its own first entry
  const fresh = SH.restoreEntries({}, { '2027-01-04': MWF }, '2027-01-20', '2027-06-01', 7);
  eq(Object.keys(fresh).sort(), ['2027-01-04', '2027-01-21'], 'an account with no history gets the same two entries');
  eq(SH.reconcile(fresh, SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'a' } }, { a: {} }), '2027-06-01', 'app', 8)['2027-06-01'].days, ['Mon'], 'and its own first entry can still be written');
  // nothing dated after today comes back (an entry from a clock ahead would stop every new entry), nor after the day of the backup
  const ahead = SH.restoreEntries({}, { '2027-01-04': MWF, '2027-09-01': MWF }, '2027-12-01', '2027-02-03');
  eq(Object.keys(ahead), ['2027-01-04'], 'no entry after today, and no unknown stretch beyond today');
  eq(SH.reconcile(ahead, SH.effective({ enabled: true, mode: 'fixed', week: { Mon: 'a' } }, { a: {} }), '2027-02-03', 'app', 1) !== null, true, 'so a change made today is still recorded');
  eq(Object.keys(SH.restoreEntries({}, { '2027-01-04': MWF, '2027-02-10': MWF }, '2027-02-01', '2027-06-01')).sort(), ['2027-01-04', '2027-02-02'], 'an entry dated after the day of the backup is not trusted');
  // no date of the backup: its latest entry date stands in for it
  eq(Object.keys(SH.restoreEntries({}, { '2027-01-04': MWF }, null, '2027-06-01')).sort(), ['2027-01-04', '2027-01-05'], 'without the backup date the unknown stretch starts after its last entry');
  // the unknown stretch is not added next to the account's own history when that already started
  eq(Object.keys(SH.restoreEntries({ '2027-01-10': MWF }, { '2027-01-04': MWF }, '2027-01-20', '2027-06-01')), ['2027-01-04'], 'an account whose history started before the backup was made gets no unknown stretch');
  eq(Object.keys(SH.restoreEntries({ '2027-01-21': MWF }, { '2027-01-04': MWF }, '2027-01-20', '2027-06-01')), ['2027-01-04'], 'and none where its own history starts the day after the backup');
}

// ---- the line of a rolling order: what comes next, and after a day was given another workout
{
  const rot = ['ub', 'lb', 'ua', 'la'];
  const run = (L, k) => Array.from({ length: k }, () => { const t = L.next(); L.take(t); return t; }).join(' ');
  eq(run(SH.rolling(rot), 5), 'ub lb ua la ub', 'rolling: in order, round and round');
  let L = SH.rolling(rot, 'on'); L.replace('ub', 'ua');
  eq(run(L, 7), 'la ub lb ua la ub lb', 'on: the order goes on from the chosen workout');
  L = SH.rolling(rot, 'swap'); L.replace('ub', 'ua');
  eq(run(L, 7), 'lb ub la ub lb ua la', 'swap: the two trade places once, the round after it is the plan again');
  L = SH.rolling(rot, 'swap'); L.replace('ub', 'ua'); L.replace('lb', 'la');
  eq(run(L, 6), 'ub lb ub lb ua la', 'swap: two trades in one round');
  for (const how of ['on', 'swap']) {
    L = SH.rolling(rot, how); L.replace('ub', 'arms');
    eq(run(L, 4), 'lb ua la ub', how + ': a workout from outside the order takes the place, nothing is pushed back');
    L = SH.rolling(rot, how); L.replace('ub', 'ub');
    eq(run(L, 3), 'lb ua la', how + ': the same workout is no change');
  }
  L = SH.rolling(['u', 'l', 'u', 'l2'], 'on'); L.replace('u', 'l');
  eq(run(L, 4), 'u l2 u l', 'on: a workout that is in the order twice');
  L = SH.rolling(rot, 'swap');
  eq([L.replace('ub', 'ua'), L.take('lb'), L.take('ub'), L.take('la'), L.take('ub')], [2, 1, 0, 3, 0], 'swap: each workout keeps its own place in the order, so Plan finds its next date');
  eq(SH.rolling(rot).next({ ub: true }), 'lb', 'next: passes over what is kept off this day');
  eq(SH.rolling(['a']).next({ a: true }), 'a', 'next: with one workout there is nothing else');
  // from the log: a replaced day keeps the order the week showed, also once it was trained
  const wk = (moves, adds) => ({ '2027-01-04': { moves, adds } });
  const marked = wk({ 'repl:ub@2027-01-05': '2027-01-05' }, { '2027-01-05': ['ua'] });
  eq(SH.replacedOn(marked, '2027-01-05', 'ua'), 'ub', 'replacedOn: the workout that stood there');
  eq(SH.replacedOn(marked, '2027-01-05', 'la'), null, 'replacedOn: another workout that day replaced nothing');
  const twoThatDay = wk({ 'repl:ub@2027-01-05': '2027-01-05' }, { '2027-01-05': ['ua', 'lb'] });
  eq([SH.replacedOn(twoThatDay, '2027-01-05', 'ua'), SH.replacedOn(twoThatDay, '2027-01-05', 'lb')], ['ub', null], 'replacedOn: a workout trained on top of it replaced nothing');
  eq(run(SH.rollingAfter(rot, [{ date: '2027-01-05', tpl: 'ua' }, { date: '2027-01-05', tpl: 'lb' }], twoThatDay, 'on'), 2), 'la ub', 'log, on: an extra workout on a replaced day does not start the order over');
  eq(SH.replacedOn(marked, '2027-01-06', 'ua'), null, 'replacedOn: another day');
  eq(SH.replacedOn(wk({ 'repl:ub@2027-01-05': '2027-01-05', 'add:ua:2027-01-05': '2027-01-07' }, { '2027-01-05': ['ua'] }), '2027-01-05', 'ua'), null, 'replacedOn: moved on, so it replaces nothing');
  eq(SH.replacedOn(wk({ 'repl:ub@Tue': '2027-01-05' }, { '2027-01-05': ['ua'] }), '2027-01-05', 'ua'), null, 'replacedOn: a fixed week has no order');
  const log = [{ date: '2027-01-05', tpl: 'ua' }];
  eq(run(SH.rollingAfter(rot, log, marked, 'on'), 4), 'la ub lb ua', 'log, on: trained in its place, the order goes on from it');
  eq(run(SH.rollingAfter(rot, log, marked, 'swap'), 4), 'lb ub la ub', 'log, swap: the other half of the trade still comes');
  eq(run(SH.rollingAfter(rot, log, {}, 'on'), 4), 'ub lb la ua', 'log: trained without replacing a day, what waited longest is next');
  eq(run(SH.rollingAfter(rot, log.concat({ date: '2027-01-06', tpl: 'la' }, { date: '2027-01-07', tpl: 'ub' }), marked, 'on'), 4), 'lb ua la ub', 'log, on: and it holds in the days after');
  // the same muscles are kept off two days in a row, unless the order itself has them so
  const five = ['ua', 'la', 'ub', 'lb', 'bb'], G = { ua: ['other', 'Upper A'], ub: ['other', 'Upper B'], la: ['legs', 'Legs A'], lb: ['legs', 'Legs B'], bb: ['pull', 'Back B and arms'], pull: ['pull', 'Pull'], fa: ['other', 'Full body A'], fb: ['other', 'Full body B'], fc: ['other', 'Full body C'] }, g = (id) => SH.groupOf(...G[id]);
  eq(SH.notAfter(five, g, 'lb'), { la: true, lb: true }, 'notAfter: no Legs A the day after Legs B');
  eq(SH.notAfter(five, g, 'ua'), { ua: true, ub: true }, 'notAfter: no Upper B the day after Upper A');
  eq(SH.notAfter(five, g, 'pull'), { bb: true }, 'notAfter: also after a workout that is not in the order');
  eq(SH.notAfter(['la', 'lb', 'ua'], g, 'la'), { la: true }, 'notAfter: the order has Legs B right after Legs A, so it may');
  eq(SH.notAfter(['fa', 'fb', 'fc'], g, 'fa'), {}, 'notAfter: an order of only Full body goes on as it is');
  eq(['Upper A', 'upper b', 'Upper 2', 'Upper-A', 'Upper II', 'Upper B (light)', 'Upper'].map((n) => SH.groupOf('other', n)), Array(7).fill('name:upper'), 'groupOf: the letter or number does not count');
  eq(['Conditioning', 'Arms and abs', 'A', '5'].map((n) => SH.groupOf('other', n)), ['name:conditioning', 'name:arms and abs', 'name:a', 'name:5'], 'groupOf: other names stay whole');
  // moved to a later date: its turn is used on the day it left
  const mv = { '2027-01-04': { moves: { 'la@2027-01-05': '2027-01-12', 'ua@2027-01-08': '2027-01-06', 'ub@2027-01-06': 'skip', 'x@2027-01-06': '2027-01-09' } } };
  eq(SH.movedOn(five, mv, '2027-01-05'), [{ tpl: 'la', was: '2027-01-05', date: '2027-01-12' }], 'movedOn: only what went to a later date');
  eq(SH.movedOn(five, mv, '2027-01-13'), [], 'movedOn: not once that date is over');
}

// ---- the week that is planned: the same code for Train, the week, the calendar and the connector
{
  const WK = SH.WD, [MON, TUE, WED, THU, FRI, SAT] = [0, 1, 2, 3, 4, 5].map((i) => at('2027-01-04', i));
  const T = Object.fromEntries([['push', 'Push'], ['pull', 'Pull'], ['legs', 'Legs'], ['arms', 'Arms']].map(([id, name], i) => [id, { name, kind: name, order: i }]));
  const order = (days = ['Mon', 'Wed', 'Fri'], per, rot = ['push', 'pull', 'legs']) => Object.assign({ enabled: true, mode: 'rotation', days, rotation: rot }, per ? { per_week: per } : {});
  const ctx = (sc, today, done = [], weeks = {}, tpls = T, how = 'on') => ({ sc: SH.active(sc, tpls), tpls, done: done.map(([date, tpl]) => ({ date, tpl })), weeks, today, how });
  // what is still planned in the week of a date: 'Mon push, Wed pull'
  const week = (c, ws = MON) => { const w = SH.weekPlanned(c, SH.mondayOf(ws)); return Object.keys(w).sort().flatMap((d) => w[d].map((p) => WK[(new Date(d + 'T00:00:00Z').getUTCDay() + 6) % 7] + ' ' + p.tpl)).join(', '); };

  // fewer workouts than days: as far apart as they can be
  const spread = (days, n) => SH.spread(days.map((w) => WK.indexOf(w)), n, [], [], null).map((i) => WK[i]).join('/');
  const five = WK.slice(0, 5);
  eq([1, 2, 3, 4, 5].map((k) => spread(five, k)), ['Mon', 'Mon/Thu', 'Mon/Wed/Fri', 'Mon/Tue/Thu/Fri', 'Mon/Tue/Wed/Thu/Fri'], 'spread: Monday to Friday');
  eq(spread(['Mon', 'Wed', 'Fri', 'Sat'], 3), 'Mon/Wed/Fri', 'spread: a Saturday more does not take the Monday away');
  let best = true, steady = true, going = true;
  for (let m = 1; m < 128; m += 1) for (let k = 1; k <= 7; k += 1) {
    const idx = [0, 1, 2, 3, 4, 5, 6].filter((i) => m & (1 << i));
    if (k >= idx.length) continue;
    const gap = (l) => Math.min(...l.map((x, i) => (i + 1 < l.length ? l[i + 1] : l[0] + 7) - x));
    let most = 0;
    for (let q = 1; q < 128; q += 1) { const l = idx.filter((i) => q & (1 << i)); if ((q & m) === q && l.length === k) most = Math.max(most, gap(l)); }
    const sc = order(idx.map((i) => WK[i]), k), plan = (ws, c) => Object.entries(SH.weekPlanned(c, ws)).filter(([, l]) => l.length).map(([d]) => (Date.parse(d) - Date.parse(ws)) / 864e5).sort();
    const one = plan(W[0], ctx(sc, W[0])), two = plan(W[1], ctx(sc, W[0]));
    if (gap(one) !== most || one.length !== k) best = false;
    if (two.join() !== one.join()) steady = false;
    // while the week goes on and what is planned gets done, the days that are left stay as they were
    const log = one.map((i, j) => [at(W[0], i), ['push', 'pull', 'legs'][j % 3]]);
    for (let i = 0; i < 7; i += 1) if (plan(W[0], ctx(sc, at(W[0], i), log.filter(([d]) => d < at(W[0], i)))).join() !== one.filter((x) => x >= i).join()) going = false;
  }
  eq(best, true, 'spread: for every choice of days the smallest gap is as large as it can be');
  eq(steady, true, 'spread: every week the same days');
  eq(going, true, 'spread: and they do not shift in a week that is going');
  const three = order(five, 3);
  eq(week(ctx(three, MON)), 'Mon push, Wed pull, Fri legs', '3 of Monday to Friday');
  eq(week(ctx(three, WED)), 'Wed push, Thu pull, Fri legs', 'Monday and Tuesday missed: three days are left for the three workouts');
  eq(week(ctx(three, WED, [[TUE, 'push']])), 'Wed pull, Fri legs', 'trained on Tuesday instead: two more (Thursday and Friday are no further apart)');
  eq(week(ctx(order(five, 2), WED, [[TUE, 'push']])), 'Fri pull', '2 a week, trained on Tuesday instead of Monday: the other one as far from it as it can be');
  eq(week(ctx(order(five, 2), WED, [[MON, 'push'], [TUE, 'pull']])), '', 'both done: the rest of the week is free');
  eq(week(ctx(three, MON, [], { [MON]: { moves: { ['pull@' + WED]: SAT } } })), 'Mon push, Fri legs, Sat pull', 'one moved: the others stay on their days');

  // a workout moved to another week, or to today
  eq(week(ctx(order(), THU, [[MON, 'push'], [WED, 'pull']], { [W[1]]: { moves: { ['push@' + W[1]]: SAT } } })), 'Fri legs, Sat push', 'moved to an earlier week: it is there');
  const early = ctx(order(), SAT, [[MON, 'push'], [WED, 'pull'], [FRI, 'legs']], { [W[1]]: { moves: { ['push@' + W[1]]: SAT } } });
  eq([SH.nextPlanned(early, SAT).tpl, week(early, W[1])], ['push', 'Wed pull, Fri legs'], 'and on that day it is the workout of the day, once');
  const now = ctx(order(['Mon', 'Tue', 'Wed', 'Thu', 'Fri']), WED, [[WED, 'push']], { [MON]: { moves: { ['pull@' + THU]: WED } } });
  eq(week(now), 'Wed pull, Fri legs', 'moved to today after another workout was done: it is there');
  eq(week(ctx(order(), WED, [[MON, 'push'], [WED, 'legs']], { [MON]: { moves: { ['repl:pull@' + WED]: WED }, adds: { [WED]: ['push'] } } })), 'Fri pull', 'what replaced today gives way once something else was trained');

  // a finished workout covers the planned one on its own date first
  const fixedWeek = (week) => ({ enabled: true, mode: 'fixed', week });
  const same = fixedWeek({ Mon: 'push', Wed: 'push', Fri: 'push' });
  eq(week(ctx(same, WED, [[WED, 'push']])), 'Mon push, Fri push', 'the same workout on three days, Monday missed: today is done');
  eq(week(ctx(same, TUE, [[TUE, 'push']])), 'Wed push, Fri push', 'trained on a day of its own: it covers the first one that is open');
  const twice = ctx(fixedWeek({ Mon: 'push', Wed: 'pull', Fri: 'legs' }), WED, [[MON, 'push'], [WED, 'legs']], { [MON]: { moves: { 'pull@Wed': 'skip', 'repl:pull@Wed': WED }, adds: { [WED]: ['legs'] } } });
  eq(week(twice), 'Fri legs', 'Legs put on Wednesday by hand and done: that one is done, Friday stays');
  const late = ctx(fixedWeek({ Mon: 'push', Wed: 'pull', Fri: 'legs' }), W[1], [[W[1], 'legs']], { [MON]: { moves: { 'legs@Fri': W[1] } } });
  eq(week(late, W[1]), 'Mon push, Wed pull, Fri legs', "last week's Legs moved to Monday and done: this Friday's stays");
  eq(week(ctx(null, WED, [[MON, 'push']], {}, { push: { name: 'Push', order: 1, weekday: 'Mon' }, legs: { name: 'Legs', order: 2, weekday: 'Fri' } })), 'Fri legs', 'no schedule: each on its weekday');
  eq([SH.nextInList(ctx(null, WED)).tpl, SH.nextInList(ctx(null, WED, [[MON, 'arms']])).tpl, SH.nextInList(ctx(null, WED, [], {}, {}))], ['push', 'push', null], 'nothing planned: the next in the list, the first after the last');
}

console.log('schedhist: ' + n + ' checks passed');
