// The shared food search (foodsearch.js): the plain, raw variant of a food comes first, a plant milk that is not in the tables says so,
// amounts said with the food are understood ("half a bag of crisps", "a large cookie", "two handfuls of nuts", "200g kipfilet"), and the connector carries the same code.
import { createRequire } from 'module';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
const require = createRequire(import.meta.url);
const F = require('../foodsearch.js');
const read = (f) => JSON.parse(readFileSync(new URL('../' + f, import.meta.url), 'utf8'));
const nevo = read('foods-nevo.json'), usda = read('foods-usda.json'), por = read('portions-nevo.json');
const items = [];
for (const [ref, nl, en, syn, g, kcal, p, c, f, unit] of nevo.foods) items.push({ src: 'nevo', ref: String(ref), name: nl, alt: en || '', type: nevo.groups[g], kcal, p, c, f, unit: unit === 'ml' ? 'ml' : 'g', w: F.wordsOf(nl), wsyn: F.wordsOf(syn || ''), w2: F.wordsOf(en || '') });
for (const [ref, name, g, kcal, p, c, f] of usda.foods) items.push({ src: 'usda', ref: String(ref), name, alt: '', type: usda.groups[g], kcal, p, c, f, unit: 'g', w: F.wordsOf(name), wsyn: [], w2: [] });
for (const it of items) it.unit = F.isDrink(it) ? 'ml' : 'g';
const db = { items, byKey: new Map(items.map((i) => [i.src + ':' + i.ref, i])), portie: por.p };
let n = 0;
const ok = (c, m) => { n += 1; if (!c) { console.error('FAIL', m); process.exit(1); } };
const top = (q, k = 1) => F.search(db, q, { limit: 8 }).foods.slice(0, k).map((f) => f.name);

// ---- F-04: the plain form first
ok(/rauw/.test(top('komkommer')[0]) && !/gekookt/.test(top('komkommer')[0]), 'komkommer: raw first, got ' + top('komkommer'));
ok(/rauw/.test(top('cucumber')[0]) || /raw/i.test(top('cucumber')[0]), 'cucumber: raw first, got ' + top('cucumber'));
ok(/gekookt/.test(top('komkommer gekookt')[0]), 'komkommer gekookt: still the boiled one');
ok(/rauw/.test(top('tomaat')[0]) && !/gestoofd|zongedroogd/.test(top('tomaat')[0]), 'tomaat: raw, not stewed: ' + top('tomaat'));
ok(/^Aardappelen rauw/.test(top('aardappel')[0]), 'aardappel: the potato, not sweet potato or starch: ' + top('aardappel', 3));
ok(/^Aardappelen rauw/.test(top('potato')[0]), 'potato: the potato, not sweet potato: ' + top('potato', 3));
ok(!/sausage/i.test(top('brown rice cooked', 2).join('|')), 'brown rice cooked: no sausage in the first two: ' + top('brown rice cooked', 3));
ok(/^Rijst zilvervlies/.test(top('brown rice cooked')[0]), 'brown rice cooked: brown rice first');
// a plant milk is not in the tables: no goat milk or porridge in its place
for (const q of ['oat milk', 'haverdrank']) { const r = F.search(db, q, { limit: 8 }); ok(r.foods.length === 0 && (r.plant || q === 'haverdrank'), q + ' finds nothing and says it is a plant version: ' + r.foods.map((f) => f.name)); }
ok(/^Melk/.test(top('milk')[0] || top('melk')[0]), 'plain milk is still found');

// ---- the connector's behaviour that must stay: not_matched words, English names, the brood compound
{
  const r = F.search(db, 'white chocolate cookie', { limit: 5 });
  ok(r.foods.length > 0 && r.missing.length > 0, 'white chocolate cookie: close foods with the left-out words');
  ok(top('brood wit', 8).some((x) => /^Tarwebrood wit/.test(x)), 'brood wit finds tarwebrood wit');
  ok(top('chicken breast', 8).some((x) => /^Kipfilet/.test(x)), 'English names work: chicken breast');
}

// ---- amounts said with the food
const am = (q) => { const r = F.search(db, q, { limit: 6 }); const f = r.foods[0]; return { food: f, text: r.text, amount: f ? F.amountFor(db, f, r.amount) : null, am: r.amount }; };
{
  const h = am('half a bag of crisps');
  ok(h.text === 'crisps' && h.am.count === 0.5 && h.am.unit === 'bag', 'half a bag of crisps: parsed ' + JSON.stringify(h.am));
  ok(/^Chips/.test(h.food.name) && h.amount.g === 87.5, 'half a bag of crisps: half of the 175 g bag, got ' + JSON.stringify(h.amount) + ' ' + h.food.name);
  const c = am('a large cookie');
  ok(/ookie/.test(c.food.name) && c.amount.g === 75 && /large/.test(c.amount.portion), 'a large cookie: the large bakery cookie, 75 g, got ' + JSON.stringify(c.amount) + ' ' + c.food.name);
  const hf = am('two handfuls of nuts');
  ok(/^Noten/.test(hf.food.name) && hf.amount.g === 60, 'two handfuls of nuts: 2 x 30 g, got ' + JSON.stringify(hf.amount) + ' ' + hf.food.name);
  const e = am('2 eggs');
  ok(/^Ei /.test(e.food.name) && e.amount.count === 2 && e.amount.g >= 80 && e.amount.g <= 130, '2 eggs: two pieces, got ' + JSON.stringify(e.amount));
  const k = am('200g kipfilet');
  ok(/^Kipfilet/.test(k.food.name) && k.amount.g === 200, '200g kipfilet: 200 g');
  ok(am('kipfilet 150 g').amount.g === 150, 'kipfilet 150 g: 150 g');
  ok(am('250 ml melk').amount.g === 250, '250 ml melk: 250');
  ok(F.parseAmount('banaan') === null && F.parseAmount('kwark') === null, 'no amount in a plain food');
  ok(am('glass of milk').amount.g === 200, 'glass of milk: a glass, 200 g');
}

// ---- the connector carries the same code
execFileSync('python3', [new URL('../tools/sync_plancheck.py', import.meta.url).pathname]);
const fn = readFileSync(new URL('../supabase/functions/mcp/index.ts', import.meta.url), 'utf8');
ok(fn.includes(readFileSync(new URL('../foodsearch.js', import.meta.url), 'utf8')), 'the connector carries foodsearch.js unchanged (run python3 build.py)');
console.log(n + ' food search checks passed');
