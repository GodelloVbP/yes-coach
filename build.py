"""Build the web app (index.html) from the shared Yes Coach! source (src/yes-coach.html): adds the sign-in screen,
the Supabase layer and the install metadata. The artifact keeps running from the same source unchanged."""
import re, pathlib, datetime, hashlib, base64
HERE = pathlib.Path(__file__).parent
build = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%MZ')  # sent along with every ticket
ver = re.sub(r'\D', '', build)  # ?v= on every local script, style, table and dictionary: a new release is new addresses, so old and new files never mix
src = (HERE / 'src' / 'yes-coach.html').read_text()
brand = re.search(r'<div class="brand">.*?</div>', src, re.S).group(0).replace('<div class="brand">', '<h1 class="brand">').replace('</div>', '</h1>')  # the sign-in page is its own page: the logo is its h1
# the exercise library as a file of its own, for the connector's plan check (it cannot read the page)
import json, sys
_lib = json.loads(re.search(r'const LIB = (\[.*?\]);\n', src).group(1))
(HERE / 'exercise-library.json').write_text(json.dumps({'v': 1, 'exercises': [{k: l[k] for k in ('id', 'name', 'group', 'primary', 'secondary', 'equipment', 'shoulder', 'category', 'unit') if l.get(k) is not None} for l in _lib]}, separators=(',', ':'), ensure_ascii=False))
sys.path.insert(0, str(HERE / 'tools'))
import sync_plancheck
sync_plancheck.sync()
# the Dutch foods' names in other languages (tools/food_i18n/<lang>.json, checked by tools/food_i18n/check.py): one small file per language, loaded only in that language
# The US foods' names are comma lists ("Beef, brisket, raw"): when tools/food_i18n/usda_<lang>.json (checked by usda_check.py) is there, its
# translated parts go in the same file under "useg" ({english part in lower case: translation}); the app and the connector join them (foodsearch.js localize).
_usda_parts = {s['s'].lower() for s in json.loads((HERE / 'tools' / 'food_i18n' / 'usda_source.json').read_text())}
for _f in sorted((HERE / 'tools' / 'food_i18n').glob('??.json')):
    _names = json.loads(_f.read_text())
    _doc = {'v': 1, 'lang': _f.stem, 'names': {k: [v[0].strip(), v[1].strip()] for k, v in _names.items()}}
    _seg = HERE / 'tools' / 'food_i18n' / ('usda_%s.json' % _f.stem)
    if _seg.exists():
        _doc['useg'] = {k.lower(): v.strip() for k, v in json.loads(_seg.read_text()).items() if isinstance(v, str) and v.strip() and k.lower() in _usda_parts}
    (HERE / ('foods-names-%s.json' % _f.stem)).write_text(json.dumps(_doc, separators=(',', ':'), ensure_ascii=False))

head = '''<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" type="image/png" href="icon-192.png?v=3">
<link rel="apple-touch-icon" sizes="180x180" href="icon-180.png?v=3">
<meta name="theme-color" content="#10142b" media="(prefers-color-scheme: dark)">
<meta name="theme-color" content="#26358f">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<script>try{var t=JSON.parse(localStorage.getItem('yc-theme')),d=t==='dark'||(t!=='light'&&matchMedia('(prefers-color-scheme: dark)').matches);document.querySelector('meta[name=apple-mobile-web-app-status-bar-style]').content=d?'black':'default';if(t==='light'||t==='dark'){document.documentElement.dataset.theme=t;document.querySelectorAll('meta[name=theme-color]').forEach(function(m){m.content=t==='dark'?'#10142b':'#26358f';m.removeAttribute('media')})}}catch(e){}</script>
<script src="i18n.js?v=@V@"></script>
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Yes Coach">
<meta name="description" content="A free, ad-free workout tracker: log sets, plan your week, track your progress and what you eat.">
<style>
body.signed-out #stick, body.signed-out #resume, body.signed-out #restbar, body.signed-out #tabs-nav { display: none !important; }
body.signed-out { padding: 0 !important; }
body.signed-out .wz-sticky { bottom: 0; } /* the plan built before an account: no tab bar under it */
body.signed-out.authing main, body.signed-out:not(.authing) #auth { display: none !important; }
body:not(.signed-out) .hm-login, body.signed-out #hm-trainrow, body.signed-out #hm-claude, body.signed-out #hm-claude-panel, body.signed-out #hm-ticket, body.signed-out #hm-fb { display: none !important; }
.auth { padding-block: 2rem 3rem; display: flex; flex-direction: column; gap: 1rem; max-width: 26rem; }
.au-top { display: flex; flex-direction: column; gap: 1rem; }
.auth h2 { font-size: var(--t4); }
.auth h2:focus { outline: none; }
.au-home { display: block; padding: 0; border: 0; background: none; line-height: 0; cursor: pointer; }
.au-home:disabled { cursor: default; }
#au-sent p { margin: 0; }
.au-sent-a { display: flex; align-items: center; gap: 0.875rem; margin-bottom: 0.875rem; padding: 0.875rem 1rem; background: var(--faint); }
.au-sent-a svg { flex: none; width: 2.75rem; fill: none; stroke: var(--ink); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }
#au-sent .au-sent-m { font-size: var(--t3); font-weight: 700; line-height: 1.25; overflow-wrap: anywhere; }
.au-form { display: flex; flex-direction: column; gap: 0.875rem; }
.au-form input { font: inherit; font-size: var(--t3); font-weight: 600; color: var(--ink); background: transparent; border: 0; border-bottom: 2px solid var(--ctl); border-radius: 0; min-height: 44px; padding: 0.25rem 0; width: 100%; }
.au-form input:focus { outline: none; border-bottom-color: var(--ink); box-shadow: 0 1px 0 var(--ink); }
#au-msg { min-height: 1.5em; }
#au-msg.bad { color: var(--warn); font-weight: 600; }
#au-msg.good { font-weight: 600; border-left: 4px solid var(--good); padding-left: 0.75rem; }
.au-show { align-self: flex-start; font-size: var(--t1); min-height: 36px; }
</style>
'''
# the logo is the way back to the home page
brand_home = brand.replace('<svg', '<button type="button" class="au-home" id="au-back" aria-label="Yes Coach! home"><svg', 1).replace('</svg>', '</svg></button>', 1)
auth = f'''<section class="auth in" id="auth" hidden aria-labelledby="au-h">
  <div class="au-top">
  {brand_home}
  <h2 id="au-h">Sign in</h2>
  </div>
  <p class="note">A free, ad-free workout tracker. Your account keeps your log and plan on all your devices.</p>
  <form id="au-form" class="au-form" novalidate>
    <label class="ed-f" id="au-email-f"><span class="lab">Email</span><input id="au-email" type="email" autocomplete="email" inputmode="email"></label>
    <label class="ed-f" id="au-pass-f"><span class="lab">Password</span><input id="au-pass" type="password" autocomplete="current-password" aria-describedby="au-pw-hint"><span class="note" id="au-pw-hint" hidden>At least 8 characters.</span></label>
    <label class="ed-f" id="au-pass2-f" hidden><span class="lab">The same password again</span><input id="au-pass2" type="password" autocomplete="new-password"></label>
    <button class="textbtn au-show" type="button" id="au-show" aria-pressed="false" aria-controls="au-pass au-pass2">Show password</button>
    <div id="au-sent" hidden><div class="au-sent-a"><svg viewBox="0 0 48 36" aria-hidden="true"><rect x="2" y="2" width="44" height="32" rx="4"/><path d="M4 5l20 16L44 5"/></svg><div><p class="lab" id="au-sent-l"></p><p class="au-sent-m" id="au-sent-m" translate="no"></p></div></div><p id="au-sent-t"></p></div>
    <div id="au-cap" translate="no"></div>
    <button class="skew pop big" type="submit" id="au-go"><span>Sign in</span></button>
    <p class="note" id="au-msg" aria-live="polite"></p>
    <div class="foot-row"><button class="textbtn" type="button" id="au-resend" hidden>Send the email again</button></div>
    <div class="foot-row"><button class="textbtn" type="button" id="au-alt"></button><button class="textbtn" type="button" id="au-forgot">Forgot password?</button></div>
  </form>
  <p class="note"><a class="link" href="privacy.html">Privacy</a></p>
</section>
'''
def once(s, old, new):
    assert s.count(old) == 1, old[:60]
    return s.replace(old, new)
# The source starts with the claude.ai page skeleton (<html><head>…</head><body>), so the title and links sit in <body>.
# iPhones read the home-screen icon only from <head>: build a real head and move the title and install metadata into it.
skel = re.match(r'<!doctype html><html><head>(.*?)</head><body>\s*<title>Yes Coach!</title>', src, re.S)
assert skel, 'unexpected start of the source'
base_style = re.search(r'<style>.*?</style>', skel.group(1), re.S).group(0)
out = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
       '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
       + base_style + '\n<title>Yes Coach!</title>\n<meta name="yc-build" content="' + build + '">\n' + head + '</head><body class="signed-out">' + src[skel.end():])
out = once(out, '<div class="stick" id="stick">', auth + '<div class="stick" id="stick">')
# The scripts run one after another in this order, but they are all asked for at once (preload) instead of each one
# starting when the one before it is done (the preloads sit with the scripts, not in the head, so they do not slow the first paint). d3 is not here: the app loads it the first time a chart is drawn.
SCRIPTS = ['config.js', 'vendor/supabase.js', 'captcha.js', 'plates.js', 'progression.js', 'plancheck.js', 'foodsearch.js', 'schedhist.js', 'starter.js', 'share.js', 'web.js', 'tickets.js', 'push.js', 'strava.js']
out = once(out, '<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script>',
           '\n'.join('<link rel="preload" as="script" href="%s?v=@V@">' % f for f in SCRIPTS) + '\n' + '\n'.join('<script src="%s?v=@V@"></script>' % f for f in SCRIPTS))
# no third party at runtime: the fonts come from this site (the claude.ai version keeps using Google Fonts)
out, n = re.subn(r'<link rel="preconnect" href="https://fonts\.g[a-z]+\.com"[^>]*>\s*|<link rel="stylesheet" href="https://fonts\.googleapis\.com/[^"]+">\s*', '', out)
assert n == 3, n
out = once(out, '<link rel="manifest" href="manifest.webmanifest">', '<link rel="manifest" href="manifest.webmanifest">\n<link rel="stylesheet" href="fonts/fonts.css?v=@V@">')
out = out.replace('@V@', ver)

# ---- hardening: Content Security Policy (script hashes are computed here, so only this code can run) and a frame guard
cfg = (HERE / 'config.js').read_text()
SB = re.search(r"supabaseUrl: '([^']+)'", cfg).group(1)
GUARD = '<style id="fb">html{display:none}</style><script>if(self===top){document.getElementById("fb").remove()}else{top.location=self.location}</script>'
def harden(html, connect, cap=False, frames=''):
    # frames: other sites a page may show in a frame, on top of Turnstile (the app: YouTube's privacy-enhanced player, loaded only when you tap a video)
    CF = ' https://challenges.cloudflare.com' if cap else ''
    FR = CF + frames
    html = re.sub(r'<!--sec-->.*?<!--/sec-->', '', html, flags=re.S)
    scripts = [m.group(1) for m in re.finditer(r'<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>', html + GUARD, re.S)]
    hashes = ' '.join("'sha256-%s'" % base64.b64encode(hashlib.sha256(t.encode()).digest()).decode() for t in scripts)
    policy = "default-src 'none'; script-src 'self' %s%s; frame-src%s; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; manifest-src 'self'; connect-src %s; base-uri 'none'; object-src 'none'; form-action 'self'" % (hashes, CF, FR or " 'none'", "'self' " + SB + " " + SB.replace('https://', 'wss://') + CF if connect else "'self'")
    block = '<!--sec--><meta http-equiv="Content-Security-Policy" content="%s">%s<!--/sec-->' % (policy, GUARD)
    return once(html, '<meta charset="utf-8">', '<meta charset="utf-8">' + block)
out = harden(out, True, True, ' https://www.youtube-nocookie.com')
for page, connect in (('consent.html', True), ('connect.html', False), ('privacy.html', False)):
    f = HERE / page
    f.write_text(harden(f.read_text(), connect, page == 'consent.html'))
(HERE / 'index.html').write_text(out)
print('index.html', len(out) // 1000, 'kB')
