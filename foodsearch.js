// Food search: one matching, ranking and portion logic for the app and the connector. Pure: no page, no storage, no network.
// The app loads it as window.YC_FOODSEARCH; the connector carries a copy (supabase/functions/mcp/index.ts, between the FOODSEARCH markers),
// kept the same by tools/sync_plancheck.py and tests/foodsearch.test.mjs.
// A food is { src, ref, name, alt, type, w, w2, wsyn, unit, kcal, p, c, f } (w, w2, wsyn: folded singular words of the name, the English name and the synonyms);
// in the app a Dutch food can also carry w3 and wsyn3: the words of its name and search words in the person's language (German, French, Spanish, Italian);
// a db is { items: [food], byKey, portie: { ref: [[measure, grams], ...] } }.
(function (root) {
  'use strict';
const fold = (t) => String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ß/g, 'ss').replace(/[œŒ]/g, 'oe').replace(/[æÆ]/g, 'ae').toLowerCase();
const singular = (w) => (w.length > 4 && /(oes|ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w);
const wordsOf = (t) => fold(t).split(/[^a-z0-9]+/).filter(Boolean).map(singular);
// what counts as a drink, counted in millilitres (the same words as the app)
const DRINK_RE = /^(melk|milk|karnemelk|drank|drink|juice|sap|smoothie|shake|koffie|coffee|thee|tea)\b/; // the first word of the name: "Melk volle" is a drink, "Tarwebrood wit melk" is bread
const NOT_DRINK_RE = /poeder|powder|gecondenseerd|condensed|ijs|ice cream|pudding|vla|cake|koek|bar\b|reep/;
const isDrink = (it) => !/poeder|powder/.test(fold(it.name + ' ' + (it.alt || ''))) && (it.unit === 'ml' || it.type === 'Drinks' || it.type === 'Alcohol' || ((DRINK_RE.test(fold(it.name)) || DRINK_RE.test(fold(it.alt || ''))) && !NOT_DRINK_RE.test(fold(it.name + ' ' + (it.alt || '')))));

// the search the app uses (every typed word starts a word of the name; short, plain, Dutch foods first), plus a second pass for
// Dutch compound words ("brood" finds "tarwebrood") when the first pass fills fewer than the limit
const PROCESSED = ['breaded', 'fried', 'battered', 'canned', 'frozen', 'sweetened', 'flavored', 'tender', 'nugget', 'patty', 'microwaved', 'fast', 'restaurant', 'sliced', 'deli', 'roll', 'prepackaged', 'powder', 'luncheon', 'dried', 'gedroogd', 'sauce', 'pie', 'taart', 'strudel', 'turnover', 'flap', 'light', 'zero', 'diet', 'lite', 'suikervrij'];
const STOP = ['met', 'zonder', 'with', 'without', 'and', 'en', 'of', 'de', 'het', 'een', 'a', 'an', 'the', 'in', 'van', 'from', 'on',
  'mit', 'ohne', 'und', 'der', 'die', 'das', 'ein', 'eine', 'avec', 'sans', 'et', 'du', 'des', 'la', 'le', 'les', 'un', 'une', 'au', 'aux', 'con', 'sin', 'y', 'el', 'los', 'las', 'una', 'del', 'senza', 'e', 'di', 'della', 'il', 'lo'];
// the tables say it in different words: NEVO "gekookt" / "boiled", USDA "cooked"; "raw" is "rauw"
const SAME = { cooked: ['boiled', 'gekookt'], boiled: ['cooked', 'gekookt'], gekookt: ['boiled', 'cooked'], raw: ['rauw', 'uncooked'], rauw: ['raw'], fried: ['gebakken'], gebakken: ['fried'], grilled: ['gegrild', 'broiled'], gegrild: ['grilled'], roasted: ['geroosterd'], geroosterd: ['roasted'] };
// a cooked, stewed, dried or tinned form comes after the plain one unless the query asks for it ("komkommer" is the raw cucumber, "komkommer gekookt" the boiled one),
// and a different food that shares the word (sweet potato for "aardappel", potato starch for "potato") comes after the plain food
const PREPARED = ['gekookt', 'boiled', 'cooked', 'gestoofd', 'stewed', 'gebakken', 'fried', 'gebraden', 'roasted', 'geroosterd', 'gegrild', 'grilled', 'zongedroogd', 'gedroogd', 'dried', 'blik', 'canned', 'tinned', 'zoetzuur', 'pickled', 'voorgekookt', 'precooked',
  'gekocht', 'gegart', 'gebraten', 'gebacken', 'frittiert', 'getrocknet', 'konserve', 'cuit', 'cuite', 'grille', 'seche', 'conserve', 'cocido', 'cocida', 'frito', 'frita', 'asado', 'asada', 'hervido', 'hervida', 'conserva', 'cotto', 'cotta', 'fritto', 'fritta', 'arrosto', 'bollito', 'bollita', 'lesso', 'essiccato',
  'gekochte', 'gebratene', 'gebackene', 'getrocknete', 'dose', 'bocal', 'lata', 'scatola', 'barattolo', 'sechee', 'poele', 'poelee', 'cotti', 'cotte', 'fritti', 'fritte', 'bolliti', 'bollite', 'essiccati', 'essiccate', 'arrostito', 'arrostita'];
// the little words for "with" that join a second food to the first in French, Spanish, Italian and German names ("riz au lait", "arroz con leche",
// "pasta alla panna", "mit Käse"): that makes it a dish. "de" and "di" (of) do not: "Œuf de poule" is an egg
const LINK = ['au', 'aux', 'a', 'avec', 'con', 'al', 'alla', 'ai', 'mit'];
const VARIANT = ['zoete', 'sweet', 'zetmeel', 'starch', 'meel', 'flour', 'sap', 'juice', 'poeder', 'powder',
  'suss', 'starke', 'mehl', 'saft', 'pulver', 'douce', 'fecule', 'farine', 'poudre', 'dulce', 'boniato', 'almidon', 'harina', 'zumo', 'jugo', 'polvo', 'dolce', 'amido', 'farina', 'succo', 'polvere'];
const searchOne = (db, q, limit, type = '') => {
  const typed = wordsOf(q);
  const toks = typed.filter((t) => !STOP.includes(t)).length ? typed.filter((t) => !STOP.includes(t)) : typed; // "coffee with milk": the little words are not searched for
  if (!toks.length) return [];
  const starts = (ws, t) => ws.some((w) => w.startsWith(t) || (SAME[t] || []).some((x) => w.startsWith(x)));
  const inside = (ws, t) => ws.some((w) => w.startsWith(t) || (w.length > t.length && w.endsWith(t)) || (SAME[t] || []).some((x) => w.startsWith(x))); // or the end of a Dutch compound: "brood" in "tarwebrood"
  const tk = fold(type);
  const hits = [];
  for (const it of db.items) {
    if (tk && (it.tf || fold(it.type)) !== tk) continue;
    let ws = null;
    let penalty = 0;
    let viaSyn = false;
    let local = false;
    const w3 = it.w3 && it.w3.length ? it.w3 : null;
    // the name in the person's language (app only) comes first: "poulet", "Hähnchen", and the end of a German compound ("brot" in "Weißbrot").
    // Such a food is not found by the end of a Dutch compound: "poulet" is not "Runderpoulet" (beef stew) for a French speaker
    let exactSyn = false;
    if (w3 && toks.every((t) => starts(w3, t))) { ws = w3; local = true; }
    // a search word typed whole counts as a real match ("papa" for Patatas, "Milch" for Vollmilch); most when it is also the end of a compound in the name
    else if (w3 && it.wsyn3.length && toks.every((t) => starts(w3, t) || it.wsyn3.includes(t)) && toks.some((t) => it.wsyn3.includes(t))) {
      ws = w3.concat(it.wsyn3); local = true;
      exactSyn = toks.some((t) => it.wsyn3.includes(t) && w3.some((w) => w.length > t.length && w.endsWith(t))) ? 27 : 23;
      penalty = exactSyn === 27 ? 6 : 2;
    }
    else if (w3 && toks.every((t) => inside(w3, t))) { ws = w3; penalty = it.l3 === 'de' ? 0 : 4; local = true; } // German puts the food last: "Weizenbrot" is bread
    else if (w3 && it.wsyn3.length && toks.every((t) => starts(w3, t) || starts(it.wsyn3, t))) { ws = w3.concat(it.wsyn3); penalty = 6; viaSyn = true; local = true; }
    else if (toks.every((t) => starts(it.w, t))) ws = it.w;
    else if (it.w2.length && toks.every((t) => starts(it.w2, t))) ws = it.w2;
    else if (!w3 && toks.every((t) => inside(it.w, t))) { ws = it.w; penalty = 4; }
    else if (!w3 && it.w2.length && toks.every((t) => inside(it.w2, t))) { ws = it.w2; penalty = 4; }
    // a synonym ("mosterdkool" for amsoi) only counts when the name does not match, and ranks below real name matches
    else if (it.wsyn.length && toks.every((t) => starts(it.w, t) || starts(it.wsyn, t))) { ws = it.w.concat(it.wsyn); penalty = 25; viaSyn = true; }
    if (!ws) continue;
    // a food with a name in the person's language, found only by its Dutch name ("pasta" is a spread in Dutch) or by part of an English word ("pollo" in "Pollock")
    if (!local && w3 && (ws !== it.w2 || !toks.every((t) => ws.includes(t)))) penalty += 12;
    let sc;
    if (local) {
      // French, Spanish and Italian name the food first and add to it after a little word: "Poulet cru" is chicken, "Graisse de poulet" is fat,
      // "Riz au lait" is a pudding. The first real word counts most; a word only found after it counts less; words after "de", "au", "con" that
      // were not typed make it a dish
      const real = ws.filter((w) => !STOP.includes(w));
      const first = real[0] || '';
      const hit = (w) => toks.some((t) => w.startsWith(t) || (w.length > t.length && w.endsWith(t)));
      sc = (exactSyn ? exactSyn : first.startsWith(toks[0]) ? 20 : first.length > toks[0].length && first.endsWith(toks[0]) ? (it.l3 === 'de' ? 20 : 16) : real.some((w) => toks.includes(w)) ? 14 : real.some(hit) ? 10 : 0) + (first === toks[0] ? 5 : 0) - Math.min(12, exactSyn ? w3.filter((w) => !STOP.includes(w)).length : real.length) + 3 - penalty;
      const li = ws.findIndex((w, i) => i > 0 && LINK.includes(w));
      if (li > 0 && ws.slice(li + 1).some((w) => !STOP.includes(w) && !hit(w))) sc -= 3; // a little: "con pelle" (with skin) is not a dish
    } else sc = (ws[0] ? (ws[0].startsWith(toks[0]) ? 20 : ws[0].length > toks[0].length && ws[0].endsWith(toks[0]) ? 16 : 0) : 0) + (ws[0] === toks[0] ? 5 : 0) - Math.min(12, ws.length) + (it.src === 'nevo' ? 3 : 0) - penalty;
    for (const t of toks) if (ws.includes(t)) sc += 3;
    for (const t of toks) if (ws.includes(t + 'je') || ws.includes(t + 'jes')) sc -= 8; // "broodje" is not "brood"
    for (const w of PROCESSED) if (ws.includes(w) && !toks.includes(w)) sc -= 3;
    if (it.src === 'usda' && /\b[A-Z]{3,}\b/.test(it.name)) sc -= 4;
    if (ws.includes('whole') && !toks.includes('whole')) sc += 2;
    // F-04: the food that was typed comes first, in its plain form
    const said = (w) => toks.some((t) => w === t || w.startsWith(t) || (t.length >= 4 && w.endsWith(t)) || (SAME[t] || []).some((x) => w.startsWith(x)));
    if (toks.length > 1 && it.src === 'usda' && ws[0] && !said(ws[0])) sc -= 6; // "brown rice cooked" is rice, not a pork sausage with rice
    for (const w of PREPARED) if (ws.includes(w) && !toks.some((t) => t === w || (SAME[t] || []).includes(w))) sc -= 8;
    for (const w of VARIANT) if ((ws.includes(w) || (w.length >= 5 && ws.some((x) => x.endsWith(w))) || (it.l3 === 'de' && w === 'suss' && ws.some((x) => x.startsWith(w)))) && !toks.includes(w)) sc -= 10; // also inside a compound (aardappelzetmeel, Süßkartoffel)
    hits.push([sc, it, viaSyn]);
  }
  // with three or more real name matches the synonym ones are only noise
  const real = hits.filter((h) => !h[2]);
  return (real.length >= 3 ? real : hits).sort((a, b) => b[0] - a[0]).slice(0, limit).map((h) => h[1]);
};

// what people type in English (or loosely) for foods the tables name in Dutch: the first search below is the food they most likely mean. Both copies carry this list.
const ALIASES = [
  [['bread', 'brood'], ['tarwebrood'], true],
  [['wholegrain bread', 'whole grain bread', 'wholemeal bread', 'whole wheat bread', 'wholewheat bread', 'volkoren brood', 'volkorenbrood'], ['tarwebrood volkoren']],
  [['brown bread', 'bruin brood', 'bruinbrood'], ['tarwebrood bruin']],
  [['white bread', 'wit brood', 'witbrood'], ['tarwebrood wit']],
  [['multigrain bread', 'multi grain bread', 'meergranen brood'], ['meergranenbrood']],
  [['rye bread', 'rogge brood'], ['roggebrood']],
  [['cheese', 'kaas', 'gouda', 'gouda cheese'], ['kaas goudse 48+'], true],
  [['cherry tomato', 'cherry tomatoes', 'tomato cherry'], ['tomaat kers']],
  [['passata', 'tomato passata', 'sieved tomato'], ['tomaat gezeefd']],
  [['orange juice', 'jus d orange', 'jus'], ['sap sinaasappel']],
  [['apple juice'], ['sap appel']],
  [['red wine'], ['wijn rode']],
  [['white wine'], ['wijn witte droge']],
  [['wine'], ['wijn'], true],
  [['beer', 'pils', 'pilsner', 'lager'], ['bier pils']],
  [['cola', 'coca cola', 'coke', 'pepsi', 'soda', 'soft drink', 'fizzy drink'], ['frisdrank m suiker m cafeine']],
  [['diet coke', 'cola zero', 'coke zero', 'cola light'], ['frisdrank light m cafeine']],
  [['fries', 'french fries', 'friet', 'frietjes', 'patat'], ['frites bereid gem']],
  [['pasta', 'spaghetti', 'penne', 'macaroni', 'fusilli'], ['pasta witte gem gekookt']],
  [['rice', 'white rice', 'rijst'], ['rijst witte gekookt']],
  [['brown rice'], ['rijst zilvervlies gekookt']],
  [['oatmeal', 'porridge', 'havermout pap'], ['pap havermout bereid']],
  [['oats', 'rolled oats', 'oat flakes', 'havermout', 'haver'], ['vlokken haver']],
  [['granola'], ['muesli krokante noten']],
  [['mayo', 'mayonnaise'], ['mayonaise']],
  [['chicken breast', 'chicken fillet', 'kipfilet'], ['kipfilet bereid', 'kipfilet rauw']],
  [['coffee', 'koffie'], ['koffie bereid']],
  [['cappuccino'], ['koffie cappuccino vers']],
  [['latte', 'caffe latte', 'cafe latte', 'latte macchiato'], ['koffie latte macchiato']],
  [['milk', 'melk'], ['melk halfvolle', 'melk volle'], true],
  [['semi skimmed milk', 'semi-skimmed milk', 'halfvolle melk'], ['melk halfvolle']],
  [['whole milk', 'full fat milk', 'volle melk'], ['melk volle']],
  [['skimmed milk', 'skim milk', 'magere melk'], ['melk magere']],
  [['greek yoghurt', 'greek yogurt', 'griekse yoghurt'], ['yoghurt griekse']],
  [['egg', 'eggs', 'ei', 'eieren'], ['ei kippen gekookt gem', 'ei kippen gebakken', 'ei kippen rauw gem'], true],
  [['boiled egg', 'boiled eggs', 'gekookt ei'], ['ei kippen gekookt gem']],
  [['fried egg', 'fried eggs', 'gebakken ei', 'spiegelei'], ['ei kippen gebakken']],
  [['pancake', 'pancakes', 'dutch pancake', 'dutch pancakes', 'pannenkoek'], ['pannenkoek huishoudelijk bereid m margarine']],
  [['dark chocolate', 'pure chocolade'], ['chocolade puur']],
  [['whole wheat pita', 'wholegrain pita', 'volkoren pita', 'whole grain pita'], ['bread pita whole wheat']],
  [['salmon', 'baked salmon', 'salmon fillet', 'zalm', 'zalmfilet', 'zalm gebakken'], ['salmon atlantic farmed cooked dry heat', 'zalm kweek']],
  [['protein shake', 'protein powder', 'whey', 'whey protein', 'whey protein powder', 'eiwitpoeder', 'eiwit shake', 'proteine shake', 'proteine poeder'], ['protein powder whey based']],
  [['toast', 'toasted bread', 'geroosterd brood', 'roosterbrood'], ['tarwebrood wit', 'tarwebrood bruin']],
  [['sushi', 'maki', 'sushi roll', 'sushi salmon', 'sushi tuna', 'sushi tonijn'], ['sushi m zalm en komkommer']],
  [['tomato soup', 'tomatensoep', 'soep tomaat'], ['soup tomato canned prepared equal volume water', 'soup tomato canned prepared equal volume milk']],
  [['tomato cream soup', 'cream of tomato soup', 'tomatensoep room'], ['soup tomato canned prepared equal volume milk', 'soup tomato bisque canned prepared']],
  [['tuna sandwich', 'tonijn sandwich', 'broodje tonijn', 'tuna salad', 'tonijnsalade'], ['tonijnsalade', 'tonijn in water blik']],
];
const aliasFor = (q) => { const k = wordsOf(q).join(' '); const hit = ALIASES.find(([keys]) => keys.some((x) => wordsOf(x).join(' ') === k)); return hit ? { to: hit[1], more: hit[2] === true } : null; };
// a loose word looks for the food people most likely mean; the plain search follows only for the general words (cheese, bread, milk) or when that finds nothing
const searchFoods = (db, q, limit, type = '') => {
  const al = aliasFor(q);
  if (!al) return searchOne(db, q, limit, type);
  const out = [];
  // with names in the person's language a word that is found there means what it means there ("latte" is milk in Italian, not the coffee): their own search first
  if (db.l3) { const own = searchOne(db, q, limit, type); const toks = wordsOf(q).filter((t) => !STOP.includes(t)); if (own[0] && own[0].w3 && toks.length && toks.every((t) => own[0].w3.concat(own[0].wsyn3 || []).some((w) => w.startsWith(t) || w.endsWith(t)))) own.forEach((f) => out.push(f)); }
  for (const query of al.to) for (const f of searchOne(db, query, limit, type)) if (!out.includes(f)) out.push(f);
  if (al.more || !out.length) for (const f of searchOne(db, q, limit, type)) if (!out.includes(f)) out.push(f); // the plain search only when the usual food is not there
  return out.slice(0, limit);
};

// nothing matched every word ("cake slice", "white chocolate cookie"): fewer words, but never without the thing that was eaten. That is the main
// noun: the last word of an English phrase ("cookie"), the word before "met"/"with"/"van" in "koek met witte chocolade". Words that only say how
// much (slice, bowl, plakje) are not searched for; the descriptive words furthest from the main noun go first ("white" before "chocolate").
// A food only counts when the main noun is in its name as a food, not as the first half of a compound ("boterham-" in "Worst boterham-").
const PORTIONISH = ['slice', 'piece', 'bit', 'bowl', 'cup', 'glass', 'handful', 'portion', 'small', 'medium', 'large', 'big', 'half', 'whole', 'plakje', 'stuk', 'stukje', 'schaaltje', 'kom', 'kopje', 'beker', 'glas', 'portie', 'klein', 'groot', 'halve', 'hele'];
// words for a kind of food or dish: when one is in the query, that is what was eaten, and the other words describe it or sit next to it
const FORMS = ['cookie', 'biscuit', 'cake', 'pie', 'tart', 'soup', 'stew', 'sandwich', 'wrap', 'burger', 'bar', 'shake', 'smoothie', 'latte', 'cappuccino', 'coffee', 'tea', 'juice', 'bread', 'muffin', 'brownie', 'croissant', 'pizza', 'salad', 'pasta', 'curry', 'roll', 'bun', 'sauce', 'dip', 'spread', 'yoghurt', 'yogurt', 'porridge', 'pancake', 'waffle', 'noodle', 'omelette', 'kebab', 'taco', 'burrito', 'sushi', 'dessert', 'snack', 'cracker', 'cereal', 'granola', 'drink', 'beer', 'wine',
  'milk', 'melk', 'koek', 'koekje', 'taart', 'soep', 'broodje', 'tosti', 'reep', 'sap', 'salade', 'saus', 'pannenkoek', 'wafel', 'vla', 'pap', 'ijs', 'drank', 'bier', 'wijn', 'frites', 'friet'];
// "almond milk", "oat drink": a plant-based version of a dairy food. The tables have none, and plain milk has other numbers, so it finds nothing
const SUBSTITUTE = ['oat', 'almond', 'soy', 'soya', 'coconut', 'plant', 'vegan', 'rice', 'haver', 'amandel', 'soja', 'kokos', 'plantaardig', 'plantaardige'];
const DAIRY = ['milk', 'drink', 'yoghurt', 'yogurt', 'cream', 'cheese', 'butter', 'melk', 'drank', 'kaas', 'boter', 'room', 'vla'];
const CONNECTORS = ['met', 'zonder', 'van', 'in', 'uit', 'op', 'with', 'without', 'from', 'on'];
// the words of a query without the little words and the portion words, and which of them is the food that was eaten
const mainWord = (q) => {
  const all = fold(q).split(/[^a-z0-9]+/).filter(Boolean);
  const core = all.filter((w) => !STOP.includes(singular(w)) && !PORTIONISH.includes(singular(w)));
  if (!core.length) return null;
  const cut = all.findIndex((w) => CONNECTORS.includes(w));
  const before = cut > 0 ? all.slice(0, cut).filter((w) => core.includes(w)) : [];
  const forms = core.filter((w) => FORMS.includes(singular(w)));
  const head = before.length ? before[before.length - 1] : cut === 0 ? core[0] : forms.length ? forms[forms.length - 1] : core[0]; // no kind-of-food word: the first word, a list starts with the main food
  return { all, core, head, hi: core.indexOf(head) };
};
// "almond milk", "oat drink": a plant-based version of a dairy food. The tables have none, and plain milk (or a chocolate with almonds) has other
// numbers: a food counts only when its name says the words together
const plantPhrase = (q) => { const m = mainWord(q); return m && DAIRY.includes(singular(m.head)) && m.core.some((w) => SUBSTITUTE.includes(singular(w))) ? m.core.join(' ') : null; };
const sayPhrase = (f, phrase) => { const n = fold(f.name + ' ' + (f.alt || '')); return n.includes(phrase) || n.includes(phrase.split(' ').reverse().join(' ')) || /haverdrank|amandeldrank|sojadrank|kokosdrank|rijstdrank|plantaardig/.test(n); };
const looser = (db, q, limit, type = '') => {
  const m = mainWord(q);
  if (!m || m.all.length < 2 || m.all.length > 6 || plantPhrase(q)) return null;
  const { all, core, head, hi } = m;
  const isFood = (f) => new RegExp('(?:^|[^a-z])[a-z]*' + head.replace(/[^a-z0-9]/g, '') + '[a-z]*(?![a-z-])').test(fold(f.name + ' ' + (f.alt || '')));
  for (let k = core.length - (core.length === all.filter((w) => !STOP.includes(singular(w))).length ? 1 : 0); k >= 1; k--) {
    const subs = [];
    const pick = (from, cur) => { if (cur.length === k) { subs.push(cur); return; } for (let i = from; i < core.length; i++) pick(i + 1, [...cur, i]); };
    pick(0, []);
    const near = (s) => s.reduce((n, i) => n + Math.abs(i - hi), 0);
    const out = [];
    let words = '';
    let kept = [];
    for (const sub of subs.filter((x) => x.includes(hi)).sort((x, y) => near(x) - near(y))) {
      const w = sub.map((i) => core[i]).join(' ');
      for (const f of searchOne(db, w, limit * 2, type)) if (isFood(f) && !out.includes(f)) { out.push(f); if (!words) { words = w; kept = sub; } }
      if (out.length) break;
    }
    if (out.length) return { foods: out.slice(0, limit), words, missing: core.filter((_, i) => !kept.includes(i)) };
  }
  return null;
};
// rough small, medium and large portions by kind of food, in grams (the same table the app falls back on)
const SIZES = {
  Meals: [200, 350, 500], Restaurant: [200, 350, 500], 'Fast food': [150, 250, 400], Soups: [200, 250, 350],
  Meat: [75, 100, 150], Fish: [75, 125, 175], 'Plant-based': [60, 90, 150], 'Cold cuts': [15, 30, 60],
  Vegetables: [110, 165, 220], Potatoes: [140, 210, 280], Legumes: [180, 240, 300], Fruit: [75, 125, 200],
  Bread: [35, 70, 105], Bakery: [20, 40, 80], Pastry: [20, 40, 80], Cereals: [30, 40, 60],
  Dairy: [100, 150, 250], Cheese: [20, 40, 60], Eggs: [50, 100, 150], 'Nuts and seeds': [15, 25, 50],
  Snacks: [25, 40, 100], Sweets: [15, 30, 60], 'Fats and oils': [5, 10, 20], Spreads: [10, 20, 40], Sauces: [15, 25, 50], Supplements: [15, 30, 60],
};
// which of RIVM's household measures is the everyday one: a normal slice or piece first, spoons and sips last (the app's ranking)
const measureScore = (m, type, g) => {
  const t = m.toLowerCase();
  if (/afval/.test(t) || (/^stuks/.test(t) && g < 20 && ['Vegetables', 'Potatoes'].includes(type))) return 2;
  if (/^(hoeveelheid|voor 1 toastje|voor 1 beschuit|scheutje|snufje|mespunt)/.test(t)) return 0;
  if (/^slok/.test(t)) return 1;
  if (/^(theelepel|dessert\/paplepel|dessertlepel)/.test(t)) return 2;
  if (/^(eetlepel|sauslepel)/.test(t)) return 3;
  if (/^(opscheplepel|groentelepel|aardappellepel)/.test(t)) return ['Vegetables', 'Potatoes', 'Legumes'].includes(type) ? 7 : 4;
  if (/^voor 1 snee\b/.test(t) && ['Spreads', 'Cheese', 'Cold cuts', 'Sweets', 'Fats and oils'].includes(type)) return 9;
  if (/^voor/.test(t)) return 3;
  if (/^stuks? (gemiddeld|middel|medium|\(m\)|gem)/.test(t) || /^stuks (medium|m) /.test(t)) return 12;
  if (/^stuks$/.test(t) || /^stuks (enkel|kippen)/.test(t)) return 11;
  if (/^glas$/.test(t)) return 10;
  if (/^snee$/.test(t)) return 11;
  if (/^(glas|beker\/mok|kopje|portie|schaaltje|soepbord|plakje)$/.test(t) || /^(glas|portie|plakje) /.test(t)) return 9;
  if (/^(broodje\/bolletje)$/.test(t)) return 10;
  if (/^stuks/.test(t)) return /klein|small|\(s\)|mini|kriel/.test(t) ? 6 : /groot|large|\(l\)|xl/.test(t) ? 5 : 8;
  if (/^snee/.test(t)) return /zonder korst|dun/.test(t) ? 6 : 7;
  return 5;
};
// household amounts people say that the RIVM table does not list for these foods: a bowl of cereal, a plate of pasta, a whole pizza, a beer; they come first
const EXTRA_PORTIONS = [
  [/\b(cornflake|ontbijtgranen|cereal|rice krispies)/, 'kom (bowl)', 40],
  [/^(muesli|granola)|krokante|crunchy muesli/, 'kom (bowl)', 60],
  [/^pap |porridge/, 'kom (bowl)', 250],
  [/(pasta|spaghetti|macaroni|noedels|noodles).*(gekookt|boiled|cooked)/, 'bord (plate)', 250],
  [/(rijst|rice).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/(couscous|quinoa|bulgur).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/^pizza\b/, 'hele pizza (whole)', 400],
  [/bolognese/, 'bord (plate)', 400],
  [/^(frites|friet)(?!.*(onbereid|diepvries))/, 'klein (small)', 110],
  [/^(frites|friet)(?!.*(onbereid|diepvries))/, 'middel (medium)', 175],
  [/^(frites|friet)(?!.*(onbereid|diepvries))/, 'groot (large)', 270],
  [/^(bier|beer)\b/, 'glas (glass)', 250],
  [/^(bier|beer)\b/, 'flesje (bottle)', 300],
];
const NOT_EXTRA = /reep|bar\b|saus|sauce|deeg|dough|crust|bodem/;
// foods that come in very different sizes, with the sizes people actually say (Dutch and English): "half a bag of chips" is the portion "zak (bag)" with count 0.5
// and "a large cookie" is the large bakery cookie, so nobody has to guess grams. The result says size_varies; RIVM's own measures stay in the list too.
const LADDERS = [
  { re: /\b(crisps|potato chips|tortilla chips|corn chips|vegetable chips)\b/, not: /frites|fries|prepared av/, sizes: [['handje (handful)', 25], ['klein zakje (small bag)', 40], ['zak (bag)', 175], ['grote zak (large bag)', 250]], note: 'A bag of crisps is 40 g (small), about 175 g (a bag) or 250 g (a large share bag).' },
  { re: /\bcookies?\b|\bkoekjes?\b/, not: /fortune|wafer|dough|dry mix|gingersnap|sandwich|animal|marie|biscuit/, sizes: [['klein koekje (small cookie)', 15], ['koekje (cookie)', 30], ['grote koek (large bakery cookie)', 75]], note: 'A cookie is 15 g (small), 30 g (a normal one) or 75 g (a large bakery cookie).' },
  { re: /^(chocolade (witte|melk|puur|bitter)|chocolate,|candies, (milk chocolate|dark|semisweet|white)|chocoladereep|candybar)/, sizes: [['klein reepje (small bar)', 25], ['reep (bar)', 45], ['grote reep (large bar)', 100], ['tablet (200 g)', 200]], note: 'A chocolate bar is 25 g (small), 45 g (a bar), 100 g (large) or a whole 200 g tablet.' },
  { re: /^(snoepmix|candy mix|candies, )/, not: /chocolate/, sizes: [['handje (handful)', 30], ['zakje (small bag)', 75], ['zak (bag)', 200]], note: 'A handful of sweets is 30 g, a small bag 75 g, a bag 200 g.' },
  { re: /^pizza\b/, sizes: [['punt (slice)', 70], ['hele pizza (whole)', 400]], note: 'A slice of pizza is about 70 g; a whole pizza 400 g.' },
  { re: /^(noten|nuts|pinda|peanuts|almonds|cashew|walnuts)/, not: /taart|cake|butter|ijs|ice cream/, sizes: [['handje (handful)', 30], ['schaaltje (small bowl)', 60]], note: 'A handful of nuts is 30 g.' },
];
// the amounts a food can be given in, best first: RIVM's household measures (grams per one), else rough sizes by kind of food
const portionsOf = (db, it) => {
  const rp = it.src === 'nevo' ? db.portie[it.ref] : null;
  const nm = fold(it.name + ' ' + (it.alt || ''));
  const extra = it.src === 'own' || NOT_EXTRA.test(nm) ? [] : EXTRA_PORTIONS.filter(([re]) => re.test(nm)).map(([, label, grams]) => ({ label, grams }));
  const ladder = it.src === 'own' ? null : LADDERS.find((l) => l.re.test(nm) && !(l.not && l.not.test(nm))) || null;
  const rungs = ladder ? ladder.sizes.map(([label, grams]) => ({ label, grams })) : [];
  const sizes = ladder ? ladder.note : '';
  if (rp && rp.length) {
    const ranked = rp.map((m, i) => [measureScore(String(m[0]), it.type, Number(m[1])), i, m]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    const rivm = ranked.map(([, , m]) => ({ label: String(m[0]), grams: Number(m[1]) })).filter((x) => x.grams > 0);
    return { source: 'RIVM household measures, grams for one', list: [...extra, ...rivm.slice(0, 2), ...rungs, ...rivm.slice(2)], extras: [...extra, ...rungs], sizes };
  }
  const s = SIZES[it.type] || [50, 100, 200];
  return { source: 'rough sizes for this kind of food', list: [...extra, ...rungs, ...['small', 'medium', 'large'].map((label, i) => ({ label, grams: s[i] }))], extras: [...extra, ...rungs], sizes };
};
// raw or cooked, for the foods where it changes the numbers a lot (rice 352 kcal raw, 146 cooked): the amount is the weight in that state
const STATE_GROUPS = ['Meat', 'Fish', 'Grains', 'Potatoes', 'Vegetables', 'Legumes', 'Eggs', 'Plant-based', 'Meals'];
const stateOf = (it) => {
  if (!STATE_GROUPS.includes(it.type)) return '';
  const n = fold(it.name + ' ' + (it.alt || ''));
  if (/\b(rauw|rauwe|onbereid|raw|uncooked|unprepared|dry)\b/.test(n)) return 'raw';
  if (/\b(gekookt|gebakken|gebraden|gegrild|gestoofd|bereid|boiled|cooked|baked|roasted|fried|grilled|steamed|stewed|prepared)\b/.test(n)) return 'cooked';
  return '';
};
  // ---- amounts said with the food: "200g kipfilet", "2 eggs", "half a bag of crisps", "a large cookie", "two handfuls of nuts"
  const COUNT_WORDS = { half: 0.5, halve: 0.5, een: 1, one: 1, a: 1, an: 1, two: 2, twee: 2, three: 3, drie: 3, four: 4, vier: 4, five: 5, vijf: 5, six: 6, zes: 6, couple: 2 };
  const SIZE_WORDS = { small: 'small', little: 'small', klein: 'small', kleine: 'small', medium: 'medium', middel: 'medium', middelgrote: 'medium', large: 'large', big: 'large', groot: 'large', grote: 'large' };
  const SIZE_RE = { small: /klein|small/, medium: /middel|medium|gemiddeld/, large: /groot|grote|large/ };
  // the unit words people say (singular, folded) and what the portion labels call them (Dutch and English)
  const UNIT_WORDS = {
    bag: /zak|bag/, zak: /zak|bag/, zakje: /zak|bag/, handful: /handje|handful|handvol/, handje: /handje|handful|handvol/, handvol: /handje|handful|handvol/,
    slice: /snee|plak|slice|punt|wedge/, snee: /snee|slice/, plak: /plak|slice/, plakje: /plak|slice/, piece: /stuk|piece/, stuk: /stuk|piece/, stukje: /stuk|piece/,
    bowl: /kom\b|schaal|bowl/, kom: /kom\b|schaal|bowl/, schaaltje: /schaal|bowl/, plate: /bord|plate/, bord: /bord|plate/, glass: /glas|glass/, glas: /glas|glass/,
    cup: /kopje|beker|cup|mug/, kopje: /kopje|beker|cup/, beker: /beker|mug|cup/, can: /blik|can\b/, blikje: /blik|can\b/, bottle: /fles|bottle/, flesje: /fles|bottle/,
    tablespoon: /eetlepel|tablespoon/, eetlepel: /eetlepel|tablespoon/, teaspoon: /theelepel|teaspoon/, theelepel: /theelepel|teaspoon/, spoon: /lepel|spoon/, lepel: /lepel|spoon/,
    bar: /reep|bar\b/, reep: /reep|bar\b/, portion: /portie|portion/, portie: /portie|portion/,
  };
  const FILLER = ['of', 'van'];
  // { rest: the food words, grams, count, size, unit } or null when no amount is said (or nothing is left to search)
  const parseAmount = (q) => {
    let t = fold(q).replace(/,/g, '.').replace(/\s+/g, ' ').trim();
    const am = {};
    // a weight or volume anywhere: "200g kipfilet", "kipfilet 150 g", "250 ml melk"
    const m = /(?:^|\s)(\d+(?:\.\d+)?)\s*(kg|g|gr|gram|grams|ml|cl|l)\b/.exec(t);
    if (m) { const n = Number(m[1]); am.grams = Math.round(n * ({ kg: 1000, cl: 10, l: 1000 }[m[2]] || 1) * 10) / 10; t = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length)).replace(/\s+/g, ' ').trim(); }
    const words = t.split(' ').filter(Boolean);
    let i = 0;
    for (; i < words.length - 1; i += 1) { // the food is the last word at least
      const w = words[i];
      if (am.grams == null && /^\d+(\.\d+)?$/.test(w) && am.count == null) am.count = Number(w);
      else if (am.grams == null && /^\d\/\d$/.test(w) && am.count == null) am.count = Number(w[0]) / Number(w[2]);
      else if (am.grams == null && COUNT_WORDS[w] != null && (am.count == null || (w === 'a' && am.count === 0.5))) { if (!(w === 'a' && am.count != null)) am.count = COUNT_WORDS[w]; }
      else if (SIZE_WORDS[w] && !am.size) am.size = SIZE_WORDS[w];
      else if (UNIT_WORDS[singular(w)] && !am.unit && am.grams == null) am.unit = singular(w);
      else if (FILLER.includes(w) && i > 0) continue;
      else break;
    }
    am.rest = words.slice(i).join(' ');
    if (!am.rest) return null;
    if (am.grams == null && am.count == null && !am.size && !am.unit) return null;
    // "a" alone is only a count when something follows it as an amount word ("a large cookie", "a bag of crisps"): "a" before a plain food is one
    return am;
  };
  const englishPart = (label) => { const m = /\(([^)\d]*)\)\s*$/.exec(label); return m ? m[1] : label; };
  // the grams for what was said: a weight as given, or a count of the portion the unit and size name, or of the everyday portion
  const amountFor = (db, it, am) => {
    if (!am) return null;
    if (am.grams != null) return { g: am.grams, label: '' };
    const list = portionsOf(db, it).list.filter((x) => x.grams > 0);
    const test = (x, re) => re.test(fold(x.label));
    let pool = list;
    if (am.unit) pool = pool.filter((x) => test(x, UNIT_WORDS[am.unit]));
    if (am.size) {
      const sized = pool.filter((x) => test(x, SIZE_RE[am.size]));
      if (sized.length || am.unit) pool = sized;
      else pool = list.filter((x) => test(x, SIZE_RE[am.size]));
      if (!pool.length && !am.unit) pool = [];
    } else if (am.unit) {
      const plain = pool.filter((x) => !/klein|small|groot|grote|large|middel|medium/.test(fold(x.label)));
      if (plain.length) pool = plain;
    }
    const hit = pool[0] || (!am.unit && !am.size ? list[0] : null);
    if (!hit) return null;
    const n = am.count != null ? am.count : 1;
    return { g: Math.round(hit.grams * n * 10) / 10, label: (n === 1 ? '' : n === 0.5 ? 'half ' : n + ' × ') + englishPart(hit.label), count: n, portion: hit.label };
  };
  // one search for a typed phrase: the amount words are set aside, a plant version of a dairy food is said to be missing, and when no food has every word the closest ones come with the words left out
  const search = (db, q, opts) => {
    const o = opts || {};
    const limit = o.limit || 8;
    const am = parseAmount(q);
    const text = am ? am.rest : q;
    let foods = searchFoods(db, text, limit, o.type || '');
    const plant = plantPhrase(text);
    if (plant) foods = foods.filter((f) => sayPhrase(f, plant));
    // "a large cookie", "half a bag of crisps": the foods that have that size or unit come first (a cookie that comes in sizes before a fortune cookie)
    if (am && (am.size || am.unit) && foods.length > 1) {
      const real = (f) => { const x = amountFor(db, f, am); return !!x && !/^(small|medium|large)$/.test(x.portion); };
      foods = foods.filter(real).concat(foods.filter((f) => !real(f)));
    }
    let missing = [], words = '';
    if (!foods.length && !plant) { const l = looser(db, text, limit, o.type || ''); if (l) { foods = l.foods; missing = l.missing; words = l.words; } }
    return { foods: foods, missing: missing, words: words, plant: plant, amount: am, text: text };
  };

  var api = { fold: fold, singular: singular, wordsOf: wordsOf, isDrink: isDrink, searchOne: searchOne, searchFoods: searchFoods, aliasFor: aliasFor, mainWord: mainWord, plantPhrase: plantPhrase, sayPhrase: sayPhrase, looser: looser, search: search, parseAmount: parseAmount, amountFor: amountFor, englishPart: englishPart, portionsOf: portionsOf, stateOf: stateOf, measureScore: measureScore, SIZES: SIZES, STOP: STOP, ALIASES: ALIASES, LADDERS: LADDERS };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.YC_FOODSEARCH = api;
})(typeof window !== 'undefined' ? window : this);
