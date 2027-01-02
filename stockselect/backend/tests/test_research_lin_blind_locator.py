"""定位器的邊界、資料隔離、暫停恢復及已封存摘要。"""
import research  # noqa: F401
import csv
import json
import tempfile
import unittest
from pathlib import Path

import research_lin_blind_locator as loc
import research_lin_blind_locator_report as report


class LocatorTest(unittest.TestCase):
    def test_words(self):
        self.assertEqual(loc.tags('頸 線 123 圆弧底、前 高'),['直接','形態','位置'])
        self.assertEqual(loc.tags('ｗ底 颈线 突破回测'),['直接','形態','位置'])
        self.assertEqual(loc.tags('突破之後再回測'),[])

    def test_intervals(self):
        self.assertEqual(loc.merge([0,0,120,241]),[[0,180],[181,301]])
        self.assertEqual(loc.merge([]),[])
        index = {'v':dict(hits={(100,'直接')},readable=True)}
        cases = [dict(video=v,second=t,case=i,purpose='底部壓力')
                 for i,(v,t) in enumerate([('v',40),('v',160),('v',161),('x',100)])]
        totals, rows = report.evaluate(index,cases)
        self.assertEqual([r['found'] for r in rows if r['plan']=='直接'],[1,1,0,0])
        self.assertEqual((totals[0]['cases'],totals[0]['readable'],totals[0]['found']),(4,3,2))

    def test_incremental_masked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            names = ['lin_said/abc12345678.json','lin_caps/abc12345678.en-orig.json3','lin_said/abc12345679.json']
            values = [[[100,'頸線 9876.5432']],dict(events=[dict(tStartMs=100900,
                      segs=[dict(utf8='颈'),dict(utf8='线 9876.5432')])]),[[0,'沒有相關詞']]]
            for name,value in zip(names,values):
                (root/name).parent.mkdir(exist_ok=True)
                (root/name).write_text(json.dumps(value),encoding='utf8')
            def stamps():
                return {k:[(root/k).stat().st_size,(root/k).stat().st_mtime_ns] for k in names}
            (root/'pending.json').write_text(json.dumps(dict.fromkeys(names)),encoding='utf8')
            def process(batch=80):
                loc.update(stamps(),lambda:None,root,root,batch)
                return json.loads((root/'locator.json').read_text(encoding='utf8'))['files']
            self.assertEqual(len(process(1)),1)
            rows = process()
            self.assertEqual(len(rows),3)
            self.assertEqual(loc.videos(rows)['abc12345678']['hits'],{(100,'直接')})
            for name in ('review.csv','locator.json'):
                self.assertNotIn('9876.5432',(root/name).read_text(encoding='utf-8-sig'))
            with (root/'review.csv').open(encoding='utf-8-sig') as f:
                review = list(csv.reader(f))
            self.assertEqual(len(review),3)
            self.assertEqual(review[1][2:],['100','40-160'])
            self.assertIn('未定位',review[2][1])
            stamp = (root/'locator.json').stat().st_mtime_ns
            process()
            self.assertEqual(stamp,(root/'locator.json').stat().st_mtime_ns)
            (root/names[2]).write_text('bad',encoding='utf8')
            self.assertEqual(process()[names[2]]['status'],'待查格式')
            (root/names[2]).write_text('[[10,"前高"]]',encoding='utf8')
            with self.assertRaises(InterruptedError):
                loc.update(stamps(),lambda:(_ for _ in ()).throw(InterruptedError()),root,root)
            self.assertEqual(process()[names[2]]['hits'],[[10,'位置']])

    def test_frozen(self):
        with (loc.OUT/'summary.csv').open(encoding='utf-8-sig') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows),25)
        self.assertEqual([int(r['found']) for r in rows if r['group']=='全部'],[17,4,2,18,18])
        self.assertEqual([int(r['cases']) for r in rows if r['group']=='各影片首張'],[41]*5)
        with (loc.OUT/'audit.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual([r['差異'] for r in csv.DictReader(f)],['0']*4)
