"""Translate exercise names: off by default (most people know an exercise by its English name), a switch under Languages, kept on this device."""
import json
from harness import *

NAMES = ['Pull-up', 'Barbell bench press', 'My own move']
def seed(be):
    seed_root(be)
    for i, n in enumerate(NAMES): seed_exercise(be, 'x%d' % i, n, 'Back')
    seed_template(be, 'push', 'Push day', [item('x%d' % i, i + 1, 2, '8', TODAY, 90) for i in range(len(NAMES))], focus='Back', weekday=WEEKDAY)
def exercise_text(page):
    # the names as they show while training
    if not page.is_visible('#session'):
        if page.is_visible('#resume-btn'): page.click('#resume-btn')
        else:
            page.locator('#v-train button:visible', has_text='Push day').first.click(); page.wait_for_timeout(300)
            if not page.is_visible('#session'): page.locator('#v-train button.skew:visible').first.click()
    page.wait_for_selector('#session', state='visible'); page.wait_for_timeout(500)
    t = page.inner_text('#session'); page.click('#sb-back'); page.wait_for_timeout(400)
    return t
def open_settings(page):
    open_more(page); page.wait_for_timeout(300)
    open_fold(page, '#lang-list'); page.wait_for_selector('#lang-list', state='visible')
def back_in(page):
    # after a reload the harness' #home hash shows Home first (the new menus open the page you were on): step into the app again
    if OLD_MENUS:
        page.wait_for_selector('#v-home, #v-train', state='visible')
        if page.is_visible('#v-home'):
            try: page.click('#hm-train', timeout=4000)
            except Exception: pass
    else: page.wait_for_selector('#tab-train', state='visible'); page.click('#tab-train')
    page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(500)

# the dictionary files carry the names to leave alone
for code in ('nl', 'es', 'de', 'fr', 'it'):
    d = json.load(open('%s/i18n/%s.json' % (REPO, code)))
    nm = d.get('__names', [])
    check('%s: the dictionary lists the library names (not the one that is also a screen label)' % code, len(nm) == 303 and 'Pull-up' in nm and 'Cable Y-raise' not in nm and all(isinstance(x, str) for x in nm), len(nm))

with browse() as pw:
    # ---- French: English names by default, the rest of the screen translated
    be = Backend(); seed(be)
    def fr(page):
        page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(500)
        t = page.evaluate
        check('by default exercise names are not translated', t("window.YC_I18N.t('Barbell bench press')") is None and t("window.YC_I18N.t('Pull-up')") is None)
        check('the rest of the interface still is', t("window.YC_I18N.t('Chest')") == 'Pectoraux' and 'entraînement' in page.inner_text('#tabs-nav').lower(), page.inner_text('#tabs-nav'))
        check('the switch is off', t("window.YC_I18N.exercises()") is False)
        txt = exercise_text(page)
        check('your exercises show their English names', 'pull-up' in txt.lower() and 'barbell bench press' in txt.lower() and 'my own move' in txt.lower() and 'traction' not in txt.lower() and 'développé couché à la barre' not in txt.lower(), txt[:300])
        open_settings(page); page.locator('#lang-ex').scroll_into_view_if_needed()
        check('Settings shows the switch, in French, off', vis(page, '#lang-ex') and not page.is_checked('#lang-ex') and 'Traduire les noms des exercices' in page.inner_text('#lang-ex-row'), page.inner_text('#lang-ex-row'))
        # switch it on: the page reloads and the names are French
        with page.expect_navigation(): page.click('#lang-ex')
        back_in(page)
        check('it is kept on this device', page.evaluate("localStorage.getItem('yc-lang-ex')") == '1' and page.evaluate("window.YC_I18N.exercises()") is True)
        check('and now names are translated', page.evaluate("window.YC_I18N.t('Barbell bench press')") == 'Développé couché à la barre' and page.evaluate("window.YC_I18N.t('Pull-up')") == 'Traction')
        txt = exercise_text(page)
        check('your exercises show French names, your own stays as you wrote it', 'traction' in txt.lower() and 'développé couché à la barre' in txt.lower() and 'my own move' in txt.lower(), txt[:300])
        open_settings(page); page.locator('#lang-ex').scroll_into_view_if_needed()
        check('the switch is on', page.is_checked('#lang-ex'))
        with page.expect_navigation(): page.click('#lang-ex')
        back_in(page)
        check('switched off again: English names, kept', page.evaluate("localStorage.getItem('yc-lang-ex')") == '0' and page.evaluate("window.YC_I18N.t('Pull-up')") is None)
        check('no horizontal overflow on a phone', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, fr, 'French', width=390, lang='fr')

    # ---- Dutch: the same, and a library name that Dutch does translate
    be = Backend(); seed(be)
    def nl(page):
        page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(500)
        check('nl: off by default', page.evaluate("window.YC_I18N.t('Barbell bench press')") is None and page.evaluate("window.YC_I18N.t('Chest')") == 'Borst')
        page.evaluate("localStorage.setItem('yc-lang-ex', '1')"); page.reload(); back_in(page)
        check('nl: on gives the Dutch name', page.evaluate("window.YC_I18N.t('Barbell bench press')") == 'Bankdrukken met barbell')
    session_ok(pw, be, nl, 'Dutch', width=390, lang='nl')

    # ---- English: nothing to switch
    be = Backend(); seed(be)
    def en(page):
        page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(300)
        open_settings(page); page.wait_for_selector('#lang', state='visible')
        check('in English the switch is not shown', not vis(page, '#lang-ex-row'))
    session_ok(pw, be, en, 'English', width=390, lang='en')
    # ---- search finds an exercise by its English and its translated words, whatever the switch says (a German typing Brust or Kreuzheben)
    for ex_on in (None, '1'):
        be = Backend(); seed(be)
        def de_search(page, ex_on=ex_on):
            page.goto(BASE)
            if ex_on: page.evaluate("localStorage.setItem('yc-lang-ex', '1')"); page.goto(BASE)
            page.wait_for_timeout(600)
            page.click('#tab-settings'); page.click('#more-exercises'); page.wait_for_selector('#xl-search', state='visible', timeout=8000); page.wait_for_timeout(400)
            def n(q):
                page.fill('#xl-search', q); page.wait_for_timeout(250)
                return int((page.inner_text('#xl-count').strip() or '0').split()[0])
            tag = 'German, names ' + ('translated' if ex_on else 'English')
            check(tag + ': "Kreuzheben" and "deadlift" find the same exercises', n('kreuzheben') == n('deadlift') > 0, (n('kreuzheben'), n('deadlift')))
            check(tag + ': "Brust" finds the chest exercises, as "chest" does', n('brust') == n('chest') > 0, (n('brust'), n('chest')))
            check(tag + ': accents can be left out ("bankdrucken")', n('bankdrucken') == n('bankdrücken') > 0, (n('bankdrucken'), n('bankdrücken')))
        session_ok(pw, be, de_search, 'German search', width=390, lang='de')
    no_outside_requests()
done()
