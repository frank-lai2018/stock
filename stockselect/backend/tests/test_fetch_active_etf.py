"""主動 ETF 持股抓取：官網拒絕時立刻停手；停擺後恢復要把中間的持股日全部補回。"""
from contextlib import redirect_stdout
from datetime import date, timedelta
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import build_etf_flow
import fetch_active_etf as etf

DAYS = [d for d in (date(2026, 11, 2) + timedelta(days=n) for n in range(60)) if d.weekday() < 5]   # 44 個平日
FUND = etf.Fund("00400A", "國泰", "cathay", "EA", "主動國泰動能高息")
OTHER = etf.Fund("00499A", "國泰", "cathay", "EB", "同一家的另一檔")


class FetchActiveEtfTest(unittest.TestCase):
    def run_group(self, stored, funds=(FUND,), **adapter):
        """跑一家投信（不碰網路與資料庫）；回傳 (各檔新入庫的日期, log)。adapter 覆寫國泰抓取器的方法。"""
        conn = MagicMock()
        cur = conn.cursor.return_value.__enter__.return_value
        cur.fetchall.return_value = [(d,) for d in stored]
        args = SimpleNamespace(delay=0, dry_run=False, dsn="test", refetch=False, raw_root="", backfill=False, since=None, gap_days=10)
        with patch("psycopg2.connect", return_value=conn), patch.object(etf.time, "sleep"), patch.object(etf, "store"), \
                patch.multiple(etf.Cathay, min_delay=0, **adapter), redirect_stdout(io.StringIO()) as shown:
            return etf.run_group("cathay", list(funds), args, DAYS, {}), shown.getvalue()

    def refill(self, stored):
        """官網正常時會補哪些持股日。"""
        page = lambda fund, d: (dict(as_of=d), b"", "xlsx", "url")
        return self.run_group(stored, fetch=lambda self, fund, d: page(fund, d), fetch_latest=lambda self, fund: None)[0]["00400A"]

    def test_refusal_stops_everything_for_that_issuer(self):
        with patch.object(etf.requests.Session, "request", return_value=SimpleNamespace(status_code=403)) as request:
            added, shown = self.run_group(DAYS[:20], funds=(FUND, OTHER))
        self.assertEqual(request.call_count, 1)                 # 不重試、不試其他日期、不試同一家的另一檔
        self.assertEqual(added, {"00400A": [], "00499A": []})
        self.assertEqual(shown.count("官網拒絕程式讀取"), 1)
        self.assertNotIn("還沒公布", shown)

    def test_other_errors_are_retried_and_do_not_block_the_rest(self):
        with patch.object(etf.requests.Session, "request", return_value=SimpleNamespace(status_code=502)) as request:
            _, shown = self.run_group(DAYS[:-2])
        self.assertEqual(request.call_count, 9)                 # 兩個缺的日期加上最新一份，各試三次
        self.assertEqual(shown.count("HTTP 502"), 3)

    def test_recovery_refills_every_day_since_the_last_holding(self):
        self.assertEqual(self.refill(DAYS[:20]), DAYS[20:])     # 停了 24 天，比平常回頭檢查的 10 天長
        self.assertEqual(self.refill(DAYS[:36] + DAYS[37:]), [DAYS[36]])
        self.assertEqual(self.refill([]), DAYS[-10:])           # 新加入的 ETF 仍只補近 10 天，歷史用 --backfill

    def test_long_refill_recomputes_all_flows_of_that_etf(self):
        def flows(days):
            conn = MagicMock()
            cur = conn.cursor.return_value.__enter__.return_value
            cur.fetchone.return_value = (DAYS[0],)
            cur.fetchall.side_effect = [[(d,) for d in DAYS], []]
            with patch("psycopg2.connect", return_value=conn), patch.object(etf, "sync_funds"), \
                    patch.object(etf, "run_group", return_value={"00400A": DAYS[:days], "00981A": DAYS[:1]}), \
                    patch.object(build_etf_flow, "run") as run, \
                    patch("sys.argv", ["fetch_active_etf.py", "--dsn", "postgresql://test@localhost/test", "--etf", "00400A"]), \
                    redirect_stdout(io.StringIO()):
                etf.main()
            return [(call.kwargs["etf_ids"], call.kwargs["full"]) for call in run.call_args_list]
        self.assertEqual(flows(build_etf_flow.RECENT), [(["00400A"], False)])
        self.assertEqual(flows(build_etf_flow.RECENT + 1), [(["00400A"], True), (["00400A"], False)])


if __name__ == "__main__":
    unittest.main()
