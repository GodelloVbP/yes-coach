"""Check a translated food-name file: python3 tools/food_i18n/check.py de
Every NEVO food needs [name, search words]; names that equal the Dutch one are listed to look at, not refused."""
import json, sys, re
lang = sys.argv[1]
src = json.load(open('tools/food_i18n/source.json'))
out = json.load(open('tools/food_i18n/%s.json' % lang))
bad = []
same = []  # the same as the Dutch name: fine for words every language uses (Chili con carne, Ananas), worth a look otherwise
for f in src:
    v = out.get(f['ref'])
    if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) for x in v)): bad.append((f['ref'], 'missing or not [name, words]')); continue
    name, words = v
    if not name.strip(): bad.append((f['ref'], 'empty name'))
    elif name.strip().lower() == f['nl'].strip().lower() and name.strip().lower() != f['en'].strip().lower(): same.append((f['ref'], name))
    if len(name) > 80: bad.append((f['ref'], 'name over 80 characters'))
    if re.search(r'[\r\n\t]', name + words): bad.append((f['ref'], 'control characters'))
extra = set(out) - {f['ref'] for f in src}
if extra: bad.append(('-', 'unknown refs: %s' % sorted(extra)[:10]))
for b in bad[:40]: print(*b)
if same: print('same as the Dutch name (check these, not an error): ' + '; '.join('%s %s' % x for x in same[:30]))
print('%s: %d foods, %d problems' % (lang, len(src), len(bad)))
sys.exit(1 if bad else 0)
