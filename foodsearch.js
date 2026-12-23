// Food search: one matching, ranking and portion logic for the app and the connector. Pure: no page, no storage, no network.
// The app loads it as window.YC_FOODSEARCH; the connector carries a copy (supabase/functions/mcp/index.ts, between the FOODSEARCH markers),
// kept the same by tools/sync_plancheck.py and tests/foodsearch.test.mjs.
// A food is { src, ref, name, alt, type, w, w2, wsyn, unit, kcal, p, c, f } (w, w2, wsyn: folded singular words of the name, the English name and the synonyms);
// a table food can also carry loc, w3, wsyn3 and l3 (set by localize below, in the app and the connector): its name, the words of its name and its search words
// in the person's language (German, French, Spanish, Italian), for the Dutch foods from foods-names-<lang>.json and for the US foods from their translated parts;
// a db is { items: [food], byKey, portie: { ref: [[measure, grams], ...] }, l3 }.
(function (root) {
  'use strict';
const fold = (t) => String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ß/g, 'ss').replace(/[œŒ]/g, 'oe').replace(/[æÆ]/g, 'ae').toLowerCase();
const singular = (w) => (w.length > 4 && /(oes|ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w);
const wordsOf = (t) => fold(t).split(/[^a-z0-9]+/).filter(Boolean).map(singular);
// what counts as a drink, counted in millilitres (the same words as the app)
const DRINK_RE = /^(melk|milk|karnemelk|drank|drink|juice|sap|smoothie|shake|koffie|coffee|thee|tea)\b/; // the first word of the name: "Melk volle" is a drink, "Tarwebrood wit melk" is bread
const NOT_DRINK_RE = /poeder|powder|gecondenseerd|condensed|ijs|ice cream|pudding|vla|cake|koek|bar\b|reep/;
const isDrink = (it) => !/poeder|powder/.test(fold(it.name + ' ' + (it.alt || ''))) && (it.unit === 'ml' || it.type === 'Drinks' || it.type === 'Alcohol' || ((DRINK_RE.test(fold(it.name)) || DRINK_RE.test(fold(it.alt || ''))) && !NOT_DRINK_RE.test(fold(it.name + ' ' + (it.alt || '')))));

// names in the person's language (foods-names-<lang>.json: { lang, names: { NEVO ref: [name, search words] }, useg: { US name part: translation } }).
// A US name is a comma list ("Beef, brisket, raw"): each part is translated on its own (the English part where there is none) and joined again.
// a part is translated once, so its capital is wherever it first stood: the name starts with a capital, and in French, Spanish and Italian a later part
// starts small ("Salami, cuit, dinde") unless its first word is a brand or a short form in capitals (German nouns keep theirs)
const usdaName = (name, useg, lang) => {
  let any = false;
  const parts = String(name).split(',').map((p) => p.trim()).filter(Boolean).map((p) => { const t = useg[p.toLowerCase()]; if (typeof t === 'string' && t.trim()) { any = true; return t.trim(); } return p; });
  if (!any) return '';
  const small = lang === 'fr' || lang === 'es' || lang === 'it';
  return parts.map((p, i) => (i === 0 ? p.charAt(0).toUpperCase() + p.slice(1) : small && !/^\p{Lu}[\p{Lu}\d'&.-]+\b/u.test(p) ? p.charAt(0).toLowerCase() + p.slice(1) : p)).join(', ');
};
// sets loc (the name to show), w3 and wsyn3 (its words and search words) and l3 (the language) on a table food that has a name in that language
const localize = (it, doc) => {
  if (!doc || !doc.lang || !it) return it;
  let l = null;
  if (it.src === 'nevo' && doc.names) l = doc.names[it.ref];
  else if (it.src === 'usda' && doc.useg) { const n = usdaName(it.name, doc.useg, doc.lang); if (n) l = [n, '']; }
  if (!l || !l[0]) return it;
  it.loc = l[0];
  it.w3 = wordsOf(String(l[0]).replace(/(\p{L})-(\p{L})/gu, '$1$2'));
  it.wsyn3 = wordsOf(l[1] || '');
  it.l3 = doc.lang;
  return it;
};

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
const NOT = ['non', 'niet', 'nicht', 'no', 'not', 'sin', 'senza'];
// "of": "Beurre de cacao", "Huile d'olive", "Burro di arachidi", "Mantequilla de cacahuete"
const OF = ['de', 'd', 'du', 'des', 'di', 'del', 'della', 'dello', 'dei', 'degli', 'delle'];
// the words of a name as written (lower case, accents kept)
const rawWords = (t) => String(t).normalize('NFC').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);
// the first words of the Dutch table's names in the person's language: the foods that exist on their own ("Cacao en poudre", "Cacahuètes"); not the US names, whose
// long lists ("Blé, dur") would make "Pain de blé" a bread named after another food
const HEADS = typeof WeakMap === 'function' ? new WeakMap() : null;
const headsOf = (db) => {
  let h = HEADS ? HEADS.get(db.items) : null;
  if (!h) { h = new Set(); for (const it of db.items) if (it.src === 'nevo' && it.w3 && it.w3[0]) h.add(it.w3[0]); if (HEADS) HEADS.set(db.items, h); }
  return h;
};
// the first halves of compounds in a NEVO name: "Boter chocolade-" has "chocolade"
const modsOf = (it) => (it.mods || (it.mods = fold(it.name).split(/\s+/).slice(1).filter((w) => /[a-z]-$/.test(w)).map((w) => singular(w.replace(/[^a-z0-9]/g, '')))));
const VARIANT = ['zoete', 'sweet', 'zetmeel', 'starch', 'meel', 'flour', 'sap', 'juice', 'poeder', 'powder',
  'suss', 'starke', 'mehl', 'saft', 'pulver', 'douce', 'fecule', 'farine', 'poudre', 'dulce', 'boniato', 'almidon', 'harina', 'zumo', 'jugo', 'polvo', 'dolce', 'amido', 'farina', 'succo', 'polvere'];
const searchOne = (db, q, limit, type = '') => {
  const typed = wordsOf(q);
  const content = typed.filter((t) => !STOP.includes(t));
  const toks = content.length ? content : typed; // "coffee with milk": the little words are not searched for
  if (!toks.length) return [];
  const starts = (ws, t) => ws.some((w) => w.startsWith(t) || (SAME[t] || []).some((x) => w.startsWith(x)));
  const inside = (ws, t) => ws.some((w) => w.startsWith(t) || (w.length > t.length && w.endsWith(t)) || (SAME[t] || []).some((x) => w.startsWith(x))); // or the end of a Dutch compound: "brood" in "tarwebrood"
  const tk = fold(type);
  // words typed with accents ("pâtes", not "pâté"): a name that has them the same way comes first
  const accented = rawWords(q).filter((t) => /[̀-ͯ]/.test(t.normalize('NFD')));
  const hits = [];
  for (const it of db.items) {
    if (tk && (it.tf || fold(it.type)) !== tk) continue;
    let ws = null;
    let penalty = 0;
    let viaSyn = false;
    let local = false;
    const w3 = it.w3 && it.w3.length ? it.w3 : null;
    // the name in the person's language comes first: "poulet", "Hähnchen", and the end of a German compound ("brot" in "Weißbrot").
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
    // (the English name of a US food is its own name)
    if (!local && w3 && (ws !== (it.src === 'usda' ? it.w : it.w2) || !toks.every((t) => ws.includes(t)))) penalty += 12;
    let sc;
    if (local) {
      // A US name in the person's language is its English parts translated one by one, head first ("Poulet, ground, raw"): it comes after the
      // Dutch table's own names ("Filet de poulet cru"), as the US foods come after the Dutch ones in English.
      // French, Spanish and Italian name the food first and add to it after a little word: "Poulet cru" is chicken, "Graisse de poulet" is fat,
      // "Riz au lait" is a pudding. The first real word counts most; a word only found after it counts less; words after "de", "au", "con" that
      // were not typed make it a dish
      const real = ws.filter((w) => !STOP.includes(w));
      const first = real[0] || '';
      const hit = (w) => toks.some((t) => w.startsWith(t) || (w.length > t.length && w.endsWith(t)));
      sc = (exactSyn ? exactSyn : first.startsWith(toks[0]) ? 20 : first.length > toks[0].length && first.endsWith(toks[0]) ? (it.l3 === 'de' ? 20 : 16) : real.some((w) => toks.includes(w)) ? 14 : real.some(hit) ? 10 : 0) + (first === toks[0] ? 5 : 0) - Math.min(12, exactSyn ? w3.filter((w) => !STOP.includes(w)).length : real.length) + (it.src === 'usda' ? -17 : 3) - penalty;
      const li = ws.findIndex((w, i) => i > 0 && LINK.includes(w));
      if (li > 0 && ws.slice(li + 1).some((w) => !STOP.includes(w) && !hit(w))) sc -= 3; // a little: "con pelle" (with skin) is not a dish
      // the food named after another food ("Beurre de cacao", "Burro di arachidi", "Pâté de foie") is a kind of it: the plain one ("Beurre salé") first
      const fi = ws.indexOf(first);
      // (when that other food is a food of its own in the tables: "Pain de blé" is bread, there is no food called "blé")
      if (fi >= 0 && hit(first) && OF.includes(ws[fi + 1])) { const next = ws.slice(fi + 2).find((w) => !STOP.includes(w)); if (next && !hit(next) && headsOf(db).has(next)) sc -= 4; }
    } else sc = (ws[0] ? (ws[0].startsWith(toks[0]) ? 20 : ws[0].length > toks[0].length && ws[0].endsWith(toks[0]) ? 16 : 0) : 0) + (ws[0] === toks[0] ? 5 : 0) - Math.min(12, ws.length) + (it.src === 'nevo' ? 3 : 0) - penalty;
    for (const t of toks) if (ws.includes(t)) sc += 3;
    for (const t of toks) if (ws.includes(t + 'je') || ws.includes(t + 'jes')) sc -= 8; // "broodje" is not "brood"
    for (const w of PROCESSED) if (ws.includes(w) && !toks.includes(w)) sc -= 3;
    if (it.src === 'usda' && /\b[A-Z]{3,}\b/.test(it.name)) sc -= 4;
    if (ws.includes('whole') && !toks.includes('whole')) sc += 2;
    // the food that was typed comes first, in its plain form
    const said = (w) => toks.some((t) => w === t || w.startsWith(t) || (t.length >= 4 && w.endsWith(t)) || (SAME[t] || []).some((x) => w.startsWith(x)));
    if (toks.length > 1 && it.src === 'usda' && ws[0] && !said(ws[0])) sc -= 6; // "brown rice cooked" is rice, not a pork sausage with rice
    for (const w of PREPARED) if (ws.includes(w) && !NOT.includes(ws[ws.indexOf(w) - 1]) && !toks.some((t) => t === w || (SAME[t] || []).includes(w))) sc -= 8; // "non cuites" is raw
    for (const w of VARIANT) if ((ws.includes(w) || (w.length >= 5 && ws.some((x) => x.endsWith(w))) || (it.l3 === 'de' && w === 'suss' && ws.some((x) => x.startsWith(w)))) && !toks.includes(w)) sc -= 10; // also inside a compound (aardappelzetmeel, Süßkartoffel)
    // NEVO writes a compound as "Boter chocolade-" (chocoladeboter, cocoa butter) and "Boter kruiden-" (herb butter): a kind of the food, after the plain one
    if (it.src === 'nevo' && modsOf(it).some((m) => !toks.some((t) => m.startsWith(t) || t.startsWith(m)))) sc -= 2;
    if (accented.length) {
      const names = rawWords([it.loc, it.name, it.alt].filter(Boolean).join(' '));
      const bare = (w) => w.replace(/s$/, '');
      for (const t of accented) sc += names.some((w) => w.startsWith(t)) ? 6 : names.some((w) => bare(w).startsWith(bare(t))) ? 3 : 0;
    }
    hits.push([sc, it, viaSyn]);
  }
  // with three or more real name matches the synonym ones are only noise
  const real = hits.filter((h) => !h[2]);
  return (real.length >= 3 ? real : hits).sort((a, b) => b[0] - a[0]).slice(0, limit).map((h) => h[1]);
};

// what people type (in English, loosely, or in German, French, Spanish or Italian, for a gym and food log) for foods the tables name in Dutch:
// the first search below is the food they most likely mean. Both copies carry this list.
const ALIASES = [
  [['bread', 'brood', 'brot', 'pain', 'pane'], ['tarwebrood'], true],
  [['wholegrain bread', 'whole grain bread', 'wholemeal bread', 'whole wheat bread', 'wholewheat bread', 'volkoren brood', 'volkorenbrood', 'vollkornbrot', 'pain complet', 'pan integral', 'pane integrale'], ['tarwebrood volkoren']],
  [['brown bread', 'bruin brood', 'bruinbrood'], ['tarwebrood bruin']],
  [['white bread', 'wit brood', 'witbrood', 'weissbrot', 'toastbrot', 'pain blanc', 'pan blanco', 'pane bianco'], ['tarwebrood wit']],
  [['multigrain bread', 'multi grain bread', 'meergranen brood', 'mehrkornbrot'], ['meergranenbrood']],
  [['rye bread', 'rogge brood', 'roggenbrot', 'pain de seigle'], ['roggebrood']],
  [['cheese', 'kaas', 'gouda', 'gouda cheese', 'kase', 'fromage', 'queso', 'formaggio'], ['kaas goudse 48+'], true],
  [['cottage cheese', 'cottage', 'huttenkase', 'fromage cottage', 'requeson', 'fiocchi di latte'], ['kaas huttenkase']],
  [['quark', 'kwark', 'magerquark', 'fromage blanc'], ['kwark magere', 'kwark halfvolle'], true],
  [['yoghurt', 'yogurt', 'joghurt', 'naturjoghurt', 'yaourt', 'yaourt nature', 'yogur', 'yogur natural', 'yogurt bianco'], ['yoghurt volle', 'yoghurt halfvolle', 'yoghurt magere'], true],
  [['greek yoghurt', 'greek yogurt', 'griekse yoghurt', 'griechischer joghurt', 'yaourt grec', 'yogur griego', 'yogurt greco'], ['yoghurt griekse']],
  [['cherry tomato', 'cherry tomatoes', 'tomato cherry'], ['tomaat kers']],
  [['passata', 'tomato passata', 'sieved tomato'], ['tomaat gezeefd']],
  [['orange juice', 'jus d orange', 'jus', 'orangensaft', 'zumo de naranja', 'jugo de naranja', 'succo d arancia', 'spremuta'], ['sap sinaasappel']],
  [['apple juice', 'apfelsaft', 'jus de pomme', 'zumo de manzana', 'succo di mela'], ['sap appel']],
  [['red wine', 'rotwein', 'vin rouge', 'vino tinto', 'vino rosso'], ['wijn rode']],
  [['white wine', 'weisswein', 'vin blanc', 'vino blanco', 'vino bianco'], ['wijn witte droge']],
  [['wine', 'wein', 'vin', 'vino'], ['wijn'], true],
  [['beer', 'pils', 'pilsner', 'lager', 'bier', 'biere', 'cerveza', 'birra'], ['bier pils']],
  [['cola', 'coca cola', 'coke', 'pepsi', 'soda', 'soft drink', 'fizzy drink'], ['frisdrank m suiker m cafeine']],
  [['diet coke', 'cola zero', 'coke zero', 'cola light'], ['frisdrank light m cafeine']],
  [['wasser', 'eau', 'agua', 'acqua'], ['water gem']],
  [['fries', 'french fries', 'friet', 'frietjes', 'patat', 'frites', 'pommes', 'pommes frites', 'patatine fritte'], ['frites bereid gem']],
  [['patatas fritas', 'papas fritas'], ['frites bereid gem', 'chips gem']],
  [['kartoffelchips', 'patatine', 'patatine in busta', 'patatas de bolsa', 'patatas chips'], ['chips gem']],
  [['keks', 'kekse', 'galleta', 'biscotto', 'biscotti'], ['cookie'], true],
  [['spaghetti bolognese', 'spaghetti bolognaise', 'spag bol', 'pasta bolognese', 'spaghetti alla bolognese', 'spaghetti a la bolognaise', 'espaguetis a la bolonesa', 'espaguetis bolonesa'], ['spaghetti bolognese', 'pasta witte gem gekookt', 'saus bolognese', 'gehakt runder rul gebakken']],
  [['pasta', 'spaghetti', 'penne', 'macaroni', 'fusilli', 'nudeln'], ['pasta witte gem gekookt']],
  [['rice', 'white rice', 'rijst', 'reis', 'riz', 'arroz', 'riso'], ['rijst witte gekookt']],
  [['brown rice', 'vollkornreis', 'naturreis', 'riz complet', 'arroz integral', 'riso integrale'], ['rijst zilvervlies gekookt']],
  [['oatmeal', 'porridge', 'havermout pap', 'havermoutpap', 'haferbrei', 'bouillie d avoine', 'gachas de avena', 'porridge d avena'], ['pap havermout bereid']],
  [['oats', 'rolled oats', 'oat flakes', 'havermout', 'haver', 'haferflocken', 'hafer', 'flocons d avoine', 'avoine', 'avena', 'copos de avena', 'fiocchi d avena'], ['vlokken haver']],
  [['granola', 'musli'], ['muesli krokante noten']],
  [['mayo', 'mayonnaise'], ['mayonaise']],
  [['chicken breast', 'chicken fillet', 'kipfilet', 'kippenborst', 'hahnchenbrust', 'hahnchenbrustfilet', 'huhnerbrust', 'blanc de poulet', 'filet de poulet', 'escalope de poulet', 'pechuga de pollo', 'pechuga', 'petto di pollo'], ['kipfilet bereid', 'kipfilet rauw']],
  [['minced beef', 'ground beef', 'mince', 'beef mince', 'rundergehakt', 'hackfleisch', 'rinderhack', 'viande hachee', 'steak hache', 'boeuf hache', 'carne picada', 'carne molida', 'carne macinata', 'macinato'], ['gehakt runder rauw', 'gehakt runder rul gebakken']],
  [['steak', 'beef steak', 'biefstuk', 'rumpsteak', 'bifteck', 'filete de ternera', 'bistecca'], ['runderbiefstuk rauw', 'runderbiefstuk bereid']],
  [['tuna', 'thunfisch', 'thon', 'atun', 'tonno'], ['tonijn in water blik', 'tonijn in olie blik'], true],
  [['coffee', 'koffie', 'kaffee', 'cafe', 'caffe'], ['koffie bereid']],
  [['cappuccino'], ['koffie cappuccino vers']],
  [['latte', 'caffe latte', 'cafe latte', 'latte macchiato'], ['koffie latte macchiato']],
  [['milk', 'melk', 'milch', 'lait', 'leche'], ['melk halfvolle', 'melk volle'], true],
  [['semi skimmed milk', 'semi-skimmed milk', 'halfvolle melk', 'fettarme milch', 'lait demi ecreme', 'leche semidesnatada', 'latte parzialmente scremato'], ['melk halfvolle']],
  [['whole milk', 'full fat milk', 'volle melk', 'vollmilch', 'lait entier', 'leche entera', 'latte intero'], ['melk volle']],
  [['skimmed milk', 'skim milk', 'magere melk', 'magermilch', 'lait ecreme', 'leche desnatada', 'latte scremato'], ['melk magere']],
  [['egg', 'eggs', 'ei', 'eieren', 'eier', 'oeuf', 'huevo', 'uovo', 'uova'], ['ei kippen gekookt gem', 'ei kippen gebakken', 'ei kippen rauw gem'], true],
  [['boiled egg', 'boiled eggs', 'gekookt ei', 'gekochtes ei', 'oeuf dur', 'huevo duro', 'huevo cocido', 'uovo sodo'], ['ei kippen gekookt gem']],
  [['fried egg', 'fried eggs', 'gebakken ei', 'spiegelei', 'oeuf au plat', 'huevo frito', 'uovo fritto'], ['ei kippen gebakken']],
  [['scrambled eggs', 'scrambled egg', 'roerei', 'ruhrei', 'oeufs brouilles', 'huevos revueltos', 'uova strapazzate', 'omelette', 'omelet', 'omelett', 'tortilla francesa', 'frittata'], ['omelet roerei']],
  [['pancake', 'pancakes', 'dutch pancake', 'dutch pancakes', 'pannenkoek', 'pfannkuchen', 'crepe', 'panqueque'], ['pannenkoek huishoudelijk bereid m margarine']],
  [['dark chocolate', 'pure chocolade', 'zartbitterschokolade', 'chocolat noir', 'chocolate negro', 'cioccolato fondente'], ['chocolade puur']],
  [['peanut butter', 'pb', 'pindakaas', 'erdnussbutter', 'erdnussmus', 'beurre de cacahuete', 'beurre de cacahouete', 'beurre d arachide', 'crema de cacahuete', 'mantequilla de cacahuete', 'mantequilla de mani', 'burro di arachidi', 'crema di arachidi'], ['pindakaas']],
  [['peanuts', 'pinda', 'erdnusse', 'cacahuetes', 'cacahouetes', 'mani', 'arachidi'], ['pinda ongezouten', 'pinda gezouten']],
  [['almonds', 'mandeln', 'amandes', 'almendras', 'mandorle'], ['noten amandelen']],
  [['nuts', 'mixed nuts', 'nusse', 'noix', 'nueces', 'noci'], ['noten gemengd ongezouten', 'noten gemengd gezouten']],
  [['potato', 'potatoes', 'kartoffel', 'kartoffeln', 'pomme de terre', 'patata', 'patate'], ['aardappelen']],
  [['sweet potato', 'zoete aardappel', 'bataat', 'susskartoffel', 'patate douce', 'batata', 'boniato', 'patata dolce'], ['aardappel zoete rauw', 'aardappel zoete gekookt']],
  [['banane', 'platano'], ['banaan']],
  [['apfel', 'manzana', 'mela'], ['appel m schil']],
  [['spinat', 'epinard', 'espinaca', 'spinaci'], ['spinazie']],
  [['karotte', 'mohre', 'mohren', 'carotte', 'zanahoria', 'carota'], ['wortel']],
  [['brokkoli', 'brocoli'], ['broccoli']],
  [['hummus', 'houmous', 'humus', 'hoemoes'], ['hummus naturel']],
  [['honig', 'miel', 'miele'], ['honing']],
  [['olive oil', 'olijfolie', 'olivenol', 'huile d olive', 'aceite de oliva', 'olio d oliva', 'olio di oliva', 'olio extravergine'], ['olie olijf']],
  [['rice cake', 'rice cakes', 'rijstwafel', 'reiswaffel', 'galette de riz', 'tortita de arroz', 'galletta di riso'], ['wafel rijst naturel']],
  [['whole wheat pita', 'wholegrain pita', 'volkoren pita', 'whole grain pita'], ['bread pita whole wheat']],
  [['salmon', 'baked salmon', 'salmon fillet', 'zalm', 'zalmfilet', 'zalm gebakken', 'lachs', 'lachsfilet', 'saumon', 'salmone'], ['salmon atlantic farmed cooked dry heat', 'zalm kweek']],
  [['protein shake', 'protein powder', 'whey', 'whey protein', 'whey protein powder', 'eiwitpoeder', 'eiwit shake', 'proteine shake', 'proteine poeder', 'proteinshake', 'eiweissshake', 'proteinpulver', 'eiweisspulver', 'shake proteine', 'proteine en poudre', 'batido de proteinas', 'proteina en polvo', 'proteine in polvere'], ['protein powder whey based']],
  [['toast', 'toasted bread', 'geroosterd brood', 'roosterbrood'], ['tarwebrood wit', 'tarwebrood bruin']],
  [['sushi', 'maki', 'sushi roll', 'sushi salmon', 'sushi tuna', 'sushi tonijn'], ['sushi m zalm en komkommer']],
  [['tomato soup', 'tomatensoep', 'soep tomaat'], ['soup tomato canned prepared equal volume water', 'soup tomato canned prepared equal volume milk']],
  [['tomato cream soup', 'cream of tomato soup', 'tomatensoep room'], ['soup tomato canned prepared equal volume milk', 'soup tomato bisque canned prepared']],
  [['tuna sandwich', 'tonijn sandwich', 'broodje tonijn', 'tuna salad', 'tonijnsalade'], ['tonijnsalade', 'tonijn in water blik']],
];
const aliasFor = (q) => { const k = wordsOf(q).join(' '); const hit = ALIASES.find(([keys]) => keys.some((x) => wordsOf(x).join(' ') === k)); return hit ? { to: hit[1], more: hit[2] === true } : null; };
// a loose word looks for the food people most likely mean; the plain search follows only for the general words (cheese, bread, milk) or when that finds nothing
const searchPlain = (db, q, limit, type = '') => {
  const al = aliasFor(q);
  if (!al) return searchOne(db, q, limit, type);
  const out = [];
  // with names in the person's language a word that is found there means what it means there ("latte" is milk in Italian, not the coffee): their own search first
  if (db.l3) { const own = searchOne(db, q, limit, type); const toks = wordsOf(q).filter((t) => !STOP.includes(t)); if (own[0] && own[0].w3 && toks.length && toks.every((t) => own[0].w3.concat(own[0].wsyn3 || []).some((w) => w.startsWith(t) || w.endsWith(t)))) own.forEach((f) => out.push(f)); }
  for (const query of al.to) for (const f of searchOne(db, query, limit, type)) if (!out.includes(f)) out.push(f);
  if (al.more || !out.length) for (const f of searchOne(db, q, limit, type)) if (!out.includes(f)) out.push(f); // the plain search only when the usual food is not there
  return out.slice(0, limit);
};

// ---- typing mistakes: a word of 5 letters or more that starts no word of any name ("chiken", "yoghrt") is read as the closest word that does,
// one letter off (two from 8 letters on). Only when nothing was found as typed, so it never pushes a real match down; the result says which words were read.
const VOCAB = typeof WeakMap === 'function' ? new WeakMap() : null;
const vocabOf = (db) => {
  let v = VOCAB ? VOCAB.get(db.items) : null;
  if (v) return v;
  const count = new Map();
  for (const it of db.items) for (const ws of [it.w, it.w2, it.wsyn, it.w3, it.wsyn3]) if (ws) for (const w of ws) if (w.length >= 3 && !/\d/.test(w)) count.set(w, (count.get(w) || 0) + 1);
  for (const [keys] of ALIASES) for (const k of keys) for (const w of wordsOf(k)) if (w.length >= 3 && !count.has(w)) count.set(w, 1);
  v = { count, words: [...count.keys()] };
  if (VOCAB) VOCAB.set(db.items, v);
  return v;
};
// edit distance with a swap of two letters as one step, stopping early past max
const editDistance = (a, b, max) => {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let p2 = null, p = [];
  for (let j = 0; j <= b.length; j += 1) p.push(j);
  for (let i = 1; i <= a.length; i += 1) {
    const c = [i];
    let low = i;
    for (let j = 1; j <= b.length; j += 1) {
      let v = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (p2 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, p2[j - 2] + 1);
      c.push(v);
      if (v < low) low = v;
    }
    if (low > max) return max + 1;
    p2 = p; p = c;
  }
  return p[b.length];
};
// the closest words for each typed word that matches nothing: { toks, bad: [[index, [replacement, ...]]] } or null
const spellOptions = (db, q) => {
  const toks = wordsOf(q);
  const v = vocabOf(db);
  const known = (t) => v.words.some((w) => w.startsWith(t) || (w.length > t.length && w.endsWith(t))) || (SAME[t] || []).some((x) => v.words.some((w) => w.startsWith(x)));
  const bad = [];
  toks.forEach((t, i) => {
    if (t.length < 5 || STOP.includes(t) || /\d/.test(t) || known(t)) return;
    const max = t.length >= 8 ? 2 : 1;
    const best = new Map(); // replacement -> [distance, how many foods have it]
    const add = (w, d, n) => { const o = best.get(w); if (!o || d < o[0] || (d === o[0] && n > o[1])) best.set(w, [d, n]); };
    for (const [w, n] of v.count) {
      if (Math.abs(w.length - t.length) <= max) { const d = editDistance(t, w, max); if (d <= max) add(w, d, n); }
      // the start of a longer word, typed wrong ("chikc" for "chicken"): a little behind a whole word
      if (w.length > t.length) { const p = w.slice(0, t.length); if (p !== t) { const d = editDistance(t, p, max); if (d <= max) add(p, d + 0.5, n); } }
    }
    const list = [...best].sort((a, b) => a[1][0] - b[1][0] || b[1][1] - a[1][1]).slice(0, 3).map(([w]) => w);
    if (list.length) bad.push([i, list]);
  });
  return bad.length ? { toks, bad } : null;
};
const searchFoods = (db, q, limit, type = '') => {
  const out = searchPlain(db, q, limit, type);
  // "half and half" is a food (cream): it comes before what only has "half" in its name
  const words = plainWords(q).split(' ');
  const called = calledSo(db, ARTICLES[words[0]] ? words.slice(1) : words).filter((f) => !type || fold(f.type) === fold(type));
  if (called.length) return out.filter((f) => called.includes(f)).concat(called.filter((f) => !out.includes(f)).sort((a, b) => a.name.length - b.name.length), out.filter((f) => !called.includes(f))).slice(0, limit);
  if (out.length) return out;
  const o = spellOptions(db, q);
  if (!o) return out;
  // the closest word for every typed word first, then the second and third closest for one word at a time
  const tries = [o.bad.map(([i, l]) => [i, l[0]])];
  o.bad.forEach(([, l], k) => l.slice(1).forEach((w) => tries.push(o.bad.map(([j, m], kk) => [j, kk === k ? w : m[0]]))));
  for (const t of tries) {
    const toks = o.toks.slice();
    t.forEach(([i, w]) => { toks[i] = w; });
    const fixedQ = toks.join(' ');
    const r = searchPlain(db, fixedQ, limit, type);
    if (r.length) { r.fixed = { q: fixedQ, words: t.map(([i, w]) => [o.toks[i], w]) }; return r; }
  }
  return out;
};

// nothing matched every word ("cake slice", "white chocolate cookie"): fewer words, but never without the thing that was eaten. That is the main
// noun: the last word of an English phrase ("cookie"), the word before "met"/"with"/"van" in "koek met witte chocolade". Words that only say how
// much (slice, bowl, plakje) are not searched for; the descriptive words furthest from the main noun go first ("white" before "chocolate").
// A food only counts when the main noun is in its name as a food, not as the first half of a compound ("boterham-" in "Worst boterham-").
const PORTIONISH = ['slice', 'piece', 'bit', 'bowl', 'cup', 'glass', 'handful', 'portion', 'small', 'medium', 'large', 'big', 'half', 'whole', 'plakje', 'stuk', 'stukje', 'schaaltje', 'kom', 'kopje', 'beker', 'glas', 'portie', 'klein', 'groot', 'halve', 'hele'];
// words for a kind of food or dish: when one is in the query, that is what was eaten, and the other words describe it or sit next to it
const FORMS = ['cookie', 'biscuit', 'cake', 'pie', 'tart', 'soup', 'stew', 'sandwich', 'wrap', 'burger', 'bar', 'shake', 'smoothie', 'latte', 'cappuccino', 'coffee', 'tea', 'juice', 'bread', 'muffin', 'brownie', 'croissant', 'pizza', 'salad', 'pasta', 'curry', 'roll', 'bun', 'sauce', 'dip', 'spread', 'yoghurt', 'yogurt', 'porridge', 'pancake', 'waffle', 'noodle', 'omelette', 'kebab', 'taco', 'burrito', 'sushi', 'dessert', 'snack', 'cracker', 'cereal', 'granola', 'drink', 'beer', 'wine',
  'milk', 'melk', 'milch', 'lait', 'leche', 'joghurt', 'yaourt', 'yogur', 'koek', 'koekje', 'taart', 'soep', 'broodje', 'tosti', 'reep', 'sap', 'salade', 'saus', 'pannenkoek', 'wafel', 'vla', 'pap', 'ijs', 'drank', 'bier', 'wijn', 'frites', 'friet'];
// "almond milk", "oat drink": a plant-based version of a dairy food. Plain milk has other numbers, so only the plant drinks and plant yoghurts count
const SUBSTITUTE = ['oat', 'almond', 'soy', 'soya', 'coconut', 'plant', 'vegan', 'rice', 'haver', 'amandel', 'soja', 'kokos', 'rijst', 'plantaardig', 'plantaardige',
  'hafer', 'mandel', 'reis', 'avoine', 'amande', 'riz', 'avena', 'almendra', 'arroz', 'mandorla', 'riso', 'cocco', 'coco', 'soia'];
// the plant in the Dutch table's names ("Drink haver- z suiker", "Plantaardig alternatief voor yoghurt obv soja")
const PLANT_STEM = { oat: 'haver', haver: 'haver', hafer: 'haver', avoine: 'haver', avena: 'haver', almond: 'amandel', amandel: 'amandel', mandel: 'amandel', amande: 'amandel', almendra: 'amandel', mandorla: 'amandel',
  soy: 'soja', soya: 'soja', soja: 'soja', soia: 'soja', coconut: 'kokos', kokos: 'kokos', cocco: 'kokos', coco: 'kokos', rice: 'rijst', rijst: 'rijst', reis: 'rijst', riz: 'rijst', arroz: 'rijst', riso: 'rijst' };
const DAIRY = ['milk', 'drink', 'yoghurt', 'yogurt', 'cream', 'cheese', 'butter', 'melk', 'drank', 'kaas', 'boter', 'room', 'vla', 'milch', 'lait', 'leche', 'joghurt', 'yaourt', 'yogur'];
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
// "almond milk", "oat drink": a plant-based version of a dairy food. Plain milk (or a chocolate with almonds) has other numbers, so a food counts
// only when its name says the words together, also as one word: "Hafermilch", "sojamelk", "amandeldrink"
const PLANT_WORD = new RegExp('\\b(' + Object.keys(PLANT_STEM).join('|') + ')(milch|melk|milk|drink|drank|joghurt|yoghurt)\\b', 'g');
// Italian "latte di riso" is rice milk; a latte on its own stays the coffee ("oat milk latte")
const plantPhrase = (q) => { const m = mainWord(fold(q).replace(PLANT_WORD, '$1 $2').replace(/\blatte (?:di |d )?(riso|soia|mandorla|avena|cocco)\b/g, 'milk $1')); return m && DAIRY.includes(singular(m.head)) && m.core.some((w) => SUBSTITUTE.includes(singular(w))) ? m.core.join(' ') : null; };
const sayPhrase = (f, phrase) => { const n = fold(f.name + ' ' + (f.alt || '')); return n.includes(phrase) || n.includes(phrase.split(' ').reverse().join(' ')) || /haverdrank|amandeldrank|sojadrank|kokosdrank|rijstdrank|plantaardig/.test(n); };
// the foods for a plant phrase: a food named by the very words first ("coconut milk" is Kokosmelk, for cooking), then the table's own plant drinks
// and yoghurts ("oat milk" is "Drink haver-", "soy yoghurt" the soya yoghurt alternative; unsweetened and plain first)
const plantFirst = (db, foods, plant, limit) => {
  const named = foods.filter((f) => fold(f.name + ' ' + (f.alt || '')).includes(plant));
  const own = plantFoods(db, plant).filter((f) => !named.includes(f));
  return named.length || own.length ? named.concat(own).slice(0, limit) : foods.filter((f) => sayPhrase(f, plant));
};
const YOG = ['yoghurt', 'yogurt', 'joghurt', 'yaourt', 'yogur'];
const plantFoods = (db, phrase) => {
  const ws = phrase.split(' ').map(singular);
  const stems = [...new Set(ws.map((w) => PLANT_STEM[w]).filter(Boolean))];
  const yog = ws.some((w) => YOG.includes(w));
  if (!stems.length && !ws.some((w) => /^(plant|vegan|plantaardige?)$/.test(w))) return [];
  const hit = db.items.filter((f) => {
    if (f.src !== 'nevo') return false;
    const n = fold(f.name);
    const kind = yog ? /^plantaardig alternatief voor (vruchten-\/vanille)?yoghurt\b/.test(n) : /^drink (haver|amandel|soja|kokos|rijst)-/.test(n);
    return kind && (!stems.length || stems.some((st) => n.includes(st)));
  });
  const rank = (f) => { const n = fold(f.name); return (/\bm suiker|vruchten|vanille/.test(n) ? 2 : 0) + (/verrijkt/.test(n) ? 1 : 0) + (/alpro|groeidrink|light/.test(n) ? 3 : 0); };
  return hit.sort((a, b) => rank(a) - rank(b) || a.name.length - b.name.length);
};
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
// rough small, medium and large portions by kind of food, in grams (the app offers them too)
// Checked against Portie-online: meat portion 100 g, fish 125 g, meat substitute 90 g, a serving spoon of vegetables 55 g, of potatoes 70 g, of rice or beans 60 g,
// a bowl of yoghurt 150 g, a soup bowl 250 g, a handful of nuts 25 g, a biscuit or cake 20 g. Spoon-based sizes are 2, 3 and 4 spoons (vegetables, potatoes) or
// 3, 4 and 5 (rice, pasta, beans). Meals have no RIVM portion: an estimate.
const SIZES = {
  Meals: [200, 350, 500], Restaurant: [200, 350, 500], 'Fast food': [150, 250, 400], Soups: [200, 250, 350],
  Meat: [75, 100, 150], Fish: [75, 125, 175], 'Plant-based': [60, 90, 150], 'Cold cuts': [15, 30, 60],
  Vegetables: [110, 165, 220], Potatoes: [140, 210, 280], Legumes: [180, 240, 300], Fruit: [75, 125, 200],
  Bread: [35, 70, 105], Bakery: [20, 40, 80], Pastry: [20, 40, 80], Cereals: [30, 40, 60],
  Dairy: [100, 150, 250], Cheese: [20, 40, 60], Eggs: [50, 100, 150], 'Nuts and seeds': [15, 25, 50],
  Snacks: [25, 40, 100], Sweets: [15, 30, 60], 'Fats and oils': [5, 10, 20], Spreads: [10, 20, 40], Sauces: [15, 25, 50], Supplements: [15, 30, 60],
};
// which of RIVM's household measures is the everyday one: a normal slice or piece first, spoons and sips last
const measureScore = (m, type, g) => {
  const t = m.toLowerCase();
  if (/afval/.test(t) || (/^stuks/.test(t) && g < 20 && ['Vegetables', 'Potatoes'].includes(type))) return 2; // one green bean is not a portion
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
const FRIES = /^(frites|friet)(?!.*(onbereid|diepvries))/;
const BEER = /^(bier|beer)\b/;
const EXTRA_PORTIONS = [
  [/\b(cornflake|ontbijtgranen|cereal|rice krispies)/, 'kom (bowl)', 40],
  [/^(muesli|granola)|krokante|crunchy muesli/, 'kom (bowl)', 60],
  [/^pap |porridge/, 'kom (bowl)', 250],
  [/(pasta|spaghetti|macaroni|noedels|noodles).*(gekookt|boiled|cooked)/, 'bord (plate)', 250],
  [/(rijst|rice).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/(couscous|quinoa|bulgur).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/^pizza\b/, 'hele pizza (whole)', 400],
  [/bolognese/, 'bord (plate)', 400],
  [FRIES, 'klein (small)', 110],
  [FRIES, 'middel (medium)', 175],
  [FRIES, 'groot (large)', 270],
  [BEER, 'glas (glass)', 250],
  [BEER, 'flesje (bottle)', 300],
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
  // numbers as words (to ten), half and quarter, in English, Dutch, German, French, Spanish and Italian (folded: "fünf" is "funf")
  const COUNT_WORDS = {
    one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, couple: 2, half: 0.5, quarter: 0.25,
    een: 1, twee: 2, drie: 3, vier: 4, vijf: 5, zes: 6, zeven: 7, acht: 8, negen: 9, tien: 10, halve: 0.5, kwart: 0.25, anderhalf: 1.5, anderhalve: 1.5,
    eins: 1, zwei: 2, drei: 3, funf: 5, sechs: 6, sieben: 7, neun: 9, zehn: 10, halb: 0.5, halbe: 0.5, halber: 0.5, halbes: 0.5, halben: 0.5, viertel: 0.25, anderthalb: 1.5, eineinhalb: 1.5,
    deux: 2, trois: 3, quatre: 4, cinq: 5, sept: 7, huit: 8, neuf: 9, dix: 10, demi: 0.5, demie: 0.5, moitie: 0.5, quart: 0.25,
    dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7, ocho: 8, nueve: 9, diez: 10, medio: 0.5, media: 0.5, cuarto: 0.25,
    due: 2, tre: 3, quattro: 4, cinque: 5, sei: 6, sette: 7, otto: 8, nove: 9, dieci: 10, mezzo: 0.5, mezza: 0.5, quarto: 0.25,
  };
  // "a", "een", "ein", "un", "une", "uno", "una": one, unless a half follows ("een halve zak", "une demi baguette"); after a half they add nothing ("half a bag")
  const ARTICLES = { a: 1, an: 1, een: 1, ein: 1, eine: 1, einen: 1, einem: 1, un: 1, une: 1, uno: 1, una: 1 };
  const SIZE_WORDS = {
    small: 'small', little: 'small', klein: 'small', kleine: 'small', kleiner: 'small', kleines: 'small', kleinen: 'small', petit: 'small', petite: 'small', petits: 'small', petites: 'small',
    pequeno: 'small', pequena: 'small', pequenos: 'small', pequenas: 'small', piccolo: 'small', piccola: 'small', piccoli: 'small', piccole: 'small',
    medium: 'medium', middel: 'medium', middelgrote: 'medium', middelgroot: 'medium', gemiddelde: 'medium', mittel: 'medium', mittlere: 'medium', mittlerer: 'medium', mittleres: 'medium', mittelgross: 'medium', mittelgrosse: 'medium', mittelgrosser: 'medium',
    moyen: 'medium', moyenne: 'medium', mediano: 'medium', mediana: 'medium',
    large: 'large', big: 'large', groot: 'large', grote: 'large', gross: 'large', grosse: 'large', grosser: 'large', grosses: 'large', grossen: 'large', grand: 'large', grande: 'large', grands: 'large', grandes: 'large', gros: 'large',
    grandi: 'large', grosso: 'large', grossa: 'large',
  };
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
  // the same units in German, French, Spanish and Italian (and Dutch plurals), singular and plural as people say them, folded
  const UNIT_SAID = {
    bag: 'zakken tute tuten beutel packung packchen sachet sachets paquet paquets sac bolsa bolsas bolsita paquete paquetes sacchetto sacchetti busta buste bustina pacchetto pacchetti pack packet package',
    slice: 'scheibe scheiben schnitte schnitten tranche tranches part parts rebanada rebanadas loncha lonchas rodaja rodajas fetta fette',
    snee: 'sneetje sneden', plak: 'plakken', stuk: 'stukken',
    piece: 'stuck stucke stuckchen morceau morceaux piece pieces trozo trozos pieza piezas pezzo pezzi',
    glass: 'glazen glaser verre verres vaso vasos bicchiere bicchieri',
    cup: 'mok tasse tassen taza tazas tazza tazze',
    bowl: 'kommen kommetje schussel schale bol bols cuenco cuencos tazon ciotola ciotole scodella',
    plate: 'borden teller assiette assiettes plato platos piatto piatti',
    can: 'blik dose dosen boite boites canette canettes lata latas lattina lattine',
    bottle: 'fles flessen flasche flaschen bouteille bouteilles botella botellas bottiglia bottiglie',
    handful: 'handvoll poignee poignees punado punados manciata manciate',
    tablespoon: 'essloffel cucharada cucharadas cucchiaio cucchiai',
    teaspoon: 'teeloffel cucharadita cucharaditas cucchiaino cucchiaini',
    spoon: 'loffel cuillere cuilleres cuchara cucharas',
    portion: 'portionen porcion porciones porzione porzioni racion raciones',
    bar: 'repen riegel barre barres barrita barritas barretta barrette',
  };
  const UNIT_OF = {};
  Object.keys(UNIT_SAID).forEach((k) => UNIT_SAID[k].split(' ').forEach((w) => { UNIT_OF[w] = k; }));
  const unitOf = (w) => (UNIT_WORDS[w] ? w : UNIT_WORDS[singular(w)] ? singular(w) : UNIT_OF[w] || UNIT_OF[singular(w)] || null);
  // "of": "a bag of crisps", "een zak van", "deux tranches de pain", "mezzo sacchetto di patatine", "eine Tüte voll"
  const FILLER = ['of', 'van', 'de', 'd', 'du', 'des', 'di', 'del', 'della', 'dello', 'voll', 'vol'];
  // what was typed as plain words with a space between them, "2,5" as 2.5
  const plainWords = (q) => fold(q).replace(/,/g, '.').replace(/['’]/g, ' ').replace(/([a-z])-(?=[a-z])/g, '$1 ').replace(/\s+/g, ' ').trim();
  // { rest: the food words, grams, count, size, unit } or null when no amount is said (or nothing is left to search).
  // named(words) says that a food is called what these words start with ("big mac"): the amount ends there
  const parseAmount = (q, named) => {
    let t = plainWords(q);
    t = t.replace(/\bcuilleres? a (soupe|cafe|the)\b/g, (x, k) => (k === 'soupe' ? 'tablespoon' : 'teaspoon')); // "une cuillère à soupe de"
    const am = {};
    // a weight or volume anywhere: "200g kipfilet", "kipfilet 150 g", "250 ml melk"
    const m = /(?:^|\s)(\d+(?:\.\d+)?)\s*(kg|g|gr|gram|grams|gramm|grammes|gramos|grammi|ml|cl|l)\b/.exec(t);
    // "1.200 g" and "1,200 ml" are twelve hundred, nobody weighs a thousandth of a gram; "1,250 kg" and "0,5 l" are decimals
    if (m) { const n = Number(/^[1-9]\d{0,2}\.\d{3}$/.test(m[1]) && !/^(kg|cl|l)$/.test(m[2]) ? m[1].replace('.', '') : m[1]); am.grams = Math.round(n * ({ kg: 1000, cl: 10, l: 1000 }[m[2]] || 1) * 10) / 10; t = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length)).replace(/\s+/g, ' ').trim(); }
    const words = t.split(' ').filter(Boolean);
    let i = 0, art = false;
    for (; i < words.length - 1; i += 1) { // the food is the last word at least
      const w = words[i];
      const half = COUNT_WORDS[w] != null && COUNT_WORDS[w] < 1;
      if (named && named(words.slice(i))) { if (art) delete am.count; break; } // "a big mac" is no amount, "2 big macs" is two
      if (am.grams == null && /^\d+(\.\d+)?$/.test(w) && am.count == null) am.count = Number(w);
      else if (am.grams == null && /^\d\/\d$/.test(w) && am.count == null) am.count = Number(w[0]) / Number(w[2]);
      else if (am.grams == null && ARTICLES[w] && (am.count == null || am.count < 1)) { if (am.count == null) { am.count = 1; art = true; } } // "half a bag": the article adds nothing
      else if (am.grams == null && COUNT_WORDS[w] != null && (am.count == null || (art && half))) { am.count = COUNT_WORDS[w]; art = false; }
      else if (SIZE_WORDS[w] && !am.size) am.size = SIZE_WORDS[w];
      else if (unitOf(w) && !am.unit && am.grams == null) am.unit = unitOf(w);
      else if (FILLER.includes(w) && i > 0) continue;
      else break;
    }
    am.rest = words.slice(i).join(' ');
    if (!am.rest) return null;
    if (am.grams == null && am.count == null && !am.size && !am.unit) return null; // "a" before a plain food is no amount
    return am;
  };
  // The foods that are called what looks like an amount: "big mac", "half and half", "quattro formaggi", "3 musketeers". The first two words stand next to each other
  // in the name: a size or a figure where the name or a part of it starts ("McDONALD'S, BIG MAC"; further on it says how much is in it, "minimal 2 fruits"),
  // a number word anywhere ("Pizza quattro formaggi"). The other words are in the name too. The names are the ones the tables have: in a translated US name a size is
  // mostly a description ("große Frikadelle").
  const calledSo = (db, words) => {
    const [a, b] = words;
    if (b == null || !(SIZE_WORDS[a] || COUNT_WORDS[a] != null || /^\d+$/.test(a)) || unitOf(b) || FILLER.includes(b)) return [];
    const x = singular(a), y = singular(b);
    if (!/^[a-z0-9]+$/.test(y)) return [];
    const typing = words.length === 2; // the last word can still be on its way: its start is enough
    const re = new RegExp((COUNT_WORDS[a] != null ? '(^|[ (])' : '(^|, )') + a + '[ -]+' + y + (typing ? '' : '(e?s)?(?![a-z0-9])'));
    const toks = wordsOf(words.join(' ')).filter((w) => !STOP.includes(w));
    const fits = (name, ws) => {
      const i = ws ? ws.findIndex((w, k) => w === x && ws[k + 1] && (typing ? ws[k + 1].startsWith(y) : ws[k + 1] === y)) : -1;
      return i >= 0 && (!name || re.test(fold(name))) && toks.every((t) => ws.some((w) => w.startsWith(t)));
    };
    return db.items.filter((f) => fits(f.name, f.w) || fits(f.alt, f.w2) || fits('', f.wsyn) || fits('', f.wsyn3) || (f.src === 'nevo' && !!f.loc && fits(f.loc, wordsOf(f.loc))));
  };
  // a size word that is part of the name ("Petits pois", "Petit pain") is not an amount: only a size was read, and a food's name starts with it
  const amountIn = (db, q) => {
    const am = parseAmount(q, (words) => calledSo(db, words).length > 0);
    if (!am || am.grams != null || am.unit || (am.count != null && am.count !== 1) || !am.size) return am;
    const lead = wordsOf(q).filter((w) => !ARTICLES[w])[0];
    return searchOne(db, q, 4).some((f) => [f.loc, f.name, f.alt].some((n) => n && wordsOf(n)[0] === lead)) ? null : am;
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
    const am = amountIn(db, q);
    const text = am ? am.rest : q;
    let foods = searchFoods(db, text, limit, o.type || '');
    const fixed = foods.fixed || null;
    const plant = plantPhrase(text);
    if (plant) foods = plantFirst(db, foods, plant, limit);
    // "a large cookie", "half a bag of crisps": the foods that have that size or unit come first (a cookie that comes in sizes before a fortune cookie)
    if (am && (am.size || am.unit) && foods.length > 1) {
      const real = (f) => { const x = amountFor(db, f, am); return !!x && !/^(small|medium|large)$/.test(x.portion); };
      foods = foods.filter(real).concat(foods.filter((f) => !real(f)));
    }
    let missing = [], words = '';
    if (!foods.length && !plant) { const l = looser(db, text, limit, o.type || ''); if (l) { foods = l.foods; missing = l.missing; words = l.words; } }
    return { foods: foods, missing: missing, words: words, plant: plant, amount: am, text: text, fixed: (foods.length && !missing.length && fixed) || null };
  };

  var api = { fold: fold, singular: singular, wordsOf: wordsOf, isDrink: isDrink, searchOne: searchOne, searchFoods: searchFoods, aliasFor: aliasFor, mainWord: mainWord, stop: STOP, sizes: SIZES, measureScore: measureScore, plantPhrase: plantPhrase, sayPhrase: sayPhrase, plantFoods: plantFoods, plantFirst: plantFirst, looser: looser, search: search, parseAmount: parseAmount, amountIn: amountIn, localize: localize, spellOptions: spellOptions, editDistance: editDistance, amountFor: amountFor, englishPart: englishPart, portionsOf: portionsOf, stateOf: stateOf, measureScore: measureScore, SIZES: SIZES, STOP: STOP, ALIASES: ALIASES, LADDERS: LADDERS };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.YC_FOODSEARCH = api;
})(typeof window !== 'undefined' ? window : this);
