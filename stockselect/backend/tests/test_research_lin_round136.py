"""第 136、137 輪：支撐候選、舊壓力重新有效、隨機對照與核對紀錄。"""
import research  # noqa: F401
import inspect
import unittest

import research_lin_round136 as m
import research_lin_round137 as n


def flat(size, **change):
    bars = [[f'{i:03d}',95.,97.,93.,95.] for i in range(size)]
    for i,x in change.items():
        bars[int(i[1:])][1:] = x
    return [tuple(b) for b in bars]


class SupportTests(unittest.TestCase):
    def test_fresh_low_needs_no_right_side(self):
        bars = flat(30,b29=(90,92,80,91))
        pred,_ = m.draw(bars,'week')
        self.assertEqual(pred['pull'],80)
        self.assertNotEqual(pred['low'],80)

    def test_two_lows_agree(self):
        self.assertEqual(m.vote({1:(100,),2:(100.5,),3:(80,)},110),100.5)      # 同票數時取離收盤近的
        self.assertIsNone(m.vote({1:(100,),2:(80,)},110))

    def test_random_control(self):
        self.assertAlmostEqual(m.tail([.5,.5],1),.75)
        self.assertAlmostEqual(m.tail([.2,0,1],2),.2)
        self.assertEqual(m.tail([.3],0),1)

    def test_functions_take_no_level(self):
        for f in (m.draw,n.draw,m.predict,n.predict,m.system):
            self.assertFalse({'level','purpose','stock'}&set(inspect.signature(f).parameters))

    def test_system_lines_restore_repository(self):
        from app.services import stock
        before = stock.repository
        bars = flat(40,b10=(95,97,80,95),b20=(95,97,80.5,95),b30=(95,120,93,95))
        got = m.system(bars,'day')
        self.assertIs(stock.repository,before)
        self.assertEqual((got['sys_neck'],got['sys_near'],got['sys_res']),(93,93,97))     # 系統選碰最多次的平盤價，不選只碰一次的 120 和 80


class ReactionTests(unittest.TestCase):
    def test_rejected_again_counts(self):
        bars = flat(40,b5=(95,100,93,95),b20=(97,99.5,93,98),b21=(95,96,92,94))
        seen,broken,live = n.history(bars,5,2,26)
        self.assertEqual((seen,broken,live),([5,20],None,True))

    def test_touch_without_fall_is_no_reaction(self):
        bars = [(d,98.,99.,97.5,98.) for d,*_ in flat(40)]
        bars[5] = ('005',98.,100.,97.5,98.)
        self.assertEqual(n.history(bars,5,2,26)[0],[5])

    def test_broken_then_revived(self):
        up = {f'b{i}':(103,104,102.5,103) for i in range(10,15)}
        bars = flat(40,b5=(95,100,93,95),**up)
        seen,broken,live = n.history(bars,5,2,26)
        self.assertEqual((broken,live),(11,False))
        bars = flat(40,b5=(95,100,93,95),**up,b25=(97,100,94,98))
        self.assertEqual(n.history(bars,5,2,26),([5,25],None,True))


class RecordTests(unittest.TestCase):
    def test_results(self):
        a = {(r['group'],r['method']):r for r in m.prior.read(m.OUT/'summary.csv')}
        b = {(r['group'],r['method']):r for r in m.prior.read(n.OUT/'summary.csv')}
        self.assertEqual([a['支撐全部',k]['hits'] for k in ('support','pull','sys_neck','sys_near')],['1','8','2','6'])
        self.assertEqual([b['底部壓力',k]['hits'] for k in ('react','consensus','sys_res')],['11','9','1'])
        self.assertLessEqual(float(b['底部壓力','react']['random_chance']),.05)

    def test_audit(self):
        for out in (m.OUT,n.OUT):
            got = {r['item']:float(r['value']) for r in m.prior.read(out/'audit.csv')}
            self.assertEqual(got['不同'],0)
            self.assertLess(got['隨機機會與二十萬次模擬最大差'],.005)


if __name__=='__main__':
    unittest.main()
