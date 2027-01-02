"""Read the 296 local transcripts. A repeated theme must have accelerated before the order."""
import json
import re
from research_lin_checkpoint import CACHE, panel, export, compare, np, pd

WORDS = dict(cpo="矽光子|硅光子|光通訊|光通讯|CPO", memory="記憶體|记忆体|存储器|DRAM|NAND|HBM",
             cooling="散熱|散热|液冷", robot="機器人|机器人", leo_sat="低軌衛星|低轨卫星",
             power_grid="重電|重电|電網|电网", ev_tesla="特斯拉|電動車|电动车", passive="被動元件|被动元件|MLCC",
             pcb="印刷電路板|印刷电路板|PCB|載板|载板", pcb_material="玻纖布|玻纤布|銅箔|铜箔",
             ai_server="伺服器|服务器", defense="無人機|无人机|軍工|军工", asic_ip="ASIC|矽智財|硅智财",
             chip_test="探針卡|探针卡|測試座|测试座", ai_power="電源供應|电源供应|BBU", tsmc="CoWoS|先進封裝|先进封装",
             solar="太陽能|太阳能", steel="鋼鐵|钢铁", machine_tools="工具機|工具机", networking="交換器|交换机|網通|网通")


def accelerated(x, i):
    return i>=25 and x[i-5:i].sum()>=2 and 4*x[i-5:i].sum()>x[i-25:i-5].sum()


def main():
    m = panel()
    rows = []
    for video, day in zip(m.videos,m.aired):
        raw = json.loads((CACHE.parent/"lin_said"/(video+".json")).read_text(encoding="utf8"))
        text = " ".join(s for _,s in raw)
        rows.append(dict(video=video,day=day,**{k:int(bool(re.search(p,text,re.I))) for k,p in WORDS.items()}))
    streams = pd.DataFrame(rows)
    assert len(rows)==296
    export(79,"mentions",streams)
    f = np.full_like(m.score,np.nan)
    for k in WORDS:
        jj = m.groups[k]
        for t in m.e.t.unique():
            i = m.aired.searchsorted(m.days[t].to_datetime64(),side="right")
            if i>=25:
                f[t,jj] = np.fmax(f[t,jj],float(accelerated(streams[k].values,i)))
    compare(79,m,f,"直播先談題材，接下來會買相關股嗎？",
            f"檢索 {len(rows)} 場逐字稿的 {len(WORDS)} 組繁簡關鍵詞。只取買進前一交易日為止已播內容，最近 5 場至少 2 場提到，且提及率高於更早 20 場。多題材任一符合即算，未歸類不配對。",
            "題材成分採事後整理的起始名單，語音轉寫可能漏字，提到題材也可能在示警。未排除同場點名，這裡測的是題材升溫整體效果。")


if __name__=="__main__":
    main()