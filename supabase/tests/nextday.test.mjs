// The day a connected AI is told comes next (nextDay in supabase/functions/mcp/index.ts): the same one the app shows on Train. Run: node supabase/tests/nextday.test.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire, stripTypeScriptTypes } from 'node:module';
const SH = createRequire(import.meta.url)('../../schedhist.js');
const src = fs.readFileSync(new URL('../functions/mcp/index.ts', import.meta.url), 'utf8');
const from = (head) => { const i = src.indexOf(head); assert.ok(i >= 0, head); return src.slice(i, src.indexOf('\n};\n', i) + 4); };
const one = (head) => { const i = src.indexOf(head); assert.ok(i >= 0, head); return src.slice(i, src.indexOf('\n', i) + 1); };
const code = 'type Json = any;\n' + one('const byOrder = ') + from('const nextDay = ');
const nextDay = new Function('SCHEDHIST', 'WEEKDAYS', stripTypeScriptTypes(code) + '\nreturn nextDay;')(SH, ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']);
let n = 0;
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); n += 1; };

const MON = '2027-01-04', TUE = '2027-01-05', WED = '2027-01-06', THU = '2027-01-07', FRI = '2027-01-08';
const days = Object.fromEntries([['push', 'Push'], ['pull', 'Pull'], ['legs', 'Legs'], ['arms', 'Arms']].map(([id, name], i) => [id, { name, order: i }]));
const roll = { schedule: { enabled: true, mode: 'rotation', days: ['Mon', 'Wed', 'Fri'], rotation: ['push', 'pull', 'legs'] } };
const week = { schedule: { enabled: true, mode: 'fixed', week: { Mon: 'push', Wed: 'pull', Fri: 'legs' } } };
const did = (...l) => l.map(([date, template]) => ({ date, template, done: true }));
const id = (...a) => (nextDay(...a) || {}).id;
const wk = (moves, adds = {}) => ({ [MON]: { moves, adds } });

eq(id(roll, days, [], MON), 'push', 'rolling: the first in the order');
eq(id(roll, days, did([MON, 'push']), WED), 'pull', 'rolling: the one after it');
eq(id(roll, days, did([MON, 'push']), WED, wk({ ['repl:pull@' + WED]: WED }, { [WED]: ['arms'] })), 'arms', 'put on today by hand, in the place of what was there');
eq(id(roll, days, did([MON, 'push']), WED, wk({}, { [WED]: ['arms'] })), 'pull', 'put on today beside what is there: the app shows that one first');
eq(id(roll, days, did([MON, 'push']), TUE, wk({}, { [TUE]: ['arms'] })), 'arms', 'put on a rest day');
eq(id(roll, days, did([MON, 'push']), WED, wk({ ['legs@' + FRI]: WED })), 'legs', 'moved to today');
eq(id(roll, days, did([MON, 'push']), TUE, wk({ ['add:arms:' + THU]: TUE }, { [THU]: ['arms'] })), 'arms', 'put on another day and then moved to today');
eq(id(roll, days, did([MON, 'push']), WED, wk({ ['add:arms:' + WED]: 'skip' }, { [WED]: ['arms'] })), 'pull', 'put on today and skipped: the order');
eq(id(roll, days, did([MON, 'push'], [WED, 'arms']), WED, wk({}, { [WED]: ['arms', 'legs'] })), 'pull', 'trained today: what comes after today');
const marked = wk({ ['repl:pull@' + WED]: WED }, { [WED]: ['legs'] });
eq(id(roll, days, did([MON, 'push'], [WED, 'legs']), THU, marked), 'push', 'after a replaced day the order goes on from the new workout');
eq(/after Legs/.test(nextDay(roll, days, did([MON, 'push'], [WED, 'legs']), THU, marked).why), true, 'and says so');
const less = { push: days.push, pull: days.pull, arms: days.arms };
eq(id(roll, less, did([MON, 'push'], [WED, 'legs']), THU, marked), 'push', 'that workout was deleted since: still an answer');
// fixed weekdays
eq(id(week, days, [], TUE), 'pull', 'weekdays: the next one that has a workout');
eq(id(week, days, [], WED, wk({ 'pull@Wed': 'skip' })), 'legs', 'weekdays: today was skipped');
eq(id(week, days, [], WED, wk({ 'pull@Wed': 'skip', 'repl:pull@Wed': WED }, { [WED]: ['arms'] })), 'arms', 'weekdays: today was replaced');
eq(id(week, days, [], TUE, wk({ 'pull@Wed': THU })), 'pull', 'weekdays: moved to Thursday, still next');
eq(nextDay(week, days, [], TUE, wk({ 'pull@Wed': THU })).why, 'Put on Thu by the person.', 'and on that day');
eq(id({}, days, did([MON, 'push']), WED), 'pull', 'no schedule: the next in the list');
// what the app shows, in weeks where the connector used to say something else
eq(id(roll, days, did([MON, 'push'], [WED, 'pull']), THU, wk({ ['repl:legs@' + FRI]: FRI }, { [FRI]: ['push'] })), 'push', 'Friday was replaced: on Thursday that is next');
eq(nextDay(roll, days, did([MON, 'push'], [WED, 'pull']), THU, wk({ ['repl:legs@' + FRI]: FRI }, { [FRI]: ['push'] })).why, 'Put on Fri by the person.', 'and who put it there');
eq(id(roll, days, did([MON, 'push'], [WED, 'pull']), THU, wk({ ['legs@' + FRI]: 'skip' })), 'legs', 'Friday was skipped: it comes up again on Monday');
eq(id(roll, days, did([MON, 'push'], [WED, 'pull']), THU, { '2027-01-11': { moves: { ['push@2027-01-11']: THU }, adds: {} } }), 'push', "next week's Push moved to today");
eq(id(roll, days, [], TUE, wk({ ['push@' + WED]: FRI })), 'push', 'moved to Friday, and nothing is planned before it');
const twoTimes = { schedule: { enabled: true, mode: 'fixed', week: { Tue: 'push', Thu: 'pull', Sat: 'push' } } };
eq(id(twoTimes, days, did([MON, 'push']), TUE), 'pull', 'weekdays: Tuesday was trained a day early, so Thursday is next');
eq(id(week, days, did([MON, 'push'], [WED, 'legs']), THU, wk({ 'pull@Wed': 'skip', 'repl:pull@Wed': WED }, { [WED]: ['legs'] })), 'legs', "weekdays: Legs put on Wednesday and done, Friday's is still to do");
const own = { push: { name: 'Push', order: 1, weekday: 'Mon' }, legs: { name: 'Legs', order: 2, weekday: 'Fri' } };
eq(nextDay({}, own, did(['2026-12-28', 'push']), MON), { id: 'push', name: 'Push', why: 'Set for Mon.' }, "no schedule, last Friday's was missed: today is still today's");
console.log('nextday: ' + n + ' checks passed');
