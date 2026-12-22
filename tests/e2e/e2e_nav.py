"""The bottom bar: five labels (six in the old menus, where Feedback is a tab of its own) fit in every language on a phone."""
from harness import *

with browse() as pw:
    FIT = """() => [...document.querySelectorAll('.mainnav .tab:not([hidden]):not(.tab-sub)')].filter((t) => t.getClientRects().length).map((t) => {
      const s = t.querySelector('span'); const r = document.createRange(); r.selectNodeContents(s);
      return { label: s.textContent.trim(), text: r.getBoundingClientRect().width, tab: t.getBoundingClientRect().width, px: parseFloat(getComputedStyle(s).fontSize) }; })"""
    for lang in ('en', 'nl', 'de', 'fr', 'es', 'it'):
        def run(page, lang=lang):
            page.wait_for_selector('#tab-feedback:not([hidden])', state='attached')
            page.wait_for_function("(l) => document.documentElement.lang === l", arg=lang); page.wait_for_timeout(300)
            for w in (320, 360, 390, 430):
                page.set_viewport_size({'width': w, 'height': 900}); page.wait_for_timeout(100)
                t = page.evaluate(FIT)
                check('%s %d: %s labels' % (lang, w, 'six' if OLD_MENUS else 'five'), len(t) == (6 if OLD_MENUS else 5), t)
                check('%s %d: every label fits its tab' % (lang, w), all(x['text'] <= x['tab'] + 1 for x in t), [x for x in t if x['text'] > x['tab'] + 1])
                if not OLD_MENUS: check('%s %d: labels are 12 px, a little less below 360' % (lang, w), all(x['px'] >= (11.9 if w >= 360 else 9.9) for x in t), t)
                check('%s %d: no sideways scroll' % (lang, w), page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        session_ok(pw, Backend(), run, lang, width=320, lang=lang)
    def en(page):
        page.wait_for_selector('#tab-feedback:not([hidden])', state='attached')
        check('Feedback label', page.inner_text('#tab-feedback span').strip().lower() == 'feedback')
        check('the tab is named by its visible text, for a screen reader and voice control', page.get_attribute('#tab-feedback', 'aria-label') is None)
        if OLD_MENUS:
            page.click('#tab-feedback'); page.wait_for_selector('#tk', state='visible')
            check('one tap opens the request form', page.get_attribute('#tab-feedback', 'aria-current') == 'page' and page.is_visible('#tk'))
            check('the orange marker sits on Feedback', page.evaluate("getComputedStyle(document.querySelector('#tab-feedback'), '::after').content") != 'none')
        else:
            check('Feedback is not in the bar', not page.is_visible('#tab-feedback'))
            open_tab(page, 'feedback'); page.wait_for_selector('#tk', state='visible')
            check('two taps open the request form', page.is_visible('#tk'))
            check('the orange marker sits on More', page.evaluate("getComputedStyle(document.querySelector('#tab-settings'), '::after').content") != 'none')
    session_ok(pw, Backend(), en, width=390)
    check('nothing left the machine', not EXTERNAL, EXTERNAL[:3])
    done()
