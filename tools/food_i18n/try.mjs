// Try searches in one language against the real tables: node tools/food_i18n/try.mjs fr poulet "pomme de terre" riz
import { createRequire } from 'module'; import { readFileSync } from 'node:fs';
const require = createRequire(import.meta.url); const F = require('../../foodsearch.js');
const read = (f) => JSON.parse(readFileSync(new URL('../../' + f, import.meta.url), 'utf8'));
const lang = process.argv[2]; const loc = read('tools/food_i18n/' + lang + '.json');
const fold = (t) => String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ß/g, 'ss').replace(/[œŒ]/g, 'oe').replace(/[æÆ]/g, 'ae').toLowerCase();
const singular = (w) => (w.length > 4 && /(oes|ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w);
const wordsOf = (t) => fold(t).split(/[^a-z0-9]+/).filter(Boolean).map(singular);
const nevo = read('foods-nevo.json'), usda = read('foods-usda.json'), por = read('portions-nevo.json');
const items = [];
nevo.foods.forEach(([ref, nl, en, syn, g, kcal, p, c, f, unit]) => { const it = { src: 'nevo', ref, name: nl, alt: en, type: nevo.groups[g], kcal, p, c, f, unit, w: wordsOf(nl), wsyn: wordsOf(syn), w2: wordsOf(en) }; const l = loc[ref]; if (l) { it.loc = l[0]; it.w3 = wordsOf(l[0].replace(/(\p{L})-(\p{L})/gu, '$1$2')); it.wsyn3 = wordsOf(l[1]); it.l3 = lang; } items.push(it); });
usda.foods.forEach(([ref, name, g, kcal, p, c, f]) => items.push({ src: 'usda', ref, name, alt: '', type: usda.groups[g], kcal, p, c, f, unit: 'g', w: wordsOf(name), wsyn: [], w2: [] }));
const db = { items, byKey: new Map(items.map((i) => [i.src + ':' + i.ref, i])), portie: por.p, l3: lang };
for (const q of process.argv.slice(3)) { const r = F.search(db, q, { limit: 4 }); console.log(q.padEnd(22), '→', r.foods.map((f) => f.loc || f.name).join(' | ')); }
