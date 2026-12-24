"""The privacy and connector pages follow the app's language: blocks are translated, markup and links kept, the contact address filled, the language links work, and the page's policy lets the dictionary load."""
import harness
from harness import *
with browse() as pw:
    br = harness._browser(pw)
    def page_for(path, lang):
        ctx = br.new_context(viewport={'width': 390, 'height': 900})
        ctx.add_init_script("if (!sessionStorage.getItem('i')) { sessionStorage.setItem('i', '1'); localStorage.setItem('yc-lang', %r); }" % lang)
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://localhost') else r.abort())
        p = ctx.new_page(); errs = []
        p.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        p.on('pageerror', lambda e: errs.append(str(e)))
        p.goto('http://localhost:%d/%s' % (PORT, path)); p.wait_for_timeout(900)
        return ctx, p, errs
    cases = (('privacy.html', 'de', 'Keine Werbung. Kein Tracking.', 'gespeichert', 30), ('privacy.html', 'fr', 'Pas de pub. Pas de pistage.', 'stocké', 30),
             ('connect.html', 'nl', 'Je AI als coach', 'Koppelen in ChatGPT', 70), ('connect.html', 'es', 'Tu IA como entrenadora', 'Conectar en ChatGPT', 70),
             ('connect.html', 'it', 'La tua IA come coach', 'Collegare in ChatGPT', 70))
    for page, lang, h1, frag, n in cases:
        tag = page + ' ' + lang
        ctx, p, errs = page_for(page, lang)
        check(tag + ' h1', p.text_content('h1').strip() == h1, p.text_content('h1'))
        check(tag + ' title translated', p.title() not in ('Yes Coach! connector for Claude', 'Yes Coach! privacy'), p.title())
        check(tag + ' h2 translated', frag in ' '.join(p.locator('h2').all_text_contents()), str(p.locator('h2').all_text_contents()))
        check(tag + ' html lang', p.evaluate('document.documentElement.lang') == lang)
        check(tag + ' link kept', p.locator('main a[href="./"]').count() >= 1)
        check(tag + ' contact filled', p.inner_text('#contact').strip() != '')
        check(tag + ' language links', p.locator('#langs a').count() == 6 and p.locator('#langs a[aria-current]').get_attribute('lang') == lang)
        check(tag + ' all blocks translated', p.evaluate("document.querySelectorAll('[data-t]').length") == n, str(p.evaluate("document.querySelectorAll('[data-t]').length")))
        check(tag + ' no console errors', not errs, str(errs[:2]))
        if page == 'connect.html': check(tag + ' code kept', p.locator('code').count() == 2 and 'claude mcp add' in p.locator('details code').first.text_content() and 'supabase.co/functions/v1/mcp' in p.inner_text('main'))
        ctx.close()
    # the address with one tap; what is long is folded away, and a link to a fold opens it
    ctx, p, errs = page_for('connect.html', 'en')
    ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
    check('connect: one button, the address to copy', p.locator('main button:visible').count() == 1 and p.locator('main ol:visible').count() == 0)
    p.click('#copy'); p.wait_for_selector('#copied:not(:empty)')
    check('connect: Copy the address copies the address shown', p.evaluate('navigator.clipboard.readText()') == p.inner_text('#address') and p.inner_text('#address').endswith('/mcp') and 'Copied' in p.inner_text('#copied'))
    check('connect: the long parts are closed', p.locator('details').count() == 6 and p.locator('details[open]').count() == 0)
    p.goto('about:blank'); p.goto('http://localhost:%d/connect.html#chatgpt' % PORT)
    check('connect: a link to the ChatGPT steps opens them', p.locator('details[open]').count() == 1 and p.is_visible('#chatgpt ol'))
    steps = p.locator('#chatgpt li').all_inner_texts()
    check('connect: ChatGPT in three short steps: open, search, add', len(steps) == 3 and 'Search for Yes Coach!' in steps[1] and all(len(x.split()) <= 8 for x in steps) and 'MCP' not in p.inner_text('#chatgpt'), steps)
    p.click('#chatgpt-self summary'); steps = p.locator('#chatgpt-self li').all_inner_texts()
    check('connect: not in the plugins: the five steps to add it by hand', len(steps) == 5 and 'Add custom MCP server' in steps[2] and 'Install' in steps[4], steps)
    p.evaluate("navigator.clipboard.writeText('x')"); p.click('#chatgpt-self [data-copy]')
    check('connect: its first step copies the address', until(lambda: p.evaluate('navigator.clipboard.readText()').endswith('/functions/v1/mcp') and 'Copied' in p.inner_text('#chatgpt-self [data-copy]')), p.inner_text('#chatgpt-self [data-copy]'))
    p.evaluate("document.querySelectorAll('details').forEach((d) => { d.open = true; })"); txt = p.inner_text('main')
    check('connect: a way through a menu has arrows, not commas', 'More → Connected AI apps → Disconnect' in txt and '+ → Add custom MCP server' in txt and 'More, ' not in txt, txt)
    ctx.close()
    ctx, p, errs = page_for('privacy.html', 'en')
    check('privacy: in short first, in full one tap away', p.is_visible('text=Only you, and what you connect yourself') and p.locator('details').count() == 3 and p.locator('details[open]').count() == 0)
    for i in range(3): p.locator('summary').nth(i).click()
    txt = p.inner_text('main')
    check('privacy: the full text is all there', all(x in txt for x in ("Your device's time zone", 'Cloudflare Turnstile', 'youtube-nocookie.com', 'Each account can only read its own data', 'never sends your data to an AI service by itself')))
    ctx.close()
    ctx, p, errs = page_for('connect.html', 'de')
    p.click('#langs a[lang="fr"]'); p.wait_for_timeout(1200)
    check('switch to French', p.text_content('h1').strip() == 'Ton IA comme coach', p.text_content('h1'))
    p.click('#langs a[lang="en"]'); p.wait_for_timeout(1200)
    check('switch to English', p.text_content('h1').strip() == 'Your AI as your coach' and p.inner_text('#contact').strip() != '', p.text_content('h1'))
    ctx.close()
    br.close()
done()
