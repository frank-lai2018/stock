"""Commit only the result files of one completed lin_dual job, from backend."""
import json
from pathlib import Path
import subprocess

OUT = Path("research/lin_dual")
BRANCH = "強哥研究"
LABELS = dict(day="選股星期", weeks="突破週數", line="均線天數", amount="成交金額",
              growth="營收成長門檻", traits="型態條件數", foreign="外資連買天數",
              high="營收創高月數", market="大盤均線", stop="停損幅度", trail="移動停利",
              slots="持股檔數", hold="持有天數")
FLAGS = ["突破60日", "站上50日線", "營收成長", "外資連買3日", "營收創高"]


def git(*args):
    result = subprocess.run(["git", *args], stdin=subprocess.DEVNULL, capture_output=True,
                            encoding="utf8", errors="replace", timeout=45)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout or args[0])
    return result.stdout.strip()


def check_branch():
    if git("branch", "--show-current") != BRANCH:
        raise RuntimeError("研究循環只在強哥研究分支提交")
    for name in ("MERGE_HEAD","CHERRY_PICK_HEAD","REVERT_HEAD","rebase-apply","rebase-merge"):
        if Path(git("rev-parse","--git-path",name)).exists():
            raise RuntimeError("Git 操作進行中，稍後重試")


def progress(cache):
    path = cache / "progress.json"
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}


def begin_round(cache):
    pending = cache / "before_round.json"
    if pending.exists():
        return True
    check_branch()
    tmp = pending.with_suffix(".tmp")
    tmp.write_text(json.dumps(progress(cache)),encoding="utf8")
    tmp.replace(pending)
    return False


def outputs(key, name):
    if name == "main":
        if key == "A":
            return "重算規則跨期效果", ["A_rules.csv","A_consistency.csv"]
        return "重算前晚候選池涵蓋率", ["B_"+k+".csv" for k in
                ("coverage","detail","events","lists","quarters","watch20","watch30")]
    if key == "A":
        return f"依{LABELS[name]}分組檢查報酬與回檔", [f"A_{name}.csv"]
    if name in {f"minus{i}" for i in range(5)}:
        label = f"移除「{FLAGS[int(name[-1])]}」後比較涵蓋率"
    elif name in {f"q{q}_b{b}" for q in (20,40,60) for b in (10,25,50)}:
        q,b = name[1:].split("_b")
        label = f"熟股保留 {q}%、每項加 {int(b)/100:g} 分的涵蓋率"
    else:
        raise ValueError(name)
    return label, [f"B_coverage_{name}.csv", f"B_quarters_{name}.csv"]


def finish_round(cache):
    pending = cache / "before_round.json"
    before = json.loads(pending.read_text(encoding="utf8"))
    after = progress(cache)
    if before == after:
        pending.unlink()
        return None
    check_branch()
    paths,label = round_paths(before,after)
    if not all(Path(p).is_file() for p in paths):
        raise RuntimeError("缺少本輪結果，保留進度等待重試")
    if git("diff","--cached","--name-only","--",*paths):
        raise RuntimeError("本輪輸出已另行暫存，保留進度等待重試")
    if git("status","--porcelain","--",*paths):
        git("add","--intent-to-add","--",*paths)
        check_branch()
        git("commit","--only","-m",label,"--",*paths)
    commit = git("rev-parse","--short","HEAD")
    pending.unlink()
    return commit


def round_paths(before,after):
    if before.get("new")!=after.get("new"):
        from lin_new_plan import TASKS, files as new_files
        old, current = before.get("new",{}),after["new"]
        prior = old.get("done",[]) if old.get("stamp")==current["stamp"] else []
        name = list(TASKS)[len(prior)]
        if current["done"]!=prior+[name]:
            raise RuntimeError("新股輪次不一致")
        return ["research/lin_new/"+f for f in new_files(name)],f"新股研究 {len(prior)+1:02d}：{TASKS[name]}"
    jobs = []
    for key in ("A","B"):
        old = before.get(key+"_done",[]) if before.get(key)==after.get(key) else []
        jobs.extend((key,name) for name in after[key+"_done"] if name not in old)
    [(key,name)] = jobs
    label, files = outputs(key,name)
    if all("main" in after[k+"_done"] for k in ("A","B")):
        files += ["progress.md","A_sensitivity.csv","B_sensitivity.csv"]
    paths = [(OUT/f).as_posix() for f in files]
    return paths,f"研究 {key}：{label}"
