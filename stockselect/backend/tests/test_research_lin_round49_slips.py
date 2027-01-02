import research  # noqa: F401
from pathlib import Path
import json
import tempfile
import unittest
from unittest import mock
import research_lin_round49_slips as q


def line(text, x, y, high=18, wide=200):
    return dict(text=text,box=[x,y,x+wide,y+high])


class Slips(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir/"text").mkdir()
        (self.dir/"titles.csv").write_text("video,title\nA,講股 2026/1/5 強哥\nB,講股 2026/01/06 強哥\nC,講股 2026/01/07 強哥\n",encoding="utf-8-sig")
        self.patch = [mock.patch.object(q,"TITLES",self.dir/"titles.csv"),mock.patch.object(q,"STREAMS",self.dir/"streams.csv")]
        for p in self.patch:
            p.start()

    def tearDown(self):
        for p in self.patch:
            p.stop()
        self.tmp.cleanup()

    def write(self, video, **slides):
        rows = [dict(slide=f"{video}_{k}",lines=v) for k,v in slides.items()]
        (self.dir/"text"/(video+".json")).write_text(json.dumps(rows,ensure_ascii=False),encoding="utf8")

    def test_days_come_from_titles_and_the_later_list(self):
        self.assertEqual(q.days(),dict(A="2026-01-05",B="2026-01-06",C="2026-01-07"))
        (self.dir/"streams.csv").write_text("video,day\nD,2026-12-24\n",encoding="utf-8-sig")
        self.assertEqual(q.days()["D"],"2026-12-24")

    def test_bubble_takes_only_the_lines_right_below_its_heading(self):
        lines = [line("[林柏錦(特)]",100,50),line("2344華邦電 市價買進",102,72),line("建立基本持股",101,94),
                 line("下一則與它無關",100,160),line("右邊的報價",400,72)]
        self.assertEqual(q.bubbles(lines),[("特","2344華邦電 市價買進建立基本持股")])

    def test_two_messages_on_one_slide_stay_apart(self):
        lines = [line("[林柏錦(特)]",20,50),line("2344華邦電 市價買進",20,70),line("[林柏錦(親)]",330,50),line("2330台積電 市價買進",330,70)]
        self.assertEqual(q.bubbles(lines),[("特","2344華邦電 市價買進"),("親","2330台積電 市價買進")])

    def test_words_without_a_heading_are_kept_but_notices_are_not(self):
        lines = [line("新會員市價買進2344",20,50),line("本課程服務人員請勿買進",20,200),line("今天天氣很好",20,300)]
        self.assertEqual(q.bubbles(lines),[("?","新會員市價買進2344")])

    def test_same_message_again_counts_once_and_keeps_the_first_stream(self):
        slip = [line("[林柏錦(特)]",100,50),line("2344華邦電 新會員市價買進",100,70),line("1/05",300,30)]
        worse = [line("林柏绵(特)",100,50),line("2344華邦電新會昌市價買進",100,70)]
        other = [line("[林柏錦(特)]",100,50),line("2330台積電 新會員市價買進",100,70)]
        self.write("B",s0010=worse)
        self.write("A",s0100=slip)
        self.write("C",s0005=other)
        a,b = q.messages(self.dir,"2026-01-01","2026-01-31")
        self.assertEqual((a["day"],a["slide"],a["times"],a["marks"]),("2026-01-05","A_s0100",2,["1/05"]))
        self.assertEqual((b["code"],b["times"]),(["2330"],1))

    def test_a_message_that_lost_its_buy_words_is_still_listed(self):
        self.write("A",s1=[line("[林柏錦(親)]",100,50),line("4971 IET KY",100,70)])
        self.write("B",s1=[line("今天大跌買到了嗎",100,50)],s2=[line("加碼單放著",100,50)])
        self.assertEqual([e["words"] for e in q.messages(self.dir,"2026-01-01","2026-01-31")],["4971 IET KY","今天大跌買到了嗎","加碼單放著"])

    def test_spoiled_small_messages_leave_a_trace(self):
        self.write("A",s1=[line("[林柏朗(尊]",100,50),line("2455全新市價黄速",100,70)],s2=[line("3440删意 市便背道",10,10)],
                   s3=[line("[林柏錦(特)]",100,50),line("2344華邦電 市價買進",100,70)],s4=[line("華邦電(2344) 收 135元",10,10),line("上市櫃公司",10,40)])
        self.assertEqual(q.traces(self.dir,"2026-01-01","2026-01-31"),
                         [("2026-01-05","A_s1","[林柏朗(尊] / 2455全新市價黄速"),("2026-01-05","A_s2","3440删意 市便背道")])
        self.assertEqual([e["slide"] for e in q.messages(self.dir,"2026-01-01","2026-01-31")],["A_s3"])

    def test_only_streams_of_the_asked_days_are_read(self):
        for v in "ABC":
            self.write(v,s1=[line("[林柏錦(特)]",100,50),line(f"23{ord(v)} 市價買進",100,70)])
        self.assertEqual([e["day"] for e in q.messages(self.dir,"2026-01-06","2026-01-06")],["2026-01-06"])

    def test_neckline_levels_with_misread_characters(self):
        self.write("B",s1=[line("颈線135元",10,10)])
        self.write("A",s1=[line("W底 頸線：135",10,10),line("頭线 97.5元",10,60),line("支撐 88",10,90)])
        self.assertEqual({k:v[:2] for k,v in q.labels(self.dir,"2026-01-01","2026-01-31").items()},{135.0:("2026-01-05","A_s1"),97.5:("2026-01-05","A_s1")})


if __name__=="__main__":
    unittest.main()
