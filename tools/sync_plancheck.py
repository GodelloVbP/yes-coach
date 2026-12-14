"""Copy plancheck.js, progression.js, foodsearch.js and schedhist.js into the connector (supabase/functions/mcp/index.ts), each between its own markers.
The Edge Function is pasted into Supabase as one file and cannot import from the site, so it carries these copies.
build.py runs this; tests/plancheck.test.mjs fails when a copy differs."""
import pathlib
HERE = pathlib.Path(__file__).resolve().parent.parent
# (file, constant in index.ts, marker name)
COPIES = [('plancheck.js', 'PLANCHECK', 'PLANCHECK'), ('progression.js', 'PROGRESSION', 'PROGRESSION'), ('foodsearch.js', 'FOODSEARCH', 'FOODSEARCH'), ('schedhist.js', 'SCHEDHIST', 'SCHEDHIST')]

def markers(file, const, name):
    return ('// %s BEGIN: a copy of %s made by tools/sync_plancheck.py. Edit %s, then run python3 build.py.\n' % (name, file, file),
            '// %s END\n' % name)

def block(file, const, name):
    begin, end = markers(file, const, name)
    src = (HERE / file).read_text()
    return begin + 'const %s: any = (() => { const module: any = { exports: {} };\n' % const + src + 'return module.exports; })();\n' + end

def sync():
    p = HERE / 'supabase' / 'functions' / 'mcp' / 'index.ts'
    s = p.read_text()
    old = s
    for file, const, name in COPIES:
        begin, end = markers(file, const, name)
        i, j = s.find(begin), s.find(end)
        assert i >= 0 and j > i, name + ' markers missing in index.ts'
        s = s[:i] + block(file, const, name) + s[j + len(end):]
    if s != old: p.write_text(s)
    return s != old

if __name__ == '__main__':
    print('updated' if sync() else 'already the same')
