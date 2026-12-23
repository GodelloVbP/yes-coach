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
// a plant milk finds the table's plant drinks, unsweetened first: no goat milk or porridge in its place, in any language and as one word
for (const [q, re] of [['oat milk', /^Drink haver-/], ['Hafermilch', /^Drink haver-/], ['sojamelk', /^Drink soja-/], ['lait de soja', /^Drink soja-/], ['leche de almendra', /^Drink amandel-/], ['latte di riso', /^Drink rijst-/], ['rice milk', /^Drink rijst-|rice milk/], ['soy yoghurt', /^Plantaardig alternatief voor .*yoghurt obv soja/], ['yaourt au soja', /^Plantaardig alternatief voor .*yoghurt obv soja/]]) {
  const r = F.search(db, q, { limit: 8 });
  ok(r.plant && r.foods.length && r.foods.every((f) => re.test(f.name)) && / z suiker|unsweetened/.test(r.foods[0].name), q + ': the plant version, unsweetened first: ' + r.foods.map((f) => f.name));
}
ok(top('coconut milk')[0] === 'Kokosmelk', 'coconut milk: the cooking coconut milk first, then the drinks: ' + top('coconut milk', 3));
ok(top('melk')[0] === 'Melk halfvolle' && top('Milch')[0] === 'Melk halfvolle', 'plain milk is still cow milk');
// "haverdrank" is one letter off the table's "haverdrink" (NEVO now has an oat drink): the oat drink, and still no goat milk or porridge
{ const r = F.search(db, 'haverdrank', { limit: 8 }); ok(r.foods.length > 0 && r.foods.every((f) => /^Drink haver/.test(f.name)) && r.fixed && r.fixed.q === 'haverdrink', 'haverdrank: read as haverdrink, the oat drink only: ' + r.foods.map((f) => f.name) + ' ' + JSON.stringify(r.fixed)); }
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

// ---- names in the person's language (the app sets w3, wsyn3 and l3 on the Dutch foods from foods-names-<lang>.json)
{
  const loc = (lang, names) => {
    const its = items.map((i) => Object.assign({}, i));
    its.forEach((i) => { const l = i.src === 'nevo' && names[i.ref]; if (l) { i.loc = l[0]; i.w3 = F.wordsOf(l[0].replace(/(\p{L})-(\p{L})/gu, '$1$2')); i.wsyn3 = F.wordsOf(l[1]); i.l3 = lang; } });
    return { items: its, byKey: new Map(its.map((i) => [i.src + ':' + i.ref, i])), portie: por.p, l3: lang };
  };
  const top = (d, q, k = 1) => F.search(d, q, { limit: 6 }).foods.slice(0, k).map((f) => f.loc || f.name);
  const fr = loc('fr', { 2341: ['Filet de poulet pané cru', ''], 2342: ['Filet de poulet en pâte à frire cru', ''], 2654: ['Filet de poulet (charcuterie)', 'poulet'], 1392: ['Filet de poulet cuit', 'poulet'], 1634: ['Filet de poulet cru', 'poulet'], 1408: ['Bœuf en dés cru', ''], 1543: ['Bœuf en dés cuit', ''], 2909: ['Porc en dés cuit', ''], 3024: ['Porc en dés cru', ''], 1: ['Pommes de terre crues', ''], 671: ['Patate douce crue', ''] });
  { const t = top(fr, 'poulet', 4); ok(t.every((x) => /poulet/.test(x)) && (!t.includes('Filet de poulet cuit') || t.indexOf('Filet de poulet cru') < t.indexOf('Filet de poulet cuit')), 'French "poulet": chicken only, raw before cooked, not the Dutch "Runderpoulet" (beef), got ' + t); }
  ok(top(fr, 'poulet cuit')[0] === 'Filet de poulet cuit', 'French "poulet cuit": the cooked one, got ' + top(fr, 'poulet cuit', 3));
  ok(top(fr, 'kipfilet', 2).every((x) => /poulet/.test(x)), 'French: the Dutch word still finds the chicken, shown in French, got ' + top(fr, 'kipfilet', 2));
  ok(top(fr, 'chicken breast', 2).every((x) => /poulet/.test(x)), 'French: the English words still find it, got ' + top(fr, 'chicken breast', 2));
  ok(F.wordsOf('Œufs').join() === 'oeuf' && F.wordsOf('Weißbrot').join() === 'weissbrot', 'œ is oe and ß is ss, got ' + F.wordsOf('Œufs') + ' ' + F.wordsOf('Weißbrot'));
  const de = loc('de', { 279: ['Vollmilch', 'Milch, Frischmilch'], 1: ['Kartoffeln, roh', ''], 671: ['Süßkartoffel, roh', ''], 248: ['Weißbrot', 'Toastbrot'] });
  ok(top(de, 'milch')[0] === 'Vollmilch', 'German "milch": a search word that ends a compound of the name counts as the name, got ' + top(de, 'milch', 3));
  ok(top(de, 'kartoffel')[0] === 'Kartoffeln, roh', 'German "kartoffel": the potato before the sweet potato, got ' + top(de, 'kartoffel', 3));
  ok(top(de, 'weissbrot')[0] === 'Weißbrot', 'German "weissbrot" finds Weißbrot, got ' + top(de, 'weissbrot', 3));
  const it = loc('it', { 1634: ['Petto di pollo crudo', 'pollo'], 919: ['Merluzzo nero 0', ''], 3318: ['Merluzzo nero 1', ''], 3319: ['Merluzzo nero 2', ''], 5342: ['Merluzzo nero 3', ''] });
  ok(top(it, 'pollo')[0] === 'Petto di pollo crudo', 'Italian "pollo": the chicken, not pollock (a fish whose English name starts with pollo), got ' + top(it, 'pollo', 3));
}

// ---- names in the person's language from the real files (foods-names-<lang>.json), built the way the app and the connector build them (localize)
const real = (lang, extra) => {
  const doc = Object.assign(read('foods-names-' + lang + '.json'), extra || {});
  const its = items.map((i) => F.localize(Object.assign({}, i), doc));
  return { items: its, byKey: new Map(its.map((i) => [i.src + ':' + i.ref, i])), portie: por.p, l3: lang };
};
const topIn = (d, q, k = 1) => F.search(d, q, { limit: 8 }).foods.slice(0, k);
const FR = real('fr'), DE = real('de'), ES = real('es'), IT = real('it');

// ---- 1. typing mistakes: a word that matches nothing is read as the closest word (one letter off, two from 8 letters), only as a fallback
{
  ok(F.editDistance('chiken', 'chicken', 1) === 1 && F.editDistance('chikcen', 'chicken', 1) === 1 && F.editDistance('aaardapel', 'aardappel', 2) === 2 && F.editDistance('kaas', 'vis', 1) === 2, 'edit distance: a missing letter, two swapped letters and two changes');
  const r = F.search(db, 'chiken breast', { limit: 6 });
  ok(r.foods.length && /^Kipfilet/.test(r.foods[0].name) && r.fixed && r.fixed.q === 'chicken breast' && r.fixed.words[0][0] === 'chiken', 'chiken breast: read as chicken breast, the chicken fillet first: ' + r.foods.map((f) => f.name) + ' ' + JSON.stringify(r.fixed));
  for (const [q, want] of [['bananna', /^Banaan/], ['brocolli', /^Broccoli/], ['spinazei', /^Spinazie/], ['kipfillet', /^Kipfilet/], ['avocdo', /^Avocado/], ['aaardapel', /^Aardappel/]]) { const x = F.search(db, q, { limit: 4 }); ok(x.fixed && x.foods.length && want.test(x.foods[0].name), q + ': read as ' + (x.fixed && x.fixed.q) + ', got ' + x.foods.map((f) => f.name)); }
  ok(!F.search(db, 'kipfilet', { limit: 4 }).fixed && !F.search(db, 'banaan', { limit: 4 }).fixed, 'a word that is found is never changed');
  ok(!F.search(db, 'kaaz', { limit: 4 }).fixed, 'a word shorter than 5 letters is not guessed');
  ok(F.search(db, 'zzzqq xxyyzz', { limit: 4 }).foods.length === 0, 'nonsense still finds nothing');
  // only when nothing was found: "white chocolate cookie" (every word real) still goes to the closest foods with the left-out words, not a spelling guess
  const w = F.search(db, 'white chocolate cookie', { limit: 4 });
  ok(!w.fixed && w.missing.length, 'every word real: no spelling guess, the left-out words as before');
  ok(F.search(FR, 'pouelt', { limit: 4 }).foods.some((f) => /poulet/i.test(f.loc || '')), 'French: a typo is read against the French names too: ' + topIn(FR, 'pouelt', 3).map((f) => f.loc || f.name));
}

// ---- 2. dish words and the same food in other languages: the food people mean
{
  const t1 = (q, d = db) => (topIn(d, q)[0] || {}).name || '';
  const bol = F.search(db, 'spaghetti bolognese', { limit: 8 }).foods.map((f) => f.name);
  ok(/^Spaghetti bolognese/.test(bol[0]) && bol.some((n) => /^Pasta witte gem gekookt/.test(n)) && bol.some((n) => /^Saus bolognese/.test(n)) && bol.some((n) => /^Gehakt runder/.test(n)), 'spaghetti bolognese: the dish, then the pasta, the sauce and the beef: ' + bol);
  ok(F.search(db, 'spag bol', { limit: 4 }).foods.length > 0, 'spag bol too');
  for (const q of ['fries', 'frites', 'patat', 'Pommes', 'pommes frites']) ok(/^Frites bereid gem/.test(t1(q)), q + ': the fries, got ' + t1(q));
  for (const q of ['oatmeal', 'porridge', 'havermoutpap', 'Haferbrei']) ok(/^Pap havermout/.test(t1(q)), q + ': the porridge, got ' + t1(q));
  for (const q of ['havermout', 'Haferflocken', "flocons d'avoine", 'copos de avena', "fiocchi d'avena"]) ok(/^Vlokken haver/.test(t1(q)), q + ': the oats, got ' + t1(q));
  for (const q of ['yoghurt', 'yogurt', 'Joghurt', 'yaourt', 'yogur']) ok(/^Yoghurt (volle|halfvolle|magere)$/.test(t1(q)), q + ': plain yoghurt, got ' + t1(q));
  for (const q of ['PB', 'peanut butter', 'pindakaas', 'Erdnussbutter', 'beurre de cacahuète', 'burro di arachidi', 'mantequilla de cacahuete']) ok(t1(q) === 'Pindakaas', q + ': peanut butter, got ' + t1(q));
  for (const q of ['chicken breast', 'kipfilet', 'Hähnchenbrust', 'blanc de poulet', 'pechuga de pollo', 'petto di pollo']) ok(/^Kipfilet/.test(t1(q)), q + ': the chicken fillet, got ' + t1(q));
  for (const q of ['Rinderhack', 'carne picada', 'viande hachée']) ok(/^Gehakt runder/.test(t1(q)), q + ': minced beef, got ' + t1(q));
  for (const q of ['Kartoffel', 'patata']) ok(/^Aardappelen rauw/.test(t1(q)), q + ': the potato, got ' + t1(q));
  ok(/^Kaas Goudse/.test(t1('Käse')) && /^Rijst witte gekookt/.test(t1('arroz')) && /^Ei kippen/.test(t1('huevos')), 'Käse, arroz, huevos: cheese, rice, eggs');
  // every curated word leads somewhere: each search an entry makes finds a food
  for (const [keys, to] of F.ALIASES) for (const q of to) ok(F.searchOne(db, q, 2).length > 0, 'the search "' + q + '" for ' + keys[0] + ' finds a food');
  ok(F.ALIASES.length <= 80, 'the list stays small: ' + F.ALIASES.length + ' entries');
  // a word in the person's language still means what it means there: French "pommes" are apples and potatoes, the fries come after
  ok(!/^Frites/.test(t1('pommes', FR)) && /pomme/i.test(topIn(FR, 'pommes')[0].loc), 'French "pommes": the French foods first, got ' + topIn(FR, 'pommes', 3).map((f) => f.loc || f.name));
}

// ---- 3. a food named after another food comes after the plain one: "beurre" is butter, not cocoa butter; also in Dutch, Spanish and Italian
{
  const refs = (d, q, k) => topIn(d, q, k).map((f) => f.ref);
  const b = refs(FR, 'beurre', 8);
  ok(['879', '310'].includes(b[0]) && ['879', '310'].includes(b[1]) && b.indexOf('434') > 1, 'French "beurre": the two butters first, cocoa butter after them, got ' + topIn(FR, 'beurre', 6).map((f) => f.loc));
  ok(b.indexOf('455') > 1, 'and peanut butter after the butter');
  const nl = refs(db, 'boter', 6);
  ok(['310', '879'].includes(nl[0]) && ['310', '879'].includes(nl[1]), 'Dutch "boter": the butters before "Boter chocolade-" (a compound: cocoa butter), got ' + topIn(db, 'boter', 4).map((f) => f.name));
  ok(['310', '879'].includes(refs(ES, 'mantequilla', 2)[0]) && ['310', '879'].includes(refs(ES, 'mantequilla', 2)[1]), 'Spanish "mantequilla": butter first, got ' + topIn(ES, 'mantequilla', 4).map((f) => f.loc));
  ok(['310', '879'].includes(refs(IT, 'burro', 2)[0]) && !refs(IT, 'burro', 2).includes('455'), 'Italian "burro": butter, not "Burro di arachidi", got ' + topIn(IT, 'burro', 4).map((f) => f.loc));
  ok(['310', '879'].includes(refs(DE, 'butter', 1)[0]), 'German "Butter": butter, got ' + topIn(DE, 'butter', 3).map((f) => f.loc || f.name));
  // bread named after its grain is not "named after another food": wheat bread stays among the first breads
  ok(topIn(FR, 'pain', 4).some((f) => /^Pain de blé/.test(f.loc)), 'French "pain": "Pain de blé" (wheat bread) is still near the top, got ' + topIn(FR, 'pain', 4).map((f) => f.loc));
  ok(/^Beurre de cacahuète/.test(topIn(FR, 'beurre de cacahuète')[0].loc), 'asked for, it comes first: beurre de cacahuète');
}

// ---- 4. accents: "pâtes" (pasta) and "pâté" fold to the same word; typed with accents, the name written the same way comes first
{
  const p = topIn(FR, 'pâtes', 4).map((f) => f.loc);
  ok(p.every((n) => /^Pâtes /.test(n)), 'French "pâtes": pasta, no pâté, got ' + p);
  const e = topIn(FR, 'pâté', 3).map((f) => f.loc);
  ok(e.every((n) => /^Pâté /.test(n)), 'French "pâté": pâté, no pasta, got ' + e);
  ok(topIn(FR, 'pâtes', 8).some((f) => /^Pâtes blanches crues \(non cuites\)/.test(f.loc)), '"non cuites" is raw, not cooked: white pasta is among the first');
  ok(/^Hähnchen/.test(topIn(DE, 'hähnchen')[0].loc || ''), 'German "Hähnchen" with its umlaut: still the chicken');
}

// ---- 5. amounts said in Dutch, German, French, Spanish and Italian
{
  const P = (q) => { const a = F.parseAmount(q); return a && { count: a.count, unit: a.unit, size: a.size, rest: a.rest, grams: a.grams }; };
  const same = (q, want) => { const a = P(q); ok(a && Object.keys(want).every((k) => a[k] === want[k]), q + ': ' + JSON.stringify(a) + ' should have ' + JSON.stringify(want)); };
  same('een halve zak chips', { count: 0.5, unit: 'zak', rest: 'chips' });
  same('halve zak chips', { count: 0.5, unit: 'zak', rest: 'chips' });
  same('twee plakjes kaas', { count: 2, unit: 'plakje', rest: 'kaas' });
  same('drie sneetjes brood', { count: 3, unit: 'snee', rest: 'brood' });
  same('ein großer Keks', { count: 1, size: 'large', rest: 'keks' });
  same('zwei Scheiben Brot', { count: 2, unit: 'slice', rest: 'brot' });
  same('eine halbe Tüte Chips', { count: 0.5, unit: 'bag', rest: 'chips' });
  same('drei Esslöffel Haferflocken', { count: 3, unit: 'tablespoon', rest: 'haferflocken' });
  same('une demi baguette', { count: 0.5, rest: 'baguette' });
  same('un demi-paquet de chips', { count: 0.5, unit: 'bag', rest: 'chips' });
  same('deux tranches de pain', { count: 2, unit: 'slice', rest: 'pain' });
  same('une poignée d\'amandes', { count: 1, unit: 'handful', rest: 'amandes' });
  same('une cuillère à soupe de beurre de cacahuète', { count: 1, unit: 'tablespoon', rest: 'beurre de cacahuete' });
  same('un grand verre de lait', { count: 1, size: 'large', unit: 'glass', rest: 'lait' });
  same('medio paquete de patatas fritas', { count: 0.5, unit: 'bag', rest: 'patatas fritas' });
  same('dos rebanadas de pan', { count: 2, unit: 'slice', rest: 'pan' });
  same('una taza de leche', { count: 1, unit: 'cup', rest: 'leche' });
  same('mezzo sacchetto di patatine', { count: 0.5, unit: 'bag', rest: 'patatine' });
  same('due fette di pane', { count: 2, unit: 'slice', rest: 'pane' });
  same('un bicchiere di latte', { count: 1, unit: 'glass', rest: 'latte' });
  for (const [w, n] of [['vijf', 5], ['zehn', 10], ['sept', 7], ['nueve', 9], ['otto', 8], ['quatre', 4], ['sechs', 6], ['dieci', 10]]) same(w + ' eieren', { count: n, rest: 'eieren' });
  same('half a bag of crisps', { count: 0.5, unit: 'bag', rest: 'crisps' });
  same('a quarter of a pizza', { count: 0.25, rest: 'pizza' });
  ok(F.parseAmount('kwark') === null && F.parseAmount('poulet') === null && F.parseAmount('mezzo') === null, 'no amount in a plain food, and an amount word alone is a search');
  // the grams follow, as in English
  const g = (d, q) => { const r = F.search(d, q, { limit: 6 }); const f = r.foods[0]; return f ? (F.amountFor(d, f, r.amount) || {}).g : null; };
  ok(g(db, 'een halve zak chips') === 87.5 && g(db, 'medio paquete de patatas fritas') === 87.5 && g(db, 'mezzo sacchetto di patatine') === 87.5 && g(db, 'un demi-paquet de chips') === 87.5, 'half a bag of crisps in Dutch, Spanish, Italian and French: 87.5 g, as in English');
  ok(g(DE, 'zwei Scheiben Brot') === 70 && g(FR, 'deux tranches de pain') === 70 && g(IT, 'due fette di pane') === 70, 'two slices of bread in German, French and Italian: 2 × 35 g');
  ok(g(db, 'ein großer Keks') === 75, 'ein großer Keks: the large bakery cookie, 75 g');
  ok(g(db, 'twee handjes noten') === 60, 'twee handjes noten: 2 × 30 g');
  // a size word that is part of a name is not an amount: "petits pois" are peas, "un petit pain" a roll
  { const r = F.search(FR, 'petits pois', { limit: 4 }); ok(!r.amount && /^Petits pois/.test(r.foods[0].loc), 'French "petits pois": the peas, no "small" amount, got ' + JSON.stringify(r.amount) + ' ' + (r.foods[0] || {}).loc); }
  { const r = F.search(FR, 'un petit pain', { limit: 4 }); ok(!r.amount && /^Petit pain/.test(r.foods[0].loc), 'French "un petit pain": a roll'); }
}

// ---- 5b. words that look like an amount but are what the food is called
{
  const FR = real('fr'), IT = real('it');
  const S = (d, q) => { const r = F.search(d, q, { limit: 6 }); const f = r.foods[0] || {}; return { am: r.amount, name: f.loc || f.name || '', g: (F.amountFor(d, f, r.amount) || {}).g }; };
  const called = (d, q, re) => { const r = S(d, q); ok(!r.am && re.test(r.name), q + ' is a food, no amount: ' + JSON.stringify(r)); };
  for (const q of ['big mac', 'Big Mac', 'a big mac', 'big ma']) called(db, q, /BIG MAC/);
  for (const q of ['quarter pounder', 'a quarter pounder', 'quarter pounder with cheese']) called(db, q, /QUARTER POUNDER/);
  for (const q of ['3 musketeers', '3 musketeers bar']) called(db, q, /3 MUSKETEERS/);
  called(db, '100 grand', /100 GRAND/);
  called(db, 'half and half', /half and half/);
  called(db, 'half om half gehakt', /half-om-half|hoh/);
  for (const q of ['quattro formaggi', 'pizza quattro formaggi', 'quattro formaggi pizza']) called(db, q, /quattro formaggi/);
  called(IT, 'quattro formaggi', /quattro formaggi/);
  called(FR, 'quatre fromages', /quatre fromages/);
  // an amount in front of such a name is still one
  { const r = S(db, '2 big macs'); ok(r.am && r.am.count === 2 && !r.am.size && r.am.rest === 'big macs' && /BIG MAC/.test(r.name), '2 big macs: two of them: ' + JSON.stringify(r)); }
  { const r = S(db, '200 g big mac'); ok(r.g === 200 && !r.am.size && /BIG MAC/.test(r.name), '200 g big mac: ' + JSON.stringify(r)); }
  { const r = S(FR, 'deux petits pains'); ok(r.am && r.am.count === 2 && /^Petit pain/.test(r.name), 'deux petits pains: two rolls: ' + JSON.stringify(r)); }
  // and words that say how much keep doing so
  for (const [q, want] of [['2 eggs', { count: 2 }], ['a large cookie', { count: 1, size: 'large' }], ['large fries', { size: 'large' }], ['small potato', { size: 'small' }], ['half an apple', { count: 0.5 }], ['half apple', { count: 0.5 }], ['halve pizza', { count: 0.5 }],
    ['half the pizza', { count: 0.5 }], ['2 milk', { count: 2 }], ['2 fruits', { count: 2 }], ['2 cups milk', { count: 2, unit: 'cup' }], ['half volle melk', { count: 0.5 }], ['vier eieren', { count: 4 }]]) {
    const a = F.amountIn(db, q); ok(a && Object.keys(want).every((k) => a[k] === want[k]), q + ' is an amount: ' + JSON.stringify(a));
  }
  { const a = F.amountIn(IT, '2 noci'); ok(a && a.count === 2, '2 noci: two nuts: ' + JSON.stringify(a)); }
  ok(F.amountIn(db, 'half (') && F.amountIn(db, '2 c++') && F.search(db, 'big (mac', { limit: 3 }).foods.length >= 0, 'signs in the words do no harm');
}

// ---- 5c. twelve hundred grams, typed with a dot or a comma
for (const [q, g] of [['1.200 g kipfilet', 1200], ['1,200 ml melk', 1200], ['1,250 kg kipfilet', 1250], ['1.5 kg kipfilet', 1500], ['0,125 l melk', 125], ['12,5 g boter', 12.5], ['0,250 g zout', 0.3], ['kipfilet 1200 g', 1200]]) ok((F.parseAmount(q) || {}).grams === g, q + ' is ' + g + ' g: ' + JSON.stringify(F.parseAmount(q)));

// ---- 6. US foods in the person's language: each part of the name translated, joined again (foods-names-<lang>.json "useg")
{
  const useg = { beef: 'Bœuf', brisket: 'poitrine', whole: 'entière', 'separable lean only': 'maigre seulement', raw: 'cru', 'chicken': 'Poulet', 'broilers or fryers': 'poulets de chair', breast: 'blanc', 'meat only': 'viande seule', 'cooked': 'cuit', 'roasted': 'rôti' };
  const d = real('fr', { useg });
  const br = d.byKey.get('usda:168607');
  ok(br.loc === 'Bœuf, poitrine, entière, maigre seulement, all grades, cru' && br.l3 === 'fr' && br.w3.includes('poitrine'), 'a US name is composed from its translated parts, an untranslated part stays English: ' + br.loc);
  ok(!d.byKey.get('usda:167512').loc, 'a US food with no translated part keeps its English name only');
  ok(d.byKey.get('usda:171477').loc === 'Poulet, poulets de chair, blanc, viande seule, cuit, rôti', 'chicken breast roasted, in French: ' + d.byKey.get('usda:171477').loc);
  const r = F.search(d, 'poitrine de boeuf', { limit: 8 }).foods;
  ok(r.some((f) => f.ref === '168607'), 'the French words find the US food: ' + r.map((f) => f.loc || f.name));
  ok(F.search(d, 'beef brisket', { limit: 8 }).foods.some((f) => f.ref === '168607'), 'and the English words still do');
  ok(F.search(d, 'chicken breast', { limit: 3 }).foods.every((f) => /poulet/i.test(f.loc || '')), 'English "chicken breast" for a French speaker: the chicken, shown in French');
  ok(F.localize({ src: 'usda', ref: '1', name: 'Beef, raw', w: [] }, { lang: 'fr', names: {} }).loc === undefined, 'without useg nothing changes');
{ const useg = { salami: 'Salami', cooked: 'cuit', turkey: 'Dinde', beef: 'bœuf', raw: 'cru', kellogg: 'KELLOGG' };
  ok(F.localize({ src: 'usda', ref: '1', name: 'Salami, cooked, turkey', w: [] }, { lang: 'fr', names: {}, useg }).loc === 'Salami, cuit, dinde', 'French US name: a later part starts small');
  ok(F.localize({ src: 'usda', ref: '1', name: 'Beef, raw', w: [] }, { lang: 'fr', names: {}, useg }).loc === 'Bœuf, cru', 'and the first part starts with a capital');
  ok(F.localize({ src: 'usda', ref: '1', name: 'Salami, cooked, turkey', w: [] }, { lang: 'de', names: {}, useg: { salami: 'Salami', cooked: 'gekocht', turkey: 'Pute' } }).loc === 'Salami, gekocht, Pute', 'German nouns keep their capital');
  ok(F.localize({ src: 'usda', ref: '1', name: 'Cereals, KELLOGG', w: [] }, { lang: 'fr', names: {}, useg: { cereals: 'Céréales', kellogg: 'KELLOGG' } }).loc === 'Céréales, KELLOGG', 'a brand in capitals stays'); }
}

// ---- the connector carries the same code
execFileSync('python3', [new URL('../tools/sync_plancheck.py', import.meta.url).pathname]);
const fn = readFileSync(new URL('../supabase/functions/mcp/index.ts', import.meta.url), 'utf8');
ok(fn.includes(readFileSync(new URL('../foodsearch.js', import.meta.url), 'utf8')), 'the connector carries foodsearch.js unchanged (run python3 build.py)');
console.log(n + ' food search checks passed');
