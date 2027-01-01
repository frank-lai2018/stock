import csv
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd

from app import auth
from app.routers.lin_screener import router
from app.services.lin import lin_prediction_daily as job, lin_predictions as p, lin_new_watchlist as nw

DAYS = ["2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31",
        "2027-01-04", "2027-01-05", "2027-01-06"]
NOW = datetime(2027, 1, 7, 21, tzinfo=p.TZ)
URL = "/api/lin-screener/predictions"


def groups():
    return {k: [dict(stock=s, name=s) for s in v] for k, v in
            dict(pocket=["2330", "2454"], leader=["3456"], no_chips=["2454"]).items()}


class Predictions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for obj in (patch("app.repositories.lin.PREDICTIONS", Path(temp.name) / "test.db"),
                    patch.object(p, "history", return_value=[(DAYS[0], "8234")]),
                    patch.object(p, "titled", side_effect=lambda day: {"2454"} | ({"1234"} if day >= DAYS[2] else set())),
                    patch.object(p, "datetime")):
            obj.start()
            self.addCleanup(obj.stop)
        p.datetime.now.return_value = NOW
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[auth.require_auth] = lambda: dict(id=8, role="admin")
        self.api = TestClient(self.app)
        self.addCleanup(self.api.close)

    def submit(self, code, i=1, status=201, **extra):
        body = dict(day=DAYS[i], stock=code, shown="2027-01-07", video="abcdefghijk", second=30, act="buy")
        response = self.api.post(URL + "/slips", json={**body, **extra})
        self.assertEqual(response.status_code, status, response.text)

    def test_snapshot_is_atomic_and_first_write_wins(self):
        self.assertEqual(p.report()["archived"], [])
        with self.assertRaises(ValueError):
            p.freeze(DAYS, {**groups(), "leader": []}, NOW, True)
        self.assertFalse(p.report()["days"])
        self.assertEqual(p.freeze(DAYS, groups(), NOW, False), 1)
        self.assertEqual(p.freeze(DAYS, {**groups(), "leader": groups()["pocket"]}, NOW, True), 0)
        board = self.api.get(URL).json()
        self.assertFalse(board["archived"][0]["genuine"])
        self.assertEqual(board["ranks"], groups())
        self.assertIsNone(board["methods"][0]["rate"])

    def test_nightly_skips_existing_and_falls_back_to_local_titles(self):
        dates = pd.DatetimeIndex(DAYS)
        template = groups()
        def method(key):
            def scan(*args, eligible, **kwargs):
                eligible.update(r["stock"] for r in template[key])
                return {"methods": [{"id": key, "rows": template[key]}]}
            return scan
        def original(*args, eligible, **kwargs):
            eligible.add("2454")
            return template["no_chips"]
        with patch.object(nw, "_load_full_market", return_value={"days": dates}), \
             patch.object(job.lin_streams, "sync", side_effect=TimeoutError) as sync, \
             patch.object(job.nd, "load", return_value=(pd.DataFrame(index=dates, columns=["c"]), {})), \
             patch.object(job.fam, "scan_familiar_stocks", side_effect=method("pocket")), \
             patch.object(nw, "scan_new_stocks", side_effect=method("leader")), \
             patch.object(job, "original", side_effect=original), \
             patch.object(job, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2027, 1, 6, 21, tzinfo=p.TZ)
            job.daily(DAYS[-1])
            job.daily(DAYS[-1])
            sync.assert_called_once()
        archive = p.report()
        self.assertEqual(archive["ranks"], template)
        self.assertTrue(archive["archived"][0]["genuine"])
        self.assertIn("TimeoutError", archive["archived"][0]["warning"])

    def test_frozen_scope_survives_late_sync_and_rerun(self):
        pools = {k: [r["stock"] for r in v] for k, v in groups().items()}
        pools["no_chips"].append("3456")
        ctx = dict(titled=["2330", "2454", "1234"], recent=["2330", "2454"],
                   disclosed=["9876"], pools=pools)
        with self.assertRaises(ValueError):
            p.freeze(DAYS[:1], groups(), NOW, True, context={**ctx, "pools": dict.fromkeys(pools, [])})
        self.assertEqual(p.report()["archived"], [])
        p.freeze(DAYS[:1], groups(), NOW, True, context=ctx)
        p.freeze(DAYS[:1], groups(), NOW, True, context={**ctx, "titled": ["3456"]})
        p.freeze(DAYS, groups(), NOW, True)
        for stock in ("3456", "1234", "9876"):
            self.submit(stock)
        with patch.object(p, "titled", side_effect=AssertionError):
            rows = {r["stock"]: r for r in p.report()["slips"]}
        self.assertEqual(rows["3456"]["group"], "fresh")
        self.assertTrue(rows["3456"]["eligible"]["no_chips"])
        self.assertIsNone(rows["3456"]["positions"]["no_chips"])
        self.assertEqual(rows["1234"]["group"], "titled")
        self.assertFalse(rows["1234"]["eligible"]["pocket"])
        self.assertFalse(rows["9876"]["eligible"]["leader"])
        self.assertFalse(rows["9876"]["reconstructed"])

    def test_quota_allocates_by_group_and_preserves_order(self):
        ranked = [dict(stock=str(i), name="A") for i in range(1000,1030)]
        stocks = [r["stock"] for r in ranked]
        result = job.allocate(ranked, set(stocks[:15]), set(stocks[:22]))
        self.assertEqual([r["original"] for r in result], list(range(1,13))+[16,17,18,19,23,24,25,26])
        self.assertEqual([r["group"] for r in result], ["recent"]*12+["older"]*4+["fresh"]*4)
        short = job.allocate(ranked, set(stocks[:29]), set(stocks))
        self.assertEqual([r["original"] for r in short], list(range(1,20))+[30])

    def test_quota_uses_only_joint_genuine_snapshots(self):
        pools = {k: [r["stock"] for r in v] for k,v in groups().items()}
        pools["no_chips"] = [str(4000+i) for i in range(24)]
        ranked = [dict(stock=k,name=k) for k in pools["no_chips"]]
        recent = set(pools["no_chips"][:16])
        quota = job.allocate(ranked, recent, set(pools["no_chips"][:20]))
        ctx = dict(titled=pools["no_chips"][:20],recent=sorted(recent),disclosed=[],pools=pools,quota=quota)
        boards = {**groups(),"no_chips":ranked[:20]}
        p.freeze(DAYS[:1], groups(), NOW, True)
        p.freeze(DAYS[:2], boards, NOW, True, context=ctx)
        p.freeze(DAYS[:3], boards, NOW, False, context=ctx)
        p.freeze(DAYS, groups(), NOW, True)
        self.submit("3456")
        self.submit("4020",2)
        self.submit("4012",2)
        self.submit("4001",2)
        self.submit("4020",3)
        self.submit("4002",3)
        board = p.report(DAYS[1])
        self.assertEqual(board["total"],4)
        self.assertEqual(board["quota"],dict(total=3,hits=2,base=2,added=1,lost=1,rate=66.7,rows=quota))
        self.assertNotIn("quota",board["slips"][-1]["positions"])
        with patch.object(job,"original",side_effect=AssertionError):
            self.assertEqual(job.watch(DAYS[1])["rows"],quota)
            self.assertEqual(job.watch(DAYS[2])["source"],"late")
        p.void(2,8)
        self.assertEqual(p.report()["quota"]["added"],0)

    def test_previous_session_even_across_holiday_and_disclosure_delay(self):
        p.freeze(DAYS[:1], groups(), NOW, True)
        p.freeze(DAYS[:2], groups(), NOW, False)
        p.freeze(DAYS, groups(), NOW, True)
        self.submit("2454")
        self.submit("3456")
        self.submit("9999")
        self.submit("2454", 2, act="add")
        self.submit("8234")
        self.submit("2330", 2)
        self.submit("1234", 3)
        board = self.api.get(URL + "?asof=" + DAYS[0]).json()
        self.assertEqual(board["selected"], DAYS[0])
        self.assertEqual(board["total"], 3)
        self.assertEqual([m["rate"] for m in board["methods"]], [33.3, 33.3, 33.3])
        self.assertCountEqual([s["status"] for s in board["slips"]],
                              ["genuine"] * 3 + ["repeat"] * 2 + ["missing", "late"])
        hit = next(r for r in board["slips"] if r["stock"] == "2454" and r["act"] == "buy")
        self.assertTrue(hit["reconstructed"])
        self.assertEqual(hit["before"], DAYS[0])
        self.assertEqual(hit["positions"], dict(pocket=2, leader=None, no_chips=1))
        self.assertEqual(self.api.delete(URL + "/slips/" + str(hit["id"])).status_code, 200)
        self.assertEqual(p.report()["total"], 2)
        self.assertEqual(next(r["status"] for r in p.report()["slips"] if r["stock"] == "2454"), "late")

    def test_titled_and_fresh_buys_are_counted_apart(self):
        empty = {g["id"]: g for g in p.report()["groups"]}
        self.assertEqual([(g["total"], g["methods"]["no_chips"]["rate"]) for g in empty.values()], [(0, None)] * 2)
        for i in (1, 2, 3, 4):
            p.freeze(DAYS[:i], groups(), NOW, True)
        self.submit("2454")
        self.submit("3456")
        self.submit("9999")
        self.submit("1234", 2)      # its first title comes the evening after, so still fresh here
        self.submit("1234", 3)      # a repeat never counts
        self.submit("8234")
        board = self.api.get(URL).json()
        got = {g["id"]: (g["total"], [g["methods"][k]["hits"] for k in p.METHODS]) for g in board["groups"]}
        self.assertEqual(got, dict(titled=(1, [1, 0, 1]), fresh=(3, [0, 1, 0])))
        self.assertEqual(sum(g["total"] for g in board["groups"]), board["total"])
        for m in board["methods"]:
            self.assertEqual(sum(g["methods"][m["id"]]["hits"] for g in board["groups"]), m["hits"])
        self.assertEqual(board["groups"][1]["methods"]["leader"], dict(hits=1, rate=33.3, covered=True))
        self.assertEqual([[g["methods"][k]["covered"] for k in p.METHODS] for g in board["groups"]],
                         [[True, False, True], [False, True, True]])
        self.assertEqual([r["group"] for r in board["slips"] if r["stock"] == "1234"], ["titled", "fresh"])

    def test_past_results_are_those_of_round_97(self):
        with (p.ROOT / "research/lin_round97/quarters.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        add = lambda k: sum(int(r[k]) for r in rows)
        self.assertEqual(p.PAST, dict(titled=(add("old_hits"), add("old")), fresh=(add("new_hits"), add("new"))))

    def test_five_session_window_and_twenty_case_target(self):
        for i in (1, 6, 7, 8):
            p.freeze(DAYS[:i], groups(), NOW, True)
        for i in (7, 6, 1):
            self.submit("2454", i)
        for i in range(18):
            self.submit(str(7000 + i))
        r = p.report()
        self.assertEqual(r["total"], r["target"])
        self.assertEqual(r["methods"][0]["rate"], 10.0)

    def test_history_is_visible_only_after_shown_and_updates_on_void(self):
        p.freeze(DAYS, groups(), NOW, True)
        self.submit("9999")
        self.assertNotIn("9999", nw.seen_stocks(pd.Timestamp("2027-01-06"))[1])
        self.assertIn("9999", nw.seen_stocks(pd.Timestamp("2027-01-07"))[1])
        p.void(1, 8)
        self.assertNotIn("9999", nw.seen_stocks(pd.Timestamp("2027-01-07"))[1])

    def test_validation_and_permissions(self):
        p.freeze(DAYS, groups(), NOW, True)
        self.submit("1234", status=422, shown="2026-12-26")
        self.submit("1234", status=422, shown="2028-01-01")
        self.submit("1234", status=422, day="2026-12-27")
        self.submit("1234", status=422, video="bad")
        self.submit("1234")
        self.submit("1234", status=422)
        self.app.dependency_overrides[auth.require_auth] = lambda: dict(id=1, role="user")
        self.submit("3456", status=403)
        self.assertEqual(self.api.delete(URL + "/slips/1").status_code, 403)
        self.assertEqual(len(self.api.get(URL).json()["slips"]), 1)
