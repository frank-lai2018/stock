"""盲測前舊圖對照。從原始標價與封存逐圖表獨立檢查，不使用新樣本。"""
import research  # noqa: F401
from collections import Counter
from decimal import Decimal
import csv
import unittest
from statistics import median

import research_lin_blind_baseline as m


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


class BlindBaselineTest(unittest.TestCase):
    def test_same_video(self):
        a = dict(case='9',stock='1111',shown='2026-07-01',video='v',second='92')
        b = dict(a,case='10',second='8')
        c = dict(a,case='11',stock='2222')
        self.assertEqual(m.split([a,c,b]),([b,c],[a]))

    def test_originals(self):
        cases = read(m.OUT/'cases.csv')
        self.assertEqual(len(cases),63)
        self.assertEqual(len(set(x['stock'] for x in cases)),43)
        self.assertEqual(sum(int(x['same_date_multiple_videos']) for x in cases),0)
        self.assertEqual([x['case'] for x in cases if not x['consensus']],['40'])
        self.assertEqual([x['stock'] for x in cases if x['first_bottom']=='0'
                          and x['consensus_hit']=='1'],['6213','2303','2454'])
        self.assertEqual([x['stock'] for x in cases if x['first_bottom']=='1'
                          and x['first']=='0'],['4979','2327'])

    def test_recalculate(self):
        cases = read(m.OUT/'cases.csv')
        originals = {x['case']:x for x in read(m.ROOT/'lin_round128/verified_cases.csv')}
        summaries = read(m.OUT/'summary.csv')
        self.assertEqual(len(summaries),27)
        def key(row):
            v = originals[row['case']]
            return v['shown'],v['video'],int(v['second']),int(v['case'])
        ordered = sorted(cases,key=key)
        self.assertEqual(cases,ordered)
        all_first = {x['stock']:x for x in reversed(ordered)}
        for s in summaries:
            rows = [x for x in ordered if s['group']=='全部' or x['purpose']==s['group']]
            first = {x['stock']:x for x in reversed(rows)}
            heads = sorted(first.values(),key=key)
            subset = {'逐圖':rows,'首次':heads,'重複':[x for x in rows if x not in heads],
                      '首次前30':heads[:30],'全體先去重':[x for x in rows if all_first[x['stock']]==x]}[s['sample']]
            weights = Counter(x['stock'] for x in subset)
            errors, hits = [],[]
            for x in subset:
                p = x[s['method']]
                if p:
                    target = Decimal(originals[x['case']]['verified_level'])
                    err = round(abs(Decimal(p)-target)*100/target,9)
                    errors.append(float(err))
                    if err<=1:
                        hits.append(x['stock'])
            self.assertEqual([int(s[k]) for k in ('n','stocks','drawn','hits')],
                             [len(subset),len(weights),len(errors),len(hits)])
            self.assertEqual(float(s['pct']),round(len(hits)*100/len(subset),3))
            self.assertEqual(float(s['equal_pct']),round(sum(100/weights[x] for x in hits)/len(weights),3))
            self.assertEqual(float(s['median_error']),round(median(errors),3))

    def test_empty(self):
        for row in m.summary('空','空',[]):
            self.assertIsNone(row['pct'])
            self.assertIsNone(row['equal_pct'])
            self.assertIsNone(row['median_error'])
