"""Choosing a language: the picker at the first start, the Languages part under More, the report button, and the dictionary under the app's security policy."""
from harness import *

with browse() as pw:
    def picker(page):
        page.wait_for_selector('.yl-b')
        names = page.eval_on_selector_all('.yl-b', 'els => els.map(e => e.textContent)')
        check('first start: the picker offers six languages in order', names == ['Nederlands', 'English', 'Español', 'Deutsch', 'Français', 'Italiano'], names)
        check('first start: nothing chosen yet', page.evaluate("localStorage.getItem('yc-lang')") is None)
        page.click('.yl-b[lang=nl]'); page.wait_for_load_state('load'); page.wait_for_selector('#v-home', state='visible')
        check('choosing a language stores it', page.evaluate("localStorage.getItem('yc-lang')") == 'nl')
        check('picker gone after choosing', page.query_selector('.yl-b') is None)
        check('page language is set', page.evaluate("document.documentElement.lang") == 'nl')
        check('Home is translated', 'Training van vandaag' in page.inner_text('#hm-train').capitalize() or 'vandaag' in page.inner_text('#hm-train').lower(), page.inner_text('#hm-train'))
        page.reload(); page.wait_for_selector('#v-home', state='visible')
        check('choice survives a reload without asking again', page.query_selector('.yl-b') is None and page.evaluate("document.documentElement.lang") == 'nl')
        page.click('#hm-train'); page.click('#tab-settings')
        open_fold(page, '#lang-list')
        check('Settings has a languages section, titled in Dutch', page.inner_text('#h-lang').strip().lower() == 'talen', page.inner_text('#h-lang'))
        checked = page.eval_on_selector_all('#lang-list [aria-checked=true]', 'els => els.map(e => e.textContent)')
        check('the current language is marked', len(checked) == 1 and 'Nederlands' in checked[0], checked)
        check('six options in Settings', page.locator('#lang-list button').count() == 6)
        check('the notice says the translations are AI-generated', 'AI' in page.inner_text('#lang .note') and 'Engels' in page.inner_text('#lang .note'), page.inner_text('#lang .note'))
        page.click('#lang-list button:has-text("Español")'); page.wait_for_load_state('load'); page.wait_for_selector('#v-home' if OLD_MENUS else '#lang-list', state='visible')  # the new menus stay on the Languages page
        check('switching in Settings changes the language', page.evaluate("localStorage.getItem('yc-lang')") == 'es' and page.evaluate("document.documentElement.lang") == 'es')
        if OLD_MENUS: page.click('#hm-train'); page.click('#tab-settings')
        open_fold(page, '#lang-list')
        check('the notice is in Spanish now', 'inglés' in page.inner_text('#lang .note'), page.inner_text('#lang .note'))
        page.click('#lang-report'); page.wait_for_selector('#v-feedback', state='visible')
        check('report button opens the form prefilled with the language', 'es' in page.input_value('#v-feedback input[maxlength="120"]'), page.input_value('#v-feedback input[maxlength="120"]'))
    session_ok(pw, Backend(), picker, 'language flow', width=390, lang=None, home=True)

    # English: no dictionary needed, nothing changes
    def english(page):
        check('English: no picker when a choice exists', page.query_selector('.yl-b') is None and page.evaluate("document.documentElement.lang") == 'en')
    session_ok(pw, Backend(), english, 'English', width=390, lang='en', home=True)

    # with the content security policy on, the dictionary still loads from this site
    def csp_de(page):
        check('policy on: the German dictionary loads', until(lambda: 'HEUTIGES' in page.inner_text('#hm-train').upper()), page.inner_text('#hm-train'))
    session_ok(pw, Backend(), csp_de, 'policy on, German', width=390, csp=True, lang='de', home=True)
done()
