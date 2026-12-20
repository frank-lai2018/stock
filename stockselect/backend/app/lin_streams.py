"""強哥直播研究。首次收錄的標題固定，影片中事後揭曉的資訊另存。"""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import urlopen
import xml.etree.ElementTree as ET

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / ".local" / "lin_streams.sqlite3"
CHANNEL = "UCEPmOaQYeo9x2whf6zUeaTA"
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL}"
TZ = timezone(timedelta(hours=8))
ALIASES = {"中華資": "7765", "世芯": "3661", "萊德光電": "7717"}
# 12/15 的 14:30 字卡明列 6697，23:35 分時圖亦顯示東捷資訊。其他場次保留原名解析。
EPISODE_ALIASES = {("zFIHwoGrQM8", "東捷"): "6697"}


class Episode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    video: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    day: date
    published: datetime
    tags: list[str] = Field(min_length=1, max_length=60)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, tags):
        if any(not re.fullmatch(r"[^#\s]{1,32}", t) for t in tags):
            raise ValueError("標記不可含空白或井號")
        return list(dict.fromkeys(tags))

    @model_validator(mode="after")
    def check_time(self):
        if self.published.tzinfo is None:
            raise ValueError("發布時間需含時區")
        return self


def parse_feed(content):
    root = ET.fromstring(content)
    # YouTube Atom 的 feed channelId 有時省略 UC 前綴。
    if root.findtext("{*}channelId") not in (CHANNEL, CHANNEL[2:]):
        raise ValueError("頻道識別碼不符")
    result = []
    for e in root.findall("{*}entry"):
        title = e.findtext("{*}title", "").strip()
        match = re.match(r"^(#.*?)\s*(\d{4}/\d{2}/\d{2})\s+亞洲投顧\s*林柏錦", title)
        if not match:
            continue
        result.append(Episode(video=e.findtext("{*}videoId"), day=match[2].replace("/", "-"),
                              published=e.findtext("{*}published"),
                              tags=re.findall(r"#([^#\s]+)", match[1])))
    if not result:
        raise ValueError("來源中沒有符合格式的場次，請檢查頻道標題")
    return result


def seed():
    return [Episode.model_validate(r) for r in json.loads(
        (ROOT / "research/lin_streams.json").read_text(encoding="utf-8-sig"))]


def save(episodes):
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TZ)
    added, changed = 0, []
    with closing(sqlite3.connect(ARCHIVE)) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS episodes (
            video TEXT PRIMARY KEY, payload TEXT NOT NULL, captured_at TEXT NOT NULL)""")
        for item in seed() + list(episodes):
            if item.published > now or item.day > now.date():
                continue
            cursor = con.execute("INSERT OR IGNORE INTO episodes VALUES(?,?,?)",
                                 (item.video, item.model_dump_json(), now.isoformat()))
            if cursor.rowcount:
                added += 1
            else:
                old = con.execute("SELECT payload FROM episodes WHERE video=?", (item.video,)).fetchone()
                if Episode.model_validate_json(old[0]) != item:
                    changed.append(item.video)
    return {"added": added, "changed": sorted(set(changed))}


def sync():
    with urlopen(FEED, timeout=12) as response:
        return save(parse_feed(response.read(2_000_000)))


def archive():
    items = {s.video: s for s in seed()}
    if ARCHIVE.exists():
        with closing(sqlite3.connect(ARCHIVE)) as con:
            for video, data in con.execute("SELECT video,payload FROM episodes"):
                items[video] = Episode.model_validate_json(data)
    return sorted(items.values(), key=lambda s: (s.day, s.published))


def events(shows):
    from typing import Literal

    class Evidence(BaseModel):
        model_config = ConfigDict(extra="forbid")
        video: str
        second: int = Field(ge=0)
        stock: str | None = Field(default=None, pattern=r"^\d{4}$")
        kind: Literal["匿名圖", "揭牌", "回顧", "自述買進", "加碼", "減碼", "清倉", "待核對"]
        identified: date | None = None
        action: date | None = None
        note: str

    days = {s.video: s.day for s in shows}
    records = json.loads((ROOT / "research/lin_stream_events.json").read_text(encoding="utf-8-sig"))
    result = []
    for raw in records:
        item = Evidence.model_validate(raw)
        if item.video not in days:
            continue
        d = days[item.video]
        if item.action and item.action > d:
            raise ValueError("回述交易日不得晚於場次")
        if item.kind == "匿名圖" and item.stock and (not item.identified or item.identified <= d):
            raise ValueError("匿名圖配對需填後續辨識日")
        result.append(dict(item.model_dump(), day=d, known=item.identified or d))
    return sorted(result, key=lambda r: (r["day"], r["second"]), reverse=True)


def resolve(shows, names):
    by_name = {name: sid for sid, name in names.items()}
    by_name.update(ALIASES)
    valid, warnings = [], []
    for s in shows:
        stocks = set()
        unknown = []
        for tag in s.tags:
            sid = EPISODE_ALIASES.get((s.video, tag), tag if tag in names else by_name.get(tag))
            if sid in names:
                stocks.add(sid)
            else:
                unknown.append(tag)
        if unknown:
            warnings.append(f"{s.day} 標記未辨識，整場略過：{'、'.join(unknown)}")
            continue
        valid.append(dict(day=s.day, video=s.video, published=s.published.astimezone(TZ),
                          stocks=sorted(stocks)))
    return valid, warnings


def episodes_of_interest(shows, threshold):
    """左端已存在的標記缺少起點。從第一個完整的新增標記開始模擬。"""
    active, result = {}, []
    for i, show in enumerate(shows):
        for sid in list(active):
            if sid not in show["stocks"]:
                row = active[sid]
                row["absences"] += 1
                if row["absences"] >= threshold:
                    row["removed"] = i
                    del active[sid]
        for sid in show["stocks"]:
            if sid not in active:
                active[sid] = dict(stock=sid, first=i, removed=None, left_censored=i == 0)
                result.append(active[sid])
            active[sid].update(last=i, absences=0)
    return result
