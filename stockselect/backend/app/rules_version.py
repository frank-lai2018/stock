"""規則版本對照表：把程式指紋轉成版本代號，整理程式時可沿用原版本的紀錄。"""
import json
import re
from pathlib import Path

PATH = Path(__file__).with_name("rules_versions.json")
ID = re.compile(r"[0-9a-f]{64}")


def validate(table):
    """對照表合規才回傳；任何一筆有問題都停止，不猜測版本。"""
    if not isinstance(table, dict):
        raise RuntimeError("規則版本對照表必須是 JSON 物件")
    for key, entry in table.items():
        version = entry.get("version") if isinstance(entry, dict) else None
        if not ID.fullmatch(key) or not isinstance(version, str) or not ID.fullmatch(version):
            raise RuntimeError(f"規則版本對照表的指紋和版本代號必須是 64 個小寫十六進位字元：{key}")
        if not isinstance(entry.get("note"), str) or not entry["note"].strip():
            raise RuntimeError(f"規則版本對照表缺少說明（note）：{key}")
    for key, entry in table.items():
        target = table.get(entry["version"], entry)
        if target["version"] != entry["version"]:
            raise RuntimeError(f"規則版本對照表的 version 必須是最終代號，不能再指向另一筆登記：{key}")
    return table


def load():
    # 刻意不用 OSError／ValueError：讀取報告的程式會把那兩種錯誤當成「報告無法讀取」而繼續執行。
    try:
        table = json.loads(PATH.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise RuntimeError(f"規則版本對照表無法讀取：{PATH}（{error}）") from error
    return validate(table)


def resolve(fingerprint):
    """已登記的程式沿用登記的版本；沒有登記的程式就是新版，代號為指紋本身。"""
    entry = load().get(fingerprint)
    return entry["version"] if entry else fingerprint
