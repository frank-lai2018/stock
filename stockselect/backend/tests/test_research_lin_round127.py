import research  # noqa: F401
import json
import re
import unittest
from statistics import median

import research_lin_round127 as r
from research_lin_round127_audit import independent


class DrawingTests(unittest.TestCase):
    def test_week_at_cutoff_ignores_friday(self):
        data = {'2026-12-21': (25, 30, 20, 27, 27),
                '2026-12-22': (27, 29, 17, 21, 21),
                '2026-12-25': (90, 91, 3, 90, 30)}
        self.assertEqual(r.chart(data, '2026-12-22', 'week'), [('2026-12-22', 25, 30, 17, 21)])
        self.assertEqual(r.chart(data, '2026-12-24', 'week'), [])
        self.assertEqual(r.chart(data, '2026-12-22', 'week', True),
                         r.chart(data, '2026-12-22', 'week'))

    def test_adjust_at_cutoff(self):
        data = {'2026-12-21': (40, 50, 40, 50, 20), '2026-12-22': (25, 30, 20, 25, 20)}
        self.assertEqual(r.chart(data, '2026-12-22', 'day', True)[0][1:], (20, 25, 20, 25))

    def test_confirmed_pivot_requires_both_sides(self):
        bars = [(str(i), 3, v, 2, 4) for i, v in enumerate([5, 6, 7, 6, 5, 9])]
        peaks = [p for p in r.pivots(bars, 2) if p[1] == 'H']
        self.assertEqual(peaks, [(2, 'H', 7, 4)])

    def test_touch_runs_and_crossing(self):
        touch = ('', 98, 101, 97, 99)
        cross = ('', 98, 103, 97, 102)
        self.assertEqual(r.contacts([touch, touch, cross, touch], 100), (2, 1, 3))
        self.assertEqual(r.contacts([cross, cross], 100), (0, 2, -1))

    def test_hit_boundary(self):
        self.assertTrue(r.hit(297, 300))
        self.assertTrue(r.hit(303, 300))
        self.assertFalse(r.hit(303.01, 300))
        self.assertFalse(r.hit(None, 300))


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = r.read(r.OUT/'lines.csv')
        html = (r.OUT/'practice.html').read_text(encoding='utf8')
        cls.cards = json.loads(html.split('const data=')[1].split(';\nconst $')[0])

    def test_chart_and_answer_separation(self):
        self.assertEqual(len(self.cards), 63)
        for row, card in zip(self.rows, self.cards, strict=True):
            b = card['bars']
            self.assertEqual(len(b), int(row['n']))
            if b:
                self.assertEqual(max(bar[0] for bar in b), row['upto'])
            self.assertEqual(card['level'], row['level'])
            pred, _ = r.draw(b, row['chart'])
            other = independent(b, row['chart'] == 'week', 1.23)
            for key in r.METHODS[:-1]:
                self.assertEqual(pred[key], other[key])
                self.assertEqual(pred[key], float(row[key]) if row[key] else None)

    def test_group_statistics(self):
        groups = r.groups(self.rows)
        summary = r.read(r.OUT/'summary.csv')
        self.assertEqual(len(summary), len(groups)*len(r.METHODS))
        for s in summary:
            rows, key = groups[s['group']], s['method']
            errs = [abs(float(x[key])/float(x['level'])-1)*100 for x in rows if x[key]]
            self.assertEqual(len(rows), int(s['n']))
            self.assertEqual(len(errs), int(s['drawn']))
            self.assertEqual(sum(x <= 1+1e-9 for x in errs), int(s['hits']))
            self.assertAlmostEqual(median(errs), float(s['median_error_pct']), delta=.000501)

    def test_prior_and_new_numbers(self):
        self.assertEqual(sum(int(x['legacy_hit']) for x in r.groups(self.rows)['舊44']), 26)
        self.assertEqual([sum(int(x[k+'_hit']) for x in self.rows) for k in r.METHODS],
                         [4, 8, 1, 4, 1, 6, 41])
        self.assertEqual(sum(x['result'] == '缺資料' for x in self.rows), 2)
        self.assertEqual(sum(x['result'] == '選錯' for x in self.rows), 37)

    def test_anchor_breakdown(self):
        counts = r.read(r.OUT/'anchor_counts.csv')
        self.assertEqual(len(counts), 61)
        self.assertEqual([sum(int(x[k]) for x in counts) for k in ('has_H', 'has_L')], [34, 9])
        for x in counts:
            self.assertEqual(max(x['has_H'], x['has_L']), self.rows[int(x['case'])-1]['oracle_hit'])

    def test_audit_saved(self):
        audit = r.read(r.OUT/'audit.csv')
        self.assertEqual(len(audit), 63)
        self.assertEqual(sum(int(x['fields']) for x in audit), 1512)
        self.assertEqual(sum(int(x['differences']) for x in audit), 0)
        self.assertEqual(sum(int(x['bars']) for x in audit), 11892)

    def test_report_links(self):
        for path in [r.OUT/'design.md', r.OUT.parent/'lin_round127_20270101.md',
                     r.OUT.parent/'lin_neck_reading_20270101.md']:
            for link in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf8')):
                if not link.startswith('https://'):
                    self.assertTrue((path.parent/link.split('#')[0]).is_file(), link)


if __name__ == '__main__':
    unittest.main()
