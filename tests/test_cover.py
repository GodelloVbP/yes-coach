"""cover.py's bulk helpers must give exactly what the per-character loops they replaced gave. Run: python tests/test_cover.py"""
import sys, random, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'e2e'))
import cover

def ref_or(a, b):
    out = bytearray(a)
    for i, v in enumerate(b):
        if v: out[i] = 1
    return bytes(out)

def ref_lines(text, cov):
    res, pos = set(), 0
    for line in text.split('\n'):
        end = pos + len(line)
        t = line.strip()
        if len(t) >= cover.MIN_LEN:
            body = [i for i in range(pos, end) if not text[i].isspace()]
            if body and sum(cov[i] for i in body) * 2 > len(body): res.add(cover._h(t))
        pos = end + 1
    return res

def samples():
    """400 seeded texts (half free-form with unicode and CRLF, half indented code-like lines) with two random coverage arrays each."""
    rnd = random.Random(7)
    alphabet = 'ab  \t  é€x;(){}\r\n\n'
    for n in range(400):
        text = ''.join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 300))) if n % 2 else '\n'.join(
            '  ' + ''.join(rnd.choice('abc de;') for _ in range(rnd.randint(0, 30))) + ' ' for _ in range(rnd.randint(0, 20)))
        p = rnd.random()
        yield n, text, bytearray(1 if rnd.random() < p else 0 for _ in text), bytearray(1 if rnd.random() < p else 0 for _ in text)

class CoverBulkHelpers(unittest.TestCase):
    def test_or_matches_per_byte_loop(self):
        for n, text, cov, other in samples():
            with self.subTest(n=n):
                self.assertEqual(cover._or(cov, other), ref_or(cov, other))

    def test_ran_lines_matches_per_character_loop(self):
        for n, text, cov, _ in samples():
            with self.subTest(n=n):
                self.assertEqual(cover._ran_lines(text, cov), ref_lines(text, cov))

    def test_samples_exercise_both_outcomes(self):
        """The comparison above proves nothing if every sample gives an empty set."""
        hits = [len(cover._ran_lines(text, cov)) for _, text, cov, _ in samples()]
        self.assertTrue(any(hits), 'no sample had a line that ran')
        self.assertTrue(any(h == 0 for h in hits), 'every sample had a line that ran')

    def test_ran_lines_majority_rule(self):
        line = 'abcdefghijkl'  # MIN_LEN characters, none of them space
        self.assertEqual(len(line), cover.MIN_LEN)
        h = cover._h(line)
        half = bytearray([1] * 6 + [0] * 6)
        more = bytearray([1] * 7 + [0] * 5)
        self.assertEqual(cover._ran_lines(line, half), set(), 'exactly half is not more than half')
        self.assertEqual(cover._ran_lines(line, more), {h})

    def test_ran_lines_ignores_short_lines(self):
        line = 'abcdefghijk'  # one under MIN_LEN
        self.assertEqual(cover._ran_lines(line, bytearray([1] * len(line))), set())

    def test_ran_lines_empty_text(self):
        self.assertEqual(cover._ran_lines('', bytearray()), set())

    def test_or_keeps_length_and_flags(self):
        self.assertEqual(cover._or(bytearray(b'\x00\x01\x00\x01'), bytearray(b'\x00\x00\x01\x01')), b'\x00\x01\x01\x01')
        self.assertEqual(cover._or(bytearray(), bytearray()), b'')

if __name__ == '__main__':
    unittest.main()
