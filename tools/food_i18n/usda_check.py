"""Check a translated US-food segment file: python3 tools/food_i18n/usda_check.py de
US food names are comma lists ("Beef, brisket, raw"); each part is translated once (tools/food_i18n/usda_<lang>.json,
keyed by the part in lower case) and the app joins the parts. Every part needs a non-empty translation."""
import json, sys, re
lang = sys.argv[1]
src = json.load(open('tools/food_i18n/usda_source.json'))
out = json.load(open('tools/food_i18n/usda_%s.json' % lang))
bad = []
for f in src:
    k = f['s'].lower()
    v = out.get(k)
    if not isinstance(v, str) or not v.strip(): bad.append((k, 'missing or empty')); continue
    if ',' in v: bad.append((k, 'a comma in the translation (the app splits on commas): %r' % v))
    if re.search(r'[\r\n\t]', v): bad.append((k, 'control characters'))
    if len(v) > max(60, 3 * len(k)): bad.append((k, 'much longer than the English'))
    caps = [c.rstrip("'.") for c in re.findall(r"\b[A-Z][A-Z'&.]{2,}\b", f['s']) if c.rstrip("'.") not in ('USDA',)]  # brand names in capitals stay as they are
    for c in caps:
        if c not in v: bad.append((k, 'brand %s not kept' % c))
extra = set(out) - {f['s'].lower() for f in src}
if extra: bad.append(('-', 'unknown parts: %s' % sorted(extra)[:10]))
for b in bad[:60]: print(*b)
print('%s: %d parts, %d problems' % (lang, len(src), len(bad)))
sys.exit(1 if bad else 0)
