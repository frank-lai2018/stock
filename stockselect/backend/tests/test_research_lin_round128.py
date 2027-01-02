import research  # noqa: F401
import json
import re
import unittest
from statistics import median

import research_lin_round128 as r
from research_lin_round128_audit import independent


class Round128UnitTests(unittest.TestCase):
    def test_empty_upto_returns_no_bars(self):
        data = {'2026-08-07': (494, 498, 473, 488, 488)}
        self.assertEqual(r.chart(data, '', 'week'), [])
        pred, stats = r.draw([], 'week')
        self.assertEqual(stats, {})
        self.assertTrue(all(v is None for v in pred.values()))

    def test_screen_last_bar_substitution(self):
        bars = [('2026-12-18', 290, 352.5, 260.5, 348), ('2026-12-22', 350.5, 420, 350, 411)]
        ver = dict(screen_open='350.50', screen_high='394.50', screen_low='350.00', screen_close='391.00')
        out = r.with_screen_last(bars, ver)
        self.assertEqual(out[0], bars[0])
        self.assertEqual(out[1], ('2026-12-22', 350.5, 394.5, 350.0, 391.0))

    def test_answer_isolation(self):
        bars = [(f'2026-01-{i+1:02d}', 98 + (i % 5), 102 + (i % 4), 95 + (i % 3), 99 + (i % 5)) for i in range(40)]
        a = r.score_bars(bars, 'day', 100.0)
        b = r.score_bars(bars, 'day', 9999.0)
        for m in r.METHODS[:-1]:
            self.assertEqual(a[m], b[m])


class Round128ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verified = r.read(r.OUT / 'verified_cases.csv')
        cls.rows = r.read(r.OUT / 'lines.csv')
        cls.summary = r.read(r.OUT / 'summary.csv')
        cls.changes = r.read(r.OUT / 'changes.csv')
        cls.audit = r.read(r.OUT / 'audit.csv')
        cls.r127 = r.read(r.OLD127 / 'lines.csv')
        html = (r.OUT / 'practice.html').read_text(encoding='utf-8')
        cls.html = html
        cls.cards = json.loads(html.split('const data=')[1].split(';\nconst $')[0])

    def test_timestamp_correction_and_no_future_leak(self):
        self.assertEqual(len(self.rows), 63)
        self.assertEqual(len(self.cards), 63)
        unverified = 0
        for ver, row, card in zip(self.verified, self.rows, self.cards, strict=True):
            b = card['bars']
            self.assertEqual(len(b), int(row['n']))
            if ver['time_status'] == '無法核實':
                unverified += 1
                self.assertEqual(ver['verified_upto'], '')
                self.assertEqual(b, [])
                self.assertEqual(row['line'], '')
                self.assertEqual(row['result'], '無法核實')
            else:
                self.assertLessEqual(ver['verified_upto'], ver['orig_upto'])
                self.assertEqual(max(bar[0] for bar in b), ver['verified_upto'])
        self.assertEqual(unverified, 1)

    def test_purpose_partition_and_counts(self):
        counts = {p: sum(x['purpose'] == p for x in self.rows) for p in r.PURPOSES}
        self.assertEqual(counts, {'底部壓力': 35, '突破回測支撐': 18, '頭部支撐': 10})
        self.assertEqual(sum(counts.values()), 63)

    def test_reconciles_with_round127_original_regime(self):
        for old, now in zip(self.r127, self.rows, strict=True):
            o_line = float(old['line']) if old['line'] else None
            n_line = float(now['orig_line']) if now['orig_line'] else None
            self.assertEqual(o_line, n_line)
            self.assertEqual(int(old['line_hit']), int(now['orig_line_hit']))
        orig_all = {s['method']: int(s['hits']) for s in self.summary if s['regime'] == 'orig' and s['group'] == '全部'}
        self.assertEqual([orig_all[m] for m in r.METHODS], [4, 8, 1, 4, 1, 6, 41])

    def test_independent_engine_agreement(self):
        for row, card in zip(self.rows, self.cards, strict=True):
            b = card['bars']
            pred, _ = r.draw(b, row['chart'])
            other = independent(b, row['chart'] == 'week', float(row['level']))
            for key in r.METHODS[:-1]:
                self.assertEqual(pred[key], other[key])
                self.assertEqual(pred[key], float(row[key]) if row[key] else None)
            self.assertEqual(other['near_H'], int(row['near_H']))
            self.assertEqual(other['near_L'], int(row['near_L']))

    def test_verified_group_statistics(self):
        grp_map = r.groups(self.rows)
        ver_sum = [s for s in self.summary if s['regime'] == 'verified']
        self.assertEqual(len(ver_sum), len(grp_map) * len(r.METHODS))
        for s in ver_sum:
            sub, key = grp_map[s['group']], s['method']
            errs = [abs(float(x[key]) / float(x['level']) - 1) * 100 for x in sub if x[key]]
            self.assertEqual(len(sub), int(s['n']))
            self.assertEqual(len(errs), int(s['drawn']))
            self.assertEqual(sum(x <= 1 + 1e-9 for x in errs), int(s['hits']))
            if errs:
                self.assertAlmostEqual(median(errs), float(s['median_error_pct']), delta=.000501)

    def test_audit_zero_differences(self):
        self.assertEqual(len(self.audit), 63)
        self.assertEqual(sum(int(x['differences']) for x in self.audit), 0)
        self.assertEqual(sum(int(x['fields']) for x in self.audit), 63 * 39)
        self.assertEqual(len(self.changes), 13)

    def test_practice_page_and_links(self):
        self.assertIn('<section id="answer" hidden>', self.html)
        for p in r.PURPOSES:
            self.assertIn(f'value="{p}"', self.html)
        paths = [r.OUT / 'design.md']
        report = r.OUT.parent / 'lin_round128_20270101.md'
        if report.exists():
            paths.append(report)
        for path in paths:
            for link in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf-8')):
                if not link.startswith('https://'):
                    self.assertTrue((path.parent / link.split('#')[0]).is_file(), (path.name, link))


if __name__ == '__main__':
    unittest.main()
