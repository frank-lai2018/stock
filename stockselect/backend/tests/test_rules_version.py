import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import capture_daily_decisions
from app import db, rules_version
from app.routers import lin_streams
from app.services.decision import decision_snapshots, factor_research, growth_research, research_results, walk_forward
from app.services.lin import deep_pullback
from app.strategies import decision_center

OLD, NEW, OTHER = "a" * 64, "b" * 64, "c" * 64


class TableTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "rules_versions.json"
        patcher = patch.object(rules_version, "PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, table):
        self.path.write_text(table if isinstance(table, str) else json.dumps(table), encoding="utf-8")


class RulesVersionTest(TableTestCase):
    def assert_rejected(self, table, message):
        self.write(table)
        # RuntimeError 才不會被讀取報告時的 except (OSError, ValueError) 當成壞報告吞掉。
        with self.assertRaisesRegex(RuntimeError, message):
            rules_version.resolve(OLD)

    def test_registered_code_uses_its_version(self):
        self.write({NEW: {"version": OLD, "note": "搬移檔案"}})
        self.assertEqual(rules_version.resolve(NEW), OLD)

    def test_unregistered_code_is_a_new_version(self):
        self.write({NEW: {"version": OLD, "note": "搬移檔案"}})
        self.assertEqual(rules_version.resolve(OTHER), OTHER)
        self.assertIsNone(rules_version.resolve(None))

    def test_new_rules_register_to_themselves_and_can_be_continued(self):
        self.write({NEW: {"version": NEW, "note": "停損改為 7%"}, OTHER: {"version": NEW, "note": "搬移檔案"}})
        self.assertEqual(rules_version.resolve(NEW), NEW)
        self.assertEqual(rules_version.resolve(OTHER), NEW)

    def test_missing_table_stops(self):
        with self.assertRaisesRegex(RuntimeError, "無法讀取"):
            rules_version.resolve(OLD)

    def test_unparsable_table_stops(self):
        self.assert_rejected('{"broken": ', "無法讀取")

    def test_table_must_be_an_object(self):
        self.assert_rejected([], "JSON 物件")

    def test_ids_must_be_lowercase_sha256(self):
        for table in ({"09ca2a54": {"version": OLD, "note": "x"}}, {NEW: {"version": "09ca2a54", "note": "x"}},
                      {NEW.upper(): {"version": OLD, "note": "x"}}, {NEW: {"version": None, "note": "x"}},
                      {NEW: {"note": "x"}}, {NEW: OLD}, {NEW: {"version": OLD, "note": "x"}, OLD: "x"}):
            with self.subTest(table=table):
                self.assert_rejected(table, "64 個小寫十六進位字元")

    def test_entries_cannot_be_chained(self):
        self.assert_rejected({NEW: {"version": OLD, "note": "x"}, OTHER: {"version": NEW, "note": "x"}}, "最終代號")

    def test_note_is_required(self):
        for entry in ({"version": OLD}, {"version": OLD, "note": " "}, {"version": OLD, "note": 1}):
            with self.subTest(entry=entry):
                self.assert_rejected({NEW: entry}, "缺少說明")


class VersionedReportTest(TableTestCase):
    """報告裡的指紋和目前的程式都要先查表，再比較是不是同一版。"""
    REPORTS = ((research_results, "RESULT_PATH"), (walk_forward, "RESULT_PATH"),
               (growth_research, "RESULT_PATH"), (factor_research, "PATH"))

    def test_newline_style_does_not_change_the_version(self):
        self.write({})
        names = ("app/services/decision/walk_forward.py", "app/services/decision/growth_research.py",
                 "app/services/decision/decision_combinations.py", "app/services/decision/factor_research.py",
                 "app/services/growth_quality.py", "app/services/holder_data.py", "app/services/wave_cost.py",
                 "backtest_growth_quality.py", "backtest_factors.py")
        versions = []
        for style, newline in (("lf", b"\n"), ("crlf", b"\r\n")):
            root = self.folder / style
            for name in names:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                source = (research_results.ROOT / name).read_bytes().replace(b"\r\n", b"\n")
                (root / name).write_bytes(source.replace(b"\n", newline))
            with patch.object(research_results, "ROOT", root), patch.object(research_results, "fingerprint", return_value=OLD), \
                    patch.object(walk_forward, "__file__", str(root / names[0])):
                versions.append({m.__name__: m.fingerprint() for m in (walk_forward, growth_research, factor_research)})
        self.assertEqual(versions[0], versions[1])

    def test_report_versions_follow_the_table(self):
        self.write({})
        modules = (walk_forward, growth_research, factor_research)
        self.write({module.fingerprint(): {"version": OLD, "note": "搬移檔案"} for module in modules})
        for module in modules:
            self.assertEqual(module.fingerprint(), OLD, module.__name__)

    def test_only_reports_from_the_same_version_are_served(self):
        self.write({NEW: {"version": OLD, "note": "搬移檔案"}})
        report = self.folder / "report.json"
        for module, path in self.REPORTS:
            with patch.object(module, path, report), patch.object(module, "fingerprint", return_value=OLD):
                for fingerprint, status in ((OLD, "ready"), (NEW, "ready"), (OTHER, "outdated"), (None, "outdated")):
                    with self.subTest(module=module.__name__, fingerprint=fingerprint):
                        report.write_text(json.dumps({"fingerprint": fingerprint, "status": "ready"}), encoding="utf-8")
                        self.assertEqual(module.load_report()["status"], status)

    def test_deep_pullback_backtest_is_attached_only_for_the_same_version(self):
        self.write({NEW: {"version": OLD, "note": "搬移檔案"}})
        (self.folder / "research").mkdir()
        report = self.folder / "research" / "deep_pullback_v1.json"
        with patch.object(lin_streams, "__file__", str(self.folder / "app" / "routers" / "lin_streams.py")), \
                patch.object(deep_pullback, "scan_latest", side_effect=dict), \
                patch.object(research_results, "fingerprint", return_value=OLD):
            for fingerprint, attached in ((OLD, True), (NEW, True), (OTHER, False)):
                with self.subTest(fingerprint=fingerprint):
                    report.write_text(json.dumps({"version": deep_pullback.VERSION, "fingerprint": fingerprint}), encoding="utf-8")
                    self.assertEqual("backtest" in lin_streams.deep_pullback_watch(), attached)

    def test_broken_table_is_not_reported_as_a_missing_report(self):
        report = self.folder / "report.json"
        report.write_text(json.dumps({"fingerprint": OLD, "status": "ready"}), encoding="utf-8")
        self.write("{")
        for module, path in self.REPORTS:
            with self.subTest(module=module.__name__), patch.object(module, path, report), \
                    self.assertRaisesRegex(RuntimeError, "規則版本對照表"):
                module.load_report()

    def test_nightly_capture_stops_before_writing_when_table_is_broken(self):
        self.write("{")
        with patch.object(decision_center, "ensure_tables"), patch.object(decision_snapshots, "prepare"), \
                patch.object(db, "query") as query, patch.object(db, "execute") as execute, \
                self.assertRaisesRegex(RuntimeError, "規則版本對照表"):
            capture_daily_decisions.main([])
        query.assert_not_called()
        execute.assert_not_called()


class ProjectTableTest(unittest.TestCase):
    def test_project_table_is_valid(self):
        self.assertTrue(rules_version.load())

    def test_current_rules_are_registered(self):
        table = rules_version.load()
        known = table.keys() | {entry["version"] for entry in table.values()}
        current = {"策略程式": research_results.source_fingerprint(), "滾動驗證": walk_forward.source_fingerprint()}
        missing = {name: value for name, value in current.items() if value not in known}
        entries = {value: {"version": value, "note": "改了什麼規則"} for value in missing.values()}
        self.assertFalse(missing, f"""{"、".join(missing)}有改動，還沒有登記規則版本。上線前選一種方式登記：

1. 只整理程式，規則沒有變：先 commit，再執行完整比對，結果相同就會自動登記。
   python compare_rules.py --base <正式環境的 commit> --register --note "整理了什麼"

2. 規則真的改變：把下面的內容加進 app/rules_versions.json，並在 note 寫明改了什麼。
   策略程式換新版後，分數校準和模擬帳戶會重新累積，回測報告要重跑；只有滾動驗證換新版時，只需重跑滾動驗證。
{json.dumps(entries, ensure_ascii=False, indent=2)}
""")


if __name__ == "__main__":
    unittest.main()
