"""Round 52. Generate Markdown and a self-contained page from the saved results; the older rounds are quoted, never recomputed."""
import re

import pandas as pd

import research_lin_round39_html as old
import research_lin_round52 as q
from research_lin_round21_html import MD, STYLE, table
from research_lin_round47_html import CSS, point

REPORT = q.OUT.parent/"lin_round52_20261225"
MORE = """td:nth-child(2),th:nth-child(2){text-align:right!important}td{font-variant-numeric:tabular-nums}
.rows{padding:16px 20px}.rows figcaption+p{margin-bottom:14px}.row{grid-template-columns:200px 1fr 62px}.row s{background:#2a78d6}.row i em{border-color:#2a78d6;background:#2a78d6}
.row u{background:#d5dfdc}.row u.zero{background:#5d7f79}.row.off s{background:#6f8583}.row.off i em{border-color:#6f8583;background:white}.row b{font-variant-numeric:tabular-nums}
.pair{display:grid;grid-template-columns:230px 1fr 1fr;gap:0 24px;align-items:center;padding:7px 0}.pair p{display:flex;align-items:center;gap:8px;margin:0;font-size:14px;color:#17363b;font-variant-numeric:tabular-nums}
.pair p em{display:block;height:14px;border-radius:0 4px 4px 0;background:#2a78d6}.pair p+p em{background:#c8792b}.pair.top{font-size:13px;color:#526c6e;padding:0}.pair.top p{font-size:13px;color:#526c6e}.pair.main span{font-weight:700}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:18px 0 28px}.card{border:1px solid #d5dfdc;border-radius:10px;padding:14px 16px}.card h3{margin:0 0 8px;font-size:17px;display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.card h3 em{font-style:normal;font-size:13px;font-weight:600;padding:2px 9px;border-radius:99px;white-space:nowrap;background:#e9eeed;color:#42585a}.card h3 em.yes{background:#dcebfb;color:#134f94}.card h3 em.half{background:#fbeedd;color:#7d4710}
.card dl{margin:0;display:grid;grid-template-columns:46px 1fr;gap:5px 8px;font-size:15px;line-height:1.6}.card dt{color:#526c6e}.card dd{margin:0}
.rounds td:nth-child(2),.rounds th:nth-child(2),.rounds td:nth-child(3),.rounds th:nth-child(3){text-align:left!important}.rounds td{white-space:normal}.rounds td:first-child{white-space:nowrap}
@media(max-width:600px){.row{grid-template-columns:1fr 62px}.head i:empty,.head span:empty,.head b:empty{display:none!important}.pair{grid-template-columns:1fr 1fr;gap:2px 14px}.pair>span{grid-column:1/-1}.pair.top>span{display:none}.cards{grid-template-columns:1fr}}"""

YES,HALF,NO = "站得住","只少跌","沒過關"
SAY = lambda text,video,t: f"[{text}](https://www.youtube.com/watch?v={video}&t={t}s)"
RULE = dict(zip(q.RULES,("只買突破的","營收要成長","型態要強","法人和營收創高的先買","加權在季線上才買","大盤轉弱全部賣","沒跌就續抱")))

ROUNDS = {33:("80 檔同一天打底，能算幾次驗證？","只能算一次。把訊號日拉開，優勢就不見"),
          34:("弱市撿底部股，加進正式策略","七種加法都沒過"),
          35:("底部突破後，等回測再買","看起來好，只靠敬鵬、定穎投控兩筆"),
          36:("突破後分批買","四種都輸給一次買足"),
          37:("等拉回，贏得過隨便少買幾筆嗎？","贏不過。底部股的買點不再測"),
          38:("照他的標題買","和同類股分不出高下。不再測"),
          39:("他到底怎麼挑股票？","成交最大、漲最多、又創新高的熱門股"),
          40:("先買成交大的，或照他的口味排","都沒有比隨機好。不再測"),
          41:("他挑的那種大漲股","比其他大漲股多賺 0.9 點，扣成本後仍沒贏 0050"),
          42:("追大漲股放進帳戶","每年 17.0%，0050 是 21.3%。不再測"),
          43:("補回下市公司和缺漏資料","研究基準沒有虛胖，每年 31.0%"),
          44:("大盤轉弱就全部賣掉","研究基準有用；正式策略每年少 3.2 點"),
          45:("大盤轉弱時，留強賣弱","六種分法都沒過。不再測"),
          46:("大盤跌破頸線才出場","研究基準變差；正式策略多賺，但回檔沒過關"),
          47:("換 500 份名單，再看頸線出場","四項全沒過，維持季線。不再測"),
          48:("同業一起突破，先買創高最多的","五項只過兩項。不再測"),
          49:("扣訊單：他叫會員買什麼？","已經漲上來的熱門股；觀眾照著買沒有贏"),
          50:("標題突然不標，是賣掉了嗎？","之後沒有比較弱，跟著賣會賠。不再測"),
          51:("照他的買法買 13 年","每年 5.4%，0050 是 16.2%。不再測")}

# Words of the older reports behind every number quoted from them; the tests look them up there.
PROOF = {13:["五項判準只過一項"],14:["年化報酬卻少 1～6 個百分點"],20:["配對年化少 10.15 點"],30:["拉回三天"],
         33:["只提供了一個新的訊號日","把訊號日拉開後，結果轉負"],34:["七個加入底部股的方案都沒有通過帳戶門檻"],35:["移除敬鵬或定穎投控任何一筆，對突破即買的優勢就消失"],
         36:["四種分批買法的年化都低於突破隔天一次買足"],37:["拉回才買平均虧 2.11%","平均虧 1.84%","E1 的買點研究建議到此為止"],38:["相差 1.72 點","看不出強哥標題點名的股票有比較好"],
         39:["81% 的點名股創 60 日新高","有 43% 的月營收創 24 個月新高，其他大漲股 23%","| 3.3% | 0.9% |","點名股比 20 日均線高 23.0%，同一天其他大漲股只高 16.3%","| 14.5 億 | 2.5 億 |"],
         40:["先買成交金額大的，成績和隨便挑差不多","這條線索到此結束"],41:["平均比其他大漲股多賺 0.9 個百分點","還是沒有贏"],42:["每年賺 17.0%，0050 是 21.3%","這條線索到此結束"],
         43:["每年賺 31.0%","研究基準沒有虛胖"],44:["正式策略剛好相反。** 有這條規則每年少 3.2 點"],45:["同一個說法已經測了三種用法，都沒過","另外五種分法也沒過關"],
         46:["每年賺 24.6%，看季線是 31.0%","沒過的是回檔"],47:["四項事前標準全未通過","500 份隨機名單","結束這項出場規則的測試"],48:["五項事前標準只過兩項","四次裡有三次"],
         49:["他買的股票前 20 日漲了 21%","296 場裡找到 14 張賣出簡訊，全部是獲利了結","95% 已經在賺","20 個交易日後平均賺 1.7%","0050 賺 4.3%","停損設 10%","就是買在起漲前、頸線突破前"],
         50:["扣成本後平均每筆賠 1.2%","拿掉之後沒有比較弱"],51:["照強哥的買法買 13 年","每年賺 5.4%，0050 是 16.2%","平均少賺 0.96 個百分點"]}


def cards(v, one, high):
    """What he says, what he does, what the tests found, what we do now."""
    w = lambda k: f"每年多 {v.gain[k]:.1f} 點（{v.low[k]:.1f} 至 {v.high[k]:.1f}）".replace("-","−")
    r = lambda k: f"[第 {k} 輪]({name(k)})"
    return [
        ("買突破",YES,f"型態完成、突破頸線才買，{SAY('沒完成的再好也不買','AdE_lDHgvWk',687)}。",f"標題點名的股票，81% 正在創 60 日新高。但他也說，自己不是買在跌停板，就是{SAY('買在突破頸線之前','qDmtbVAi328',650)}。",
         f"{w('breakout')}，本輪。","兩套規則都用。週四收盤要高過前 12 週最高價。"),
        ("營收要成長",YES,f"月營收創新高，加上型態完成，{SAY('就是買進理由','YvuayfR25sc',1501)}。","點名的股票有 43% 月營收創兩年新高，同一天其他大漲股是 23%。",
         f"{w('revenue')}。一檔一檔比，抱 40 天多 {one.value['revenue']:.1f} 點（{one.low['revenue']:.1f} 至 {one.high['revenue']:.1f}），本輪。","兩套規則都用。近三個月合計要比去年同期多 20% 以上。"),
        ("法人在買、營收創高的先買",YES,f"偏好籌碼集中、{SAY('法人和 ETF 持有的股票','cibf4ZcdJXo',690)}。","點名的股票，近五天外資買超占成交量 3.3%，其他大漲股是 0.9%。",
         f"{w('order')}，本輪。主要靠營收創兩年新高；外資連買單獨看，分不出來。","只有研究基準在用，正式策略還沒有。"),
        ("型態要強",YES,f"長紅低點是最強支撐，{SAY('回檔不到長紅一半的很強','kN9oUD5bpSk',836)}。","",
         f"四項特徵符合兩項才買，{w('pattern')}，本輪。一檔一檔比，分不出來。","只有研究基準在用。"),
        ("沒跌就續抱",YES,f"股票不夠強，就{SAY('先賣加碼單、留底倉','x6Z0OI2vD6A',55)}。圖卡上的停損是 10%。","296 場直播只找到 14 張賣出簡訊，全部是獲利了結。",
         f"跌 20% 停損、從高點回落 15% 才賣，{w('trail')}，本輪。跌破買進價就賣，每換一次股平均少賺 1 點，{r(51)}。","兩套規則都用。20% 和 15% 是研究訂的，不是他說的。"),
        ("大盤轉弱就賣",HALF,f"大盤{SAY('頸線沒破就是多頭','DA4u90lqfjQ',545)}。","",
         f"看季線的兩條規則，都看不出能多賺。轉弱全部賣掉，讓最大回檔少 {v['fall_2017-26']['weak']:.0f} 到 {v['fall_2012-16']['weak']:.0f} 點，本輪。",f"兩套規則都用。季線是研究訂的，不是他說的。正式策略因此每年少 3.2 點（{r(44)}），補好漏洞後要重算。"),
        ("跌破頸線就跑",NO,f"跌破頸線{SAY('一定要跑','7w9q4gPdaQE',330)}。","",f"研究基準從每年 31.0% 掉到 24.6%，{r(46)}。正式策略換 500 份隨機名單再試，四項標準全沒過，{r(47)}。","不用，照舊看季線。"),
        ("大盤跌時留強的",NO,f"大盤破頸線時，{SAY('自己低點沒破的股票會先漲','-E9cHDS6Grg',1378)}。","",f"拿來挑股票、看領漲、決定留誰，三種用法都沒過，最後一次是{r(45)}。","不用。"),
        ("等拉回、分批買",NO,f"突破後拉回頸線，是{SAY('加碼做波段的位置','LFDXETOs4rY',1952)}。","",f"四種分批買法都輸給一次買足，{r(36)}。等拉回才買平均虧 2.11%，隨便挑同樣筆數虧 1.84%，{r(37)}。","突破隔天開盤一次買足。"),
        ("漲太多不要追",NO,f"漲太多、{SAY('乖離太大不要追','_G63S3p8cOM',1391)}。","相反。點名的股票比 20 日線高 23.0%，同一天其他大漲股是 16.3%；叫會員買的，買進前 20 日已經漲 21%。",f"排除漲太多的，每年少賺 1 到 6 點，{r(14)}。","不設限制。"),
        ("買最熱門的",NO,"沒有特別說。","他最在意的就是成交金額：點名的股票平常每天 14.5 億，其他大漲股 2.5 億。",f"照他的口味買 13 年，每年賺 5.4%，0050 是 16.2%，{r(51)}。先買成交大的，也沒有比隨機好，{r(40)}。","不用。"),
        ("族群動了，買領漲的",NO,"族群動起來，要挑領漲的買。","四次裡有三次，他點名的不是同業裡創高最多的。",f"五項標準只過兩項，{r(48)}。","不用。"),
        ("弱市撿底部股",NO,f"底部要看{SAY('低點抬高、紅 K 收腳','djWoYQciJRM',1460)}。","",f"加進正式策略的七種方式都沒過，{r(34)}。","每晚只記錄，不買。"),
        ("融資大減後會轉強",NO,f"融資大減後，{SAY('隔天會轉強','xsVw1I9WJv8',737)}。","",f"只買融資減少的，每年少賺 10.15 點，{r(20)}。","不用。"),
        ("照標題、扣訊單買賣",NO,"不秀停損單；標題突然不標，就是賣掉了（你提供的線索）。","第一次秀出扣訊單時，95% 已經在賺。",
         f"照標題買，和同類股分不出高下，{r(38)}。看到扣訊單隔天買，抱 20 天賺 1.7%，0050 賺 4.3%，{r(49)}。不標就賣，平均每筆賠 1.2%，{r(50)}。","只用來了解他怎麼想，不照著買賣。")]


def name(k):
    """File of an older report, seen from the folder of this one."""
    return next(q.OUT.parent.glob(f"lin_round{k}_2026*.md")).name


def worth(v):
    """What each rule adds a year on average, with its range."""
    low,high = -12,16
    at = lambda x: f"{100*(x-low)/(high-low):.1f}%"
    assert low<v.low.min() and v.high.max()<high
    grid = "".join(f'<u{" class=zero" if not x else ""} style="left:{at(x)}"></u>' for x in (-10,-5,0,5,10,15))
    rows = [f'<div class="row{"" if r.verdict=="站得住" else " off"}" title="{RULE[k]}：每年 {point(r.gain)} 點，範圍 {point(r.low)} 至 {point(r.high)}，{r.verdict}"><span>{RULE[k]}</span>'
            f'<i>{grid}<s style="left:{at(r.low)};width:calc({at(r.high)} - {at(r.low)})"></s><em style="left:{at(r.gain)}"></em></i><b>{f"{r.gain:+.1f}".replace("-","−")}</b></div>' for k,r in v.sort_values("gain",ascending=False).iterrows()]
    ticks = "".join(f'<small style="left:{at(x)}">{f"{x:+d}".replace("+0","0").replace("-","−")}</small>' for x in (-10,-5,0,5,10,15))
    return ('<figure class="rows" role="img" aria-label="七條規則平均每年多賺幾點"><figcaption>加上這條規則，平均每年多賺幾點？</figcaption>'
            '<p>圓點是平均，橫條是 99% 範圍。實心藍色是站得住的，空心灰色是看不出來的。</p>'
            f'{"".join(rows)}<div class="row head"><span></span><i>{ticks}</i><b></b></div></figure>')


FOUR = {"none":"隨便買電子股，抱 40 天","time":"隨便買，只加大盤和出場規則","pick":"只加選股規則，抱 40 天","all":"七條全用（研究基準）"}


def four(a, etf):
    """The four accounts and 0050: what they earn a year and how far they fell."""
    rows = [(FOUR[k],a.cagr[(q.NAMED[k],q.FULL)],a.mdd[(q.NAMED[k],q.FULL)]) for k in FOUR]+[("0050 含息",etf.etf[q.FULL],etf.etf_mdd[q.FULL])]
    wide = lambda x,most: f"{62*abs(x)/most:.1f}%"
    text = lambda x: f"{x:.1f}%".replace("-","−")
    out = [f'<div class="pair{" main" if n.startswith("七條") else ""}" title="{n}：每年 {text(c)}，最多跌 {text(f)}"><span>{n}</span><p><em style="width:{wide(c,35)}"></em>{text(c)}</p><p><em style="width:{wide(f,50)}"></em>{text(f)}</p></div>' for n,c,f in rows]
    assert max(r[1] for r in rows)<35 and min(r[2] for r in rows)>-50
    return ('<figure role="img" aria-label="四個帳戶和 0050 的每年報酬與最大回檔"><figcaption>2017 到 2026 年，選股和大盤規則各用一半會怎樣？</figcaption>'
            '<p>每種 1,000 個帳戶取中間值，已扣成本。</p><div class="pair top"><span></span><p>每年報酬</p><p>途中最多跌掉</p></div>'+"".join(out)+"</figure>")


COMMANDS = """在 backend 目錄執行，須先備妥第四十三、四十四輪本機快取。

    python -X utf8 research_lin_round52.py prepare
    python -X utf8 research_lin_round52.py fake
    python -X utf8 research_lin_round52.py all
    python -X utf8 research_lin_round52.py all --tail _filled
    python -X utf8 research_lin_round52.py extra --tail _filled
    python -X utf8 research_lin_round52.py holes
    python -X utf8 research_lin_round52_audit.py
    python -X utf8 research_lin_round52_html.py
    python -X utf8 -m unittest discover -s tests -p "test_research_lin_round52.py"
"""


def render(to=REPORT):
    v,before,a,short,stocks,later,settings,holes,years,count,oldcount,fake,audit,etf = (q.read(k) for k in ("verdict_filled","verdict","accounts_filled","short_filled","stocks_filled","extra_looks_filled",
        "extra_settings_filled","holes","hole_years","extra_counts_filled","extra_counts","fake","audit","etf"))
    v,before,etf,years = v.set_index("key"),before.set_index("key"),etf.set_index("segment"),years.set_index("year")
    one = stocks[(stocks.what=="main") & (stocks.period=="全部")].set_index("key")
    split = stocks[(stocks.what=="split") & (stocks.period=="全部")].set_index("key")
    twenty = stocks[(stocks.what=="hold20") & (stocks.period=="全部")].set_index("key")
    late = later[later.period=="全部"].set_index("key")
    named = a[a.kind=="named"].set_index(["on","segment"])
    drop = a[a.kind=="without"].assign(key=lambda d: d.on.map({q.ALL^q.bits(r):r for r in q.RULES})).set_index(["key","segment"])
    side = settings.set_index(["key","choice"]).whole
    h = holes.set_index(["rule","weeks","segment"])
    spans = (*q.SPANS,q.FULL)
    pc = lambda x,k=1: f"{x:.{k}f}%".replace("-","−")
    num = lambda x,k=1: f"{x:.{k}f}".replace("-","−")
    at = lambda k,s,c="cagr": named.loc[(q.NAMED[k],s),c]
    whole = {r:drop.change[(r,q.FULL)] for r in q.RULES}
    bad = years[years.missed>0]
    others = 100*(sum(q.np.log1p(years.after/100)-q.np.log1p(years.before/100))-(q.np.log1p(years.after[2026]/100)-q.np.log1p(years.before[2026]/100)))
    # what the sentences below say
    good = ["breakout","revenue","pattern","order","trail"]
    assert v.verdict[good].eq("站得住").all() and v.verdict[["above","weak"]].eq("看不出來").all() and v.calmer.weak
    assert [k for k in q.RULES if v.verdict[k]!=before.verdict[k]]==["trail"] and before.verdict.trail=="可能有用" and 0<v.low.trail<.2
    assert v.gain.sort_values(ascending=False).index.tolist()==["breakout","order","trail","revenue","pattern","above","weak"]
    assert all(at("all",s)>etf.etf[s] for s in spans) and at("all",q.FULL,"mdd")>etf.etf_mdd[q.FULL]
    assert all(at(k,s)<etf.etf[s] for k in ("none","time") for s in spans) and abs(at("pick",q.FULL)-etf.etf[q.FULL])<1 and at("pick",q.FULL,"mdd")<etf.etf_mdd[q.FULL]-10
    assert max(whole.values())<-6 and min(whole.values())>-13 and not short.passed[0] and short.short[0]==q.ALL^q.bits("above")
    early = {r:drop.change[(r,"2012-16")] for r in q.RULES}
    assert 3.5<early["weak"]<5 and 3.5<early["trail"]<5 and max(early[r] for r in q.RULES if r not in ("weak","trail"))<.5
    assert side.above.on>0>side.above.off and side.weak.off<-3 and abs(side.weak.on)<.1
    assert split.low.high>0>split.low.foreign and one.low.pattern<0<one.low.revenue and one.low.order>0
    assert late.value[[f"revenue_{g}" for g in q.GROWTH]].is_monotonic_decreasing and late.value[[f"breakout_{w}" for w in q.WEEKS]].is_monotonic_increasing
    assert late.value.together_big>1.5*late.value.pool_big and late.value.together_bad>late.value.pool_bad and h.cagr[("E2","skip",q.FULL)]>h.cagr[("E2","blank",q.FULL)]
    assert len(bad)==10 and (bad.missed_mean<0).sum()==7 and others<0 and years.after[2026]-years.before[2026]>50 and (years.before==years.after)[years.missed==0].all()
    assert oldcount["empty"].sum()==115 and oldcount.evenings.sum()==731 and count["empty"].sum()==0 and audit.same.all()
    assert ((fake.low>0) | (fake.high<0)).sum()<=10 and abs(fake.value.mean())<.02
    assert v["fall_2012-16"].weak>8 and 4<v["fall_2017-26"].weak<5
    start = f"""# 第五十二輪｜總整理：強哥說的規則，哪幾條真的有用？

2026 年 12 月 25 日 · 台灣電子股，2012 年到 2026 年 12 月 18 日 · 十格帳戶，已扣成本 · 標準在計算前寫定 · 不是投資建議

**他說的選股條件站得住：買突破、營收成長、型態強的，法人在買、營收創高的先買。但他實際買的是成交最大、漲最多的熱門股，照著買沒有用。**

- **選股和大盤規則要一起用，才贏 0050。** 2017 到 2026 年，七條規則全用每年賺 {pc(at("all",q.FULL))}，0050 是 {pc(etf.etf[q.FULL])}。只用選股規則是 {pc(at("pick",q.FULL))}，途中最多跌掉 {abs(at("pick",q.FULL,"mdd")):.0f}%；只用大盤和出場規則，只有 {pc(at("time",q.FULL))}。
- **大盤規則主要讓你少跌。** 加權在季線下不買、大盤轉弱全部賣掉，都看不出能多賺。
- **他說的其他做法都沒過關。** 等拉回再買、分批買、跌破頸線就跑、照標題或扣訊單買賣，都沒有比較好。
- **程式有一個漏洞，要你決定。** 農曆年整週休市後，程式會連續 12 週一檔都不買，15 年裡發生 {len(bad)} 次。修正後，研究基準從每年 {pc(h.cagr[("Q","blank",q.FULL)])} 變 {pc(h.cagr[("Q","skip",q.FULL)])}，全部來自 2026 年；正式策略從 {pc(h.cagr[("E2","blank",q.FULL)])} 變 {pc(h.cagr[("E2","skip",q.FULL)])}。本輪用修正後的數字，正式程式還沒改，等你同意。

## 一、七條規則，各值多少？

研究基準由七條規則組成：四條決定買什麼，三條決定什麼時候買賣。這輪把 128 種開關組合全部跑一遍，算出加上某一條平均每年多賺幾點。七條加起來，剛好是「七條全用」和「隨便買電子股」的差距。

"""
    rules = table(["規則","每年多幾點（範圍）","變好的搭配","最大回檔少幾點","單獨拿掉後","判定"],
                  [[RULE[k],f"{num(r.gain)}（{num(r.low)} 至 {num(r.high)}）",f"{r.contexts:.0f}%",f"{num(r['fall_2012-16'])}／{num(r['fall_2017-26'])}",f"每年 {num(whole[k])} 點",r.verdict+("，但少跌" if k=="weak" else "")] for k,r in v.sort_values("gain",ascending=False).iterrows()])
    first = f"""
「最大回檔少幾點」的兩個數字是 2012–16 和 2017–26 年。「單獨拿掉後」是 2017–26 年其他六條不動，只少這一條。

判定標準是事前訂的：三個時期都要多賺，64 種搭配至少 75% 變好，而且範圍整段大於零，才算站得住。選股的四條，也可以用一檔一檔比的範圍代替；營收就是這樣過的。

- **突破最重要，每年多 {v.gain.breakout:.1f} 點。**
- **先買誰排第二，每年多 {v.gain.order:.1f} 點。** 主要靠營收：創兩年新高的，抱 40 天多漲 {split.value.high:.1f} 點；外資連買三天的只多 {split.value.foreign:.1f} 點，分不出是不是運氣。
- **沒跌就續抱，剛好過線。** 跌 20% 停損、從高點回落 15% 才賣，比抱滿 40 天就賣，每年多 {v.gain.trail:.1f} 點。
- **型態只在帳戶裡看得出來。** 一檔一檔比只多 {one.value.pattern:.1f} 點，分不出來。
- **大盤的兩條，要和選股規則一起用。** 隨便買的時候加上它們，每年大約少 {abs(side.above.off):.0f} 到 {abs(side.weak.off):.0f} 點；配上選股規則才不會扣分，因為賣掉後的錢有新的突破股可以買。
- **七條都留。** 2017–26 年單獨拿掉任何一條，每年都少 {abs(max(whole.values())):.0f} 到 {abs(min(whole.values())):.0f} 點。2012–16 年有兩條例外：拿掉「轉弱全部賣」或「續抱」，每年反而多 {early["weak"]:.0f} 到 {early["trail"]:.0f} 點。

## 二、選股和大盤規則，缺一不可

"""
    second = table(["帳戶","2012–16","2017–23","2024–26","2017–26","最大回檔，2017–26"],
                   [[FOUR[k],*[pc(at(k,s)) for s in spans],pc(at(k,q.FULL,"mdd"))] for k in FOUR]+[["0050 含息",*[pc(etf.etf[s]) for s in spans],pc(etf.etf_mdd[q.FULL])]])+f"""

- **隨便買，再怎麼躲大盤也輸。** 三個時期都輸 0050。
- **只靠選股，賺得和 0050 差不多，但跌得更深。** 最多跌掉 {abs(at("pick",q.FULL,"mdd")):.0f}%，0050 是 {abs(etf.etf_mdd[q.FULL]):.0f}%。
- **七條全用，三個時期都贏 0050。** 最大回檔也比較淺。

## 三、程式漏洞：農曆年後 12 週，一檔都不買

規則寫的是「收盤高過前 12 週最高價」。農曆年如果整週休市，程式仍替那一週留一格空白，接下來 12 週就算不出最高價，所以一檔都沒買。2012 年以來有 {len(bad)} 年這樣，每次大約從 2 月停到 4、5 月；{oldcount.evenings.sum()} 個週四裡有 {oldcount["empty"].sum()} 個完全空白。

發現時，原本的結果已經算完。所以我先寫定怎麼修、怎麼報告，才重算：

{table(["每年報酬","2012–16","2017–23","2024–26","2017–26","最大回檔，2017–26"],[[label,*[pc(h.cagr[(rule,weeks,s)]) for s in spans],pc(h.mdd[(rule,weeks,q.FULL)])] for label,rule,weeks in (("研究基準，修正前","Q","blank"),("研究基準，修正後","Q","skip"),("正式策略，修正前","E2","blank"),("正式策略，修正後","E2","skip"))]+[["0050 含息",*[pc(etf.etf[s]) for s in spans],pc(etf.etf_mdd[q.FULL])]])}

- **多出來的全部來自 2026 年。** 研究基準 2026 年從賺 {years.before[2026]:.0f}% 變成 {years.after[2026]:.0f}%，其他年份合起來反而略少。補回來的買進，{len(bad)} 年裡有 {(bad.missed_mean<0).sum()} 年平均賠錢。所以這是更正，不是規則變強。
- **研究基準在 2012–16 年跌得比較深。** 最大回檔從 {pc(h.mdd[("Q","blank","2012-16")])} 變成 {pc(h.mdd[("Q","skip","2012-16")])}，報酬沒變。
- **七條規則只有一條改判。** 「沒跌就續抱」從「可能有用」變成「站得住」，其他六條不變。
- **每晚追蹤目前沒受影響。** 紀錄從 2026 年 12 月開始，還沒碰過農曆年。2027 年初一是週六，應該不會整週休市。但規則不該留著這個洞，我建議修正。
- **前面各輪的數字都含這個漏洞。** 下面的總表照引舊數字，哪些結論要重跑是下一輪的工作。

## 四、總表：他怎麼說、怎麼做、有沒有用

"""
    c = cards(v,one,split)
    assert [x[1] for x in c].count(YES)==5 and len(c)==15
    listing = table(["規則","結果","他怎麼說","他怎麼做","檢驗","現在"],[[x or "—" for x in r] for r in c])+"\n"
    tone = {YES:"yes",HALF:"half",NO:"no"}
    boxes = '<div class="cards">'+"".join(f'<div class="card"><h3>{t}<em class="{tone[mark]}">{mark}</em></h3><dl>'+"".join(f"<dt>{k}</dt><dd>{MD.renderInline(x)}</dd>" for k,x in zip(("他說","他做","檢驗","現在"),rest) if x)+"</dl></div>" for t,mark,*rest in c)+"</div>"
    third = f"""
他說的話來自自動翻譯字幕和畫面，是大意，不是逐字。「本輪」是修正漏洞後的數字，其他輪照引當時的報告。

## 五、第三十三到五十一輪，各一句話

{table(["輪次","題目","結論"],[[f"[第 {k} 輪]({name(k)})",*ROUNDS[k]] for k in ROUNDS])}

第一到三十二輪見[上一次總整理](lin_round32_20261222.md)。

## 六、猜錯的地方和限制

- **我事前猜錯了。** 我猜貢獻最大的是「轉弱全部賣」和「續抱」，型態和順序看不出來。結果轉弱全部賣沒有多賺，型態和順序反而站得住。
- **站得住，不等於保證有用。** 這些規則本來就是看著同一段歷史挑出來的，這次只是沒有被推翻。他的口味則是沒看報酬就寫成規則的，兩邊的起跑點不同。
- **好處靠少數大漲股。** 突破、營收、型態都符合的股票，抱 40 天平均比全部候選股多漲 {one.value.together:.1f} 點。其中 {late.value.together_big:.0f}% 漲了三成以上，全部候選股是 {late.value.pool_big:.0f}%；但跌 15% 以上的也比較多，{late.value.together_bad:.0f}% 對 {late.value.pool_bad:.0f}%。
- **門檻可能還能更好，但要另外驗證。** 看過結果後補查：營收只要有成長就多 {late.value.revenue_0:.1f} 點，要求 20% 多 {late.value.revenue_20:.1f} 點，要求 50% 只剩 {late.value.revenue_50:.1f} 點。突破則是看得越久越好，前 12 週多 {late.value.breakout_12:.1f} 點，前 52 週多 {late.value.breakout_52:.1f} 點。
- **歷史只有一段。** 真正獨立的只有 60 季。只買電子股也是事後看好的產業，這七條拆不出這個好處。
- **先確認程式再看結果。** 修正前的帳戶和第四十三、四十四輪逐一相同；拿隨機標記代替營收試 200 次，平均只差 {abs(fake.value.mean()):.2f} 點。
- **核對。** 另寫一套程式從股價重算，{len(audit)} 項全部相符。

**下一步：把漏洞補起來，重跑會影響決定的舊結論。** 先跑三項：正式策略要不要看大盤出場、跌破頸線才出場、賺三成後放寬停利。之後再測，把「營收創高的先買」放進正式策略有沒有用。

"""
    links = """[事前設計](lin_round52/design.md) · [漏洞的修法，重算前寫定](lin_round52/addendum.md) · [上一輪](lin_round51_20261224.md) · [七條規則](lin_round52/verdict_filled.csv) · [修正前](lin_round52/verdict.csv) · [128 種組合](lin_round52/factorial_filled.csv) · [主要帳戶](lin_round52/accounts_filled.csv) · [一檔一檔比](lin_round52/stocks_filled.csv) · [修正前後](lin_round52/holes.csv) · [逐年](lin_round52/hole_years.csv) · [事後補查](lin_round52/extra_looks_filled.csv) · [核對結果](lin_round52/audit.csv)

"""
    to.with_suffix(".md").write_text(start+rules+"\n"+first+second+listing+third+links+COMMANDS,encoding="utf8",newline="\n")
    body = MD.render(start)+worth(v)+MD.render(rules+"\n"+first)+four(named,etf)+MD.render(second)+boxes+MD.render(third+links+COMMANDS)
    body = re.sub(r"<table>",'<div class="scroll"><table>',body).replace("</table>","</table></div>")
    head,tail = body.split("第三十三到五十一輪",1)
    body = head+"第三十三到五十一輪"+tail.replace('<div class="scroll">','<div class="scroll rounds">',1)
    to.with_suffix(".html").write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>強哥研究 52｜總整理：哪幾條規則有用</title><style>'
        +STYLE+old.CSS+CSS+MORE+"</style></head><body><main>"+body+"</main></body></html>",encoding="utf8",newline="\n")


if __name__=="__main__":
    render()
