"""Remove / Replace on an exercise card: the confirm opens under the title (above the Target block), offers Remove, Keep and Replace; Replace
opens the exercise list in the same place and swaps the exercise in that spot for today only, with one Undo."""
import re
from harness import *

def seed(be):
    seed_root(be)
    for k, nm in (('a', 'Bench press'), ('b', 'Row'), ('c', 'Squat'), ('d', 'Curl')): seed_exercise(be, k, nm)
    seed_template(be, 'a', 'Upper A', [item(k, i, 3, '10', '2026-01-01', 60, target='60', note='Shoulders down' if k == 'b' else None) for i, k in enumerate('abcd')], kind='Other', focus='', weekday=WEEKDAY)
def names(page): return [t.strip().split('\n')[0].lower() for t in page.locator('.fchip').all_inner_texts()]

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        start_workout(page, 'a', 'text=Start Upper A', 400)
        page.locator('.fchip').nth(1).click(); page.wait_for_selector('#f-b_1-load', state='visible'); page.wait_for_timeout(300)
        check('four exercises, Row second', [n[:3] for n in names(page)] == ['ben', 'row', 'squ', 'cur'], names(page))
        card = page.locator('.ex:not(.off)').first
        top = lambda: page.evaluate("document.querySelector('.ex:not(.off) .ex-brief').getBoundingClientRect().top")
        before = top(); card.locator('.ex-menu-btn').click(); page.wait_for_timeout(250)
        check('the … menu opens over the card and moves nothing', card.locator('.ex-menu').is_visible() and abs(top() - before) < 1, (before, top()))
        page.mouse.click(200, 700)
        check('a tap elsewhere closes the menu', until(lambda: not card.locator('.ex-menu').is_visible()) and card.locator('.ex-menu-btn').get_attribute('aria-expanded') == 'false')
        card.locator('.ex-menu-btn').click(); page.keyboard.press('Escape')
        check('Escape closes it too', until(lambda: not card.locator('.ex-menu').is_visible()))
        card.locator('.ex-menu-btn').click(); card.locator('.ex-x').click(); page.wait_for_selector('.ex:not(.off) .ex-rm:not([hidden])')
        g = page.evaluate("""() => { const c = document.querySelector('.ex:not(.off)'); const r = c.querySelector('.ex-rm').getBoundingClientRect(); const b = c.querySelector('.ex-brief').getBoundingClientRect(); const h = c.querySelector('.ex-head').getBoundingClientRect();
            return { rmTop: r.top, rmBottom: r.bottom, briefTop: b.top, headBottom: h.bottom }; }""")
        check('the confirm opens under the title', abs(g['rmTop'] - g['headBottom']) < 40, g)
        check('and above the Target / Last time block, not under it', g['rmBottom'] <= g['briefTop'] + 1, g)
        btns = card.locator('.ex-rm button').all_inner_texts()
        check('Remove, Keep and Replace', [b.strip().lower() for b in btns] == ['remove', 'keep', 'replace'], btns)
        card.locator('.ex-rm button:has-text("Keep")').click()
        check('Keep closes it and keeps the exercise', until(lambda: card.locator('.ex-rm').is_hidden()) and names(page)[1].startswith('row'))

        # Replace
        card.locator('.ex-menu-btn').click(); card.locator('.ex-x').click(); page.wait_for_selector('.ex:not(.off) .ex-rm:not([hidden])')
        card.locator('.ex-rm button:has-text("Replace")').click()
        check('Replace opens the exercise list, under the title', until(lambda: card.locator('.ex-replace-pk .pk-search').is_visible()))
        top = lambda sel: page.evaluate("(s) => document.querySelector('.ex:not(.off) ' + s).getBoundingClientRect().top", sel)
        check('the list sits above the Target block too', top('.ex-replace-pk') < top('.ex-brief'), (top('.ex-replace-pk'), top('.ex-brief')))
        card.locator('.ex-replace-pk .pk-search').fill('lateral raise'); page.wait_for_timeout(500)
        card.locator('.ex-replace-pk .pk-item:visible').first.locator('.pk-go').click()
        check('Row is replaced by the pick, in the same spot', until(lambda: [n[:3] for n in names(page)] == ['ben', 'lat', 'squ', 'cur']), names(page))
        check('and says so, with Undo', 'Replaced Row with' in page.inner_text('#toast-text') and page.is_visible('#toast-undo'), page.inner_text('#toast-text'))
        day = lambda: doc(be, 'yc/sessions/' + TODAY) or {}
        check('the day is changed, the plan is not', until(lambda: (day().get('skipped') or {}).get('b') is True and any(v for v in (day().get('added') or {}).values())) and [i['ex'] for i in doc(be, 'yc/templates/a')['items']] == list('abcd'), day())
        check('the new exercise has the same number of rows as Row had', page.locator('.ex:not(.off) .set').count() == 3, page.locator('.ex:not(.off) .set').count())
        page.click('#toast-undo')
        check('Undo brings Row back in its place and takes the pick out', until(lambda: [n[:3] for n in names(page)] == ['ben', 'row', 'squ', 'cur']), names(page))

        # a pick that is already in the workout
        page.locator('.fchip').nth(1).click(); page.wait_for_timeout(300)
        card = page.locator('.ex:not(.off)').first
        card.locator('.ex-menu-btn').click(); card.locator('.ex-x').click(); page.wait_for_selector('.ex:not(.off) .ex-rm:not([hidden])')
        card.locator('.ex-rm button:has-text("Replace")').click(); page.wait_for_selector('.ex:not(.off) .ex-replace-pk .pk-search')
        card.locator('.ex-replace-pk .pk-search').fill('squat'); page.wait_for_timeout(500)
        check('your own exercises that are already in today are not offered', card.locator('.ex-replace-pk .pk-item[data-own]').count() == 0, card.locator('.ex-replace-pk .pk-item').all_inner_texts()[:3])
        card.locator('.ex-replace-pk .pk-item').filter(has=page.locator('.pk-name', has_text=re.compile(r'^Squat$'))).first.locator('.pk-go').click()
        check('an exercise that is already in today is refused in plain words', until(lambda: 'already in today' in page.inner_text('#toast-text')), page.inner_text('#toast-text'))
        check('and nothing changed', [n[:3] for n in names(page)] == ['ben', 'row', 'squ', 'cur'], names(page))

        # Remove still works
        card = page.locator('.ex:not(.off)').first
        if card.locator('.ex-rm').count() == 0 or card.locator('.ex-rm').get_attribute('hidden') is not None:  # hidden while it eases shut counts as shut
            card.locator('.ex-menu-btn').click(); card.locator('.ex-x').click(); page.wait_for_selector('.ex:not(.off) .ex-rm:not([hidden])')
        card.locator('.ex-rm button:has-text("Remove")').click()
        check('Remove still removes', until(lambda: [n[:3] for n in names(page)] == ['ben', 'squ', 'cur'] and 'Removed Row' in page.inner_text('#toast-text')), names(page))
    session_ok(pw, be, s1, width=390)

    be = Backend(); seed(be)
    def s3(page):
        page.wait_for_selector('#today-card .skew', timeout=8000); page.locator('#today-card .skew').first.click()
        page.wait_for_selector('.ex:not(.off) .ex-menu-btn', timeout=8000)
        page.locator('.ex:not(.off) .ex-menu-btn').click(); page.locator('.ex:not(.off) .ex-x').click(); page.wait_for_selector('.ex:not(.off) .ex-rm:not([hidden])')
        t = page.locator('.ex:not(.off) .ex-rm').inner_text().lower()
        check('Dutch: the choices are translated', 'vervang' in t and 'houden' in t or 'laten' in t, t)
    session_ok(pw, be, s3, 'nl', width=390, lang='nl')
done()
