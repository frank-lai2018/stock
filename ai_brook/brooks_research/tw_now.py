"""第八十七階段第 8 項：只選電子的逐年結果、虧損的月份，以及現在的大盤狀態過去如何。規則見 goal80/protocol.md 的亥之八十七。

用法：python tw_now.py show　需要先跑 tw_main.py run
"""
import sys
if len(sys.argv)<2:sys.exit(__doc__)
sys.argv=['x.py','_']
from tw_main import *
from book_now import months
OUT=Path(__file__).resolve().parent/'goal80';table()
z=pd.read_csv(OUT/'tw_main.csv',encoding='utf-8-sig');z=z[z.名單.isin(['甲','乙','丙'])];z['年']=z.月份.str[:4];f=lambda v:f'{(v>0).mean()*100:.0f}/{v.mean()*100:+.1f}({len(v)})'
for ex in ('現行','10%／120日'):x=z[(z.出場==ex)&z.允許];t=x.groupby(['年','名單']).r.agg(f).unstack().reindex(columns=['甲','乙','丙']).fillna('—');print('\n允許的月份，出場',ex,'勝率/平均(籃)');print(t.T.to_string())
y=z[(z.名單=='乙')&z.允許];print('\n只選電子、允許的月份，虧損的籃子');print(y[(y.出場=='現行')&(y.r<=0)][['月份','r','日','深']].assign(r=lambda q:(q.r*100).round(1),深=lambda q:(q.深*100).round(1)).T.to_string());w=y[(y.出場=='10%／120日')&(y.r<=0)];print('短期版虧損',len(w),'籃，平均',round(w.r.mean()*100,1),'%，虧超過 20% 的月份',w[w.r<=-.2].月份.tolist())
# 大盤狀態
i=pd.concat([pd.read_csv(cache/'index_1990.csv').set_index('trade_date').close,(b:=pd.read_csv(cache/'index_1997.csv').set_index('trade_date').close)[b.index>'1999-12-31']]);i=i[~i.index.duplicated()].sort_index();i=i[i.index<='2026-12-22'];st=months(i.index.to_numpy(str),i.to_numpy());st.index=st.index.str[:7];st=st[~st.index.duplicated(keep='last')];five=(i/i.rolling(1240,min_periods=700).mean()-1);five.index=five.index.str[:7];five=five[~five.index.duplicated(keep='last')]
z['連續']=z.月份.map(st.run);z['結束後']=z.月份.map(st.gap15);z['高出五年']=z.月份.map(five)*100;z['狀態']=np.select([z.連續>=20,z.結束後<10],['走過頭，連續 20 個月以上','長走勢結束後 10 個月內'],'允許')
for ex in ('現行','10%／120日'):
    x=z[z.出場==ex];print('\n大盤狀態，出場',ex);print(x.groupby(['狀態','名單']).r.agg(f).unstack()[['甲','乙','丙']].to_string());q=x[x.狀態!='允許'];q=q.assign(波=pd.cut(q.月份.str[:4].astype(int),[1990,2000,2006,2010,2016,2019,2023,2026],labels=['1997–2000','2004–06','2007–10','2011–16','2017–19','2020–23','2024–26']));print(q.groupby(['狀態','波','名單'],observed=True).r.agg(f).unstack()[['甲','乙','丙']].to_string());h=x[x.高出五年>=45];print('指數高出五年均價 45% 以上：',h.groupby('名單').r.agg(f).to_dict(),'月份',h[h.名單=='甲'].月份.min(),'至',h[h.名單=='甲'].月份.max())
    for k in ('走過頭，連續 20 個月以上','長走勢結束後 10 個月內'):v=x[(x.名單=='乙')&(x.狀態==k)];print('只選電子',k,'途中最深中位',round(v.深.median()*100,1),'最深',round(v.深.min()*100,1),'持有中位',v.日.median())
p=panel('台股new');g=groups(p.codes);t=p.n-1;o,a,e,S=names(p,g,t);mem=pd.read_csv(cache/'long_members.csv',dtype={'stock_id':str}).set_index('stock_id');print('\n最新資料日',p.dates[t],'合格',len(a),'其中電子',int(e.sum()),'電子減非電子的漲幅差',{k:round(v*100,1) for k,v in S.items()});c=p.last[a];ch=lambda w,m:round(float(np.nanmean((c[m,t]/c[m,t-w]-1)))*100,1);print('近 60/120/250 日平均漲幅，電子',[ch(w,e) for w in (60,120,250)],'非電子',[ch(w,~e) for w in (60,120,250)]);semi=g[a]=='半導體';print('半導體',[ch(w,semi) for w in (60,120,250)],'檔數',int(semi.sum()));print('目前的電子 S1 排名（不是買進建議）',[f"{p.codes[k]} {mem.name.get(str(p.codes[k]),'')}" for k in o['乙']]);print('大盤：連續',int(st.run.iloc[-1]),'個月，高出五年',round(float(five.iloc[-1])*100,1),'%')
z.to_csv(OUT/'tw_main_state.csv',index=False,encoding='utf-8-sig',float_format='%.4f')
