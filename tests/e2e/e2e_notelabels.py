"""Every note says what it belongs to: the exercise note (every workout), a note about an exercise in this workout, and the note of the whole
workout, each with its own look. A note from an earlier workout says when it was written."""
from harness import *

BACK = days_ago(5)
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
BACK_TXT = '%d %s' % (int(BACK[8:10]), MON[int(BACK[5:7]) - 1])
TODAY_TXT = '%d %s' % (int(TODAY[8:10]), MON[int(TODAY[5:7]) - 1])

def seed(be, my_note=None):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press', **({'my_note': my_note} if my_note else {}))
    seed_template(be, 'a', 'Upper A', [item('bench', 1, 3, '10', '2026-01-01', 60)], kind='Other', focus='', weekday=WEEKDAY)
    seed_doc(be, 'yc/notes/%s_bench' % BACK, {'text': 'Right shoulder clicked on the last rep', 'about': 'bench', 'about_label': 'Bench press', 'date': BACK, 'at': BACK + 'T10:00:00Z', 'status': 'new'})

def open_day(page): start_workout(page, settle=400)

with browse() as pw:
    be = Backend(); seed(be, my_note='Seat on 4, narrow grip')
    def s1(page):
        open_day(page)
        ex = page.locator('.ex').first
        stick = ex.locator('.ex-stick .nt-tag')
        check('the exercise note says it stays with the exercise, in every workout', stick.is_visible() and 'Stays with Bench press, shown in every workout' in stick.inner_text() and 'exercise note' in stick.inner_text().lower(), stick.inner_text())
        last = ex.locator('.ex-lastnote').inner_text()
        check('a note from an earlier workout says when', ('note from %s' % BACK_TXT.lower()) in last.lower() and 'Right shoulder clicked' in last, last)
        check('one button opens the notes and asks which one', ex.get_by_role('button', name='Note about Bench press', exact=True).count() == 1)
        ex.get_by_role('button', name='Note about Bench press', exact=True).click(); ex.get_by_role('button', name='Note about Bench press, this workout only').click(); page.wait_for_timeout(300)
        today = ex.locator('.notebox.nt-in-ex .nt-tag')
        check('the note about the exercise in this workout says so', today.is_visible() and 'this workout' in today.inner_text().lower() and 'About Bench press, today only' in today.inner_text(), today.inner_text())
        day = page.locator('.sess-foot .notebox.nt-in-day .nt-tag')
        if LOOK2: check('the note at the foot is called Workout note, with one label', 'workout note' in page.inner_text('.sess-foot').lower() and page.is_visible('#note-general') and day.is_hidden())
        else: check('the workout note says it is the whole workout, with the day and date', day.is_visible() and 'whole workout' in day.inner_text().lower() and ('Upper A · %s' % TODAY_TXT) in day.inner_text(), day.inner_text())
        chip = lambda sel: page.evaluate("(s) => { const c = getComputedStyle(document.querySelector(s)); return c.backgroundColor; }", sel)
        a, b, c = chip('.ex-stick .nt-tag .chip'), chip('.nt-in-ex .nt-tag .chip'), chip('.nt-in-day .nt-tag .chip')
        check('three notes, three looks (orange, outlined, solid blue)', len({a, b, c}) == 3, (a, b, c))
    session_ok(pw, be, s1, width=390)

    be = Backend(); seed(be)
    def s2(page):
        open_day(page)
        check('no exercise note yet: no label, and the one note button is there', page.locator('.ex-stick .nt-tag').is_hidden() and page.locator('.ex-note-btn').first.is_visible())
    session_ok(pw, be, s2, 'empty', width=390)

    be = Backend(); seed(be, my_note='Seat on 4')
    def s3(page):
        open_day(page)
        t = page.locator('.ex-stick .nt-tag').inner_text()
        check('Dutch: the labels are translated', 'oefeningnotitie' in t.lower() and 'bij elke training zichtbaar' in t, t)
        check('Dutch: the workout note label too', 'hele training' in page.locator('.nt-in-day .nt-tag').inner_text().lower(), page.locator('.nt-in-day .nt-tag').inner_text())
    session_ok(pw, be, s3, 'nl', width=390, lang='nl')
done()
