"""Text boxes that do not grow (the ticket text) scroll when the text is longer than the box; boxes that grow (notes about your body) do not."""
from harness import *

LONG = '\n'.join('Line %d of a long text' % i for i in range(1, 31))
GEOM = "(sel) => { const t = document.querySelector(sel); return { ov: getComputedStyle(t).overflowY, sh: t.scrollHeight, ch: t.clientHeight, top: t.scrollTop }; }"

with browse() as pw:
    be = Backend(); seed_root(be)
    def phone(page):
        # the ticket form: 30 lines in a 5-line box
        page.wait_for_selector('#tab-feedback:not([hidden])', state='attached')
        open_tab(page, 'feedback'); page.wait_for_selector('#v-feedback #tk', state='visible')
        page.click('#tk .tk-type[data-type=bug]')
        ta = page.locator('#tk form textarea')
        ta.fill(LONG)
        g = page.evaluate(GEOM, '#tk form textarea')
        check('the ticket text is longer than its box', g['sh'] > g['ch'] + 100, g)
        check('so the box can scroll, it is not clipped', g['ov'] in ('auto', 'scroll'), g)
        ta.evaluate('t => { t.scrollTop = 0; }')  # typing left it at the end; start from the top
        ta.hover(); page.mouse.wheel(0, 300); page.wait_for_timeout(250)
        check('scrolling over it moves the text', page.evaluate(GEOM, '#tk form textarea')['top'] > 0, page.evaluate(GEOM, '#tk form textarea'))
        check('what was typed is all still there', ta.input_value() == LONG)
        check('no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, phone, width=390)

    # the start screen asks with taps only: notes about your body moved to Settings, where they are used
    be = Backend(); seed_doc(be, 'yc', {'app': 'yes-coach', 'schema': 1})
    def wizard(page):
        page.wait_for_selector('#wiz .wz-opt', state='visible', timeout=8000)
        check('start screen: nothing to type', page.locator('#wiz textarea, #wiz input:not([type=file])').count() == 0)
    session_ok(pw, be, wizard, 'start screen', width=390)
    no_outside_requests()
done()
