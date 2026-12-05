"""The privacy and connector pages follow the app's language: blocks are translated, markup and links kept, the contact address filled, the language links work, and the page's policy lets the dictionary load."""
from playwright.sync_api import sync_playwright
import harness
from harness import *
server = serve()
try:
    with sync_playwright() as pw:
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
        cases = (('privacy.html', 'de', 'Datenschutz', 'Daten', 25), ('privacy.html', 'fr', 'Confidentialité', 'données', 25),
                 ('connect.html', 'nl', 'Yes Coach! koppeling voor Claude', 'Koppelen', 49), ('connect.html', 'es', 'Conector de Yes Coach! para Claude', 'Conectar', 49),
                 ('connect.html', 'it', 'Connettore Yes Coach! per Claude', 'Collegare', 49))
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
            if page == 'connect.html': check(tag + ' code kept', p.locator('code').count() >= 3 and 'supabase.co/functions/v1/mcp' in p.inner_text('main'))
            ctx.close()
        ctx, p, errs = page_for('connect.html', 'de')
        p.click('#langs a[lang="fr"]'); p.wait_for_timeout(1200)
        check('switch to French', p.text_content('h1').strip() == 'Connecteur Yes Coach! pour Claude', p.text_content('h1'))
        p.click('#langs a[lang="en"]'); p.wait_for_timeout(1200)
        check('switch to English', p.text_content('h1').strip() == 'Yes Coach! connector for Claude' and p.inner_text('#contact').strip() != '', p.text_content('h1'))
        ctx.close()
        br.close()
finally:
    server.terminate()
done()
