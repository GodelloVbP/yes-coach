// The food search itself is one file (foodsearch.js, copied into the connector and checked in plancheck.test.mjs). The app holds
// nothing of it a second time. The connector's own lists of exercises follow the app's library.
import fs from 'node:fs';
import { createRequire } from 'node:module';
const app = fs.readFileSync(new URL('../src/yes-coach.html', import.meta.url), 'utf8');
const fn0 = fs.readFileSync(new URL('../supabase/functions/mcp/index.ts', import.meta.url), 'utf8');
const fn = fs.readFileSync(new URL('../foodsearch.js', import.meta.url), 'utf8');
let n = 0;
const same = (what, a, b) => { n++; if (a == null || b == null || a.length === 0 || JSON.stringify(a) !== JSON.stringify(b)) { console.error('FAIL', what, '\n app:', JSON.stringify(a), '\n fn: ', JSON.stringify(b)); process.exit(1); } };
// the food search holds these once, and the app asks it for them: a copy in the app would drift away from it
{
  const FS = createRequire(import.meta.url)('../foodsearch.js');
  for (const [what, name, copy] of [['rough sizes by kind of food', 'sizes', 'Potatoes: ['], ['portion ranking', 'measureScore', 'voor 1 toastje|voor 1 beschuit'], ['word splitting', 'wordsOf', '.filter(Boolean).map(singular)'],
    ['plural endings', 'singular', 'oes|ches|shes'], ['little words left out of a search (stop words)', 'stop', "'zonder', 'with'"], ['drink words', 'isDrink', 'karnemelk|drank']]) {
    n += 3;
    if (!FS[name]) { console.error('FAIL', what, 'is not in foodsearch.js'); process.exit(1); }
    if (!fn.includes(copy)) { console.error('FAIL', what, 'is written differently now: change the text this test looks for'); process.exit(1); }
    if (app.includes(copy)) { console.error('FAIL the app has its own copy of', what); process.exit(1); }
  }
  same('a portion is ranked by its kind of food', [FS.measureScore('stuks', 'Vegetables', 5), FS.measureScore('stuks', 'Fruit', 120), FS.measureScore('voor 1 snee', 'Cheese', 20)], [2, 11, 9]);
}
// weight steps: the connector knows the kind of equipment of a library exercise from three lists of ids; they follow the app's library
{
  const i = app.indexOf('const LIB = [') + 'const LIB = '.length;
  let d = 0, k = i; for (; k < app.length; k++) { if (app[k] === '[') d++; else if (app[k] === ']' && --d === 0) break; }
  const lib = JSON.parse(app.slice(i, k + 1));
  const ids = (re) => lib.filter((l) => re.test(l.equipment || '')).map((l) => l.id);
  const inFn = (name) => { const m = fn0.match(new RegExp('const ' + name + " = new Set\\('([^']*)'")); return m ? m[1].split(' ') : null; };
  same('dumbbell exercises', ids(/dumbbell|kettlebell/i), inFn('LIB_DUMBBELL'));
  same('cable exercises', ids(/cable/i), inFn('LIB_CABLE'));
  same('barbell exercises', ids(/barbell|ez-bar|trap bar|safety squat/i), inFn('LIB_BARBELL'));
  same('barbell exercises that can be done lighter than the bar', lib.filter((l) => /barbell|ez-bar|trap bar|safety squat/i.test(l.equipment) && /ez-bar|machine/i.test(l.equipment) && !/dumbbell|kettlebell|cable/i.test(l.equipment)).map((l) => l.id), inFn('LIB_LIGHTBAR'));
  const prog = fs.readFileSync(new URL('../progression.js', import.meta.url), 'utf8');
  for (const re of ['/dumbbell|kettlebell/i', '/cable/i', '/barbell|ez-bar|trap bar|safety squat/i']) { n++; if (!prog.includes(re) || !fn0.includes(re)) { console.error('FAIL the equipment words differ:', re); process.exit(1); } }
}
console.log(n, 'parity checks passed');
