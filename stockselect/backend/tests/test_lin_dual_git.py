import research  # noqa: F401
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lin_dual_git import OUT, BRANCH, begin_round, finish_round, git


class RoundCommit(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        git("init","-b",BRANCH)
        git("config","user.name","Local Test")
        git("config","user.email","local@example.invalid")
        git("config","commit.gpgsign","false")
        git("config","core.hooksPath","disabled")
        git("commit","--allow-empty","-m","initial")
        self.cache = Path(".local")
        self.cache.mkdir()
        OUT.mkdir(parents=True)

    def test_retry_keeps_other_work_staged(self):
        Path("other").write_text("independent")
        git("add","other")
        self.assertFalse(begin_round(self.cache))
        (self.cache/"progress.json").write_text(json.dumps(dict(A_done=["main"],B_done=[])))
        with self.assertRaises(RuntimeError):
            finish_round(self.cache)
        self.assertTrue(begin_round(self.cache))
        for name in ("A_rules.csv","A_consistency.csv"):
            (OUT/name).write_text("test")
        self.assertEqual(finish_round(self.cache),git("rev-parse","--short","HEAD"))
        self.assertEqual(git("diff","--cached","--name-only"),"other")
        self.assertEqual(git("show","--format=","--name-only").splitlines(),
                         ["research/lin_dual/A_consistency.csv","research/lin_dual/A_rules.csv"])
        self.assertFalse(begin_round(self.cache))
        self.assertIsNone(finish_round(self.cache))
        self.assertEqual(git("rev-list","--count","HEAD"),"2")

    def test_branch_guard(self):
        git("switch","-c","other")
        with self.assertRaises(RuntimeError):
            begin_round(self.cache)


if __name__ == "__main__":
    unittest.main()
