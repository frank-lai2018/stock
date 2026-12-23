"""Out-of-event tests for the exit rules, and the same exits bought in normal markets."""
import sys,warnings;warnings.filterwarnings('ignore',category=RuntimeWarning)
from goal_hold import *
SAVE=dict(index=False,encoding='utf-8-sig',float_format='%.4f')
EXITS=[('+50',720),('+100',720),('trail',720),('time',720)]
def paths(t,i,rule,H,marked=False):
    """marked=True values unfinished trades at the last close, for the 2025 crash only."""
    if t+H<n:return outcome2(i,t,rule,H)[0]
    return outcome2(i,t,rule,n-1-t)[0] if marked else np.full(len(i),np.nan)
def loo():
    E=[t for t in triggers(.25) if t+720<n];out=[]
    for mode in ('觸發就買','站上60日線'):
        S=E if mode=='觸發就買' else [next(u for u in range(t,n) if index[u]>ma60[u]) for t in E];S=[t for t in S if t+720<n]
        X={t:factors(t) for t in S};names=[r for r in RULES if all(X[t][RULES[r][0]].notna().mean()>.6 for t in S)];sets=[(r,) for r in names]+list(combinations(names,2));T={}
        for rule,H in EXITS:
            for t in S:
                full=pd.Series(paths(t,X[t].i.to_numpy(),rule,H),index=X[t].i)
                for s in sets:v=full.loc[chosen(X[t],s)].dropna();T.setdefault((s,rule),[]).append(((v>0).mean()*100,v.mean()*100))
        for k,t in enumerate(S):
            rest=[j for j in range(len(S)) if j!=k];sc={a:(np.mean([v[j][0] for j in rest]),np.mean([v[j][1] for j in rest])) for a,v in T.items()}
            good=[a for a in sc if sc[a][1]>=50] or list(sc);b=max(good,key=lambda a:sc[a]);out.append(dict(mode=mode,left_out=dates[t],chosen='＋'.join(b[0]),exit=b[1],others_win=sc[b][0],others_mean=sc[b][1],win=T[b][k][0],mean=T[b][k][1]))
        for rule,_ in EXITS:
            v=[T[a] for a in T if a[1]==rule];print(mode,rule,'選股法',len(v),'平均達標',sum(np.mean([a for a,_ in q])>=80 and np.mean([m for _,m in q])>=50 for q in v),'每次都達標',sum(all(a>=80 and m>=50 for a,m in q) for q in v))
    z=pd.DataFrame(out);z.to_csv(OUT/'leave_one_out_exits.csv',**SAVE);print(z.round(0).to_string(index=False));print(z.groupby('mode')[['win','mean']].mean().round(1).to_string())
    t=next(t for t in triggers(.25) if dates[t].startswith('2025'))
    for nm,u in (('觸發就買',t),('站上60日線',next(u for u in range(t,n) if index[u]>ma60[u]))):
        x=factors(u)
        for pool,i in (('20檔',chosen(x,CASES['大型低淨值比'])),('全部',x.i.to_numpy())):
            print('2025 截至',dates[-1],nm,pool,{rule:f'{np.nanmean(r>0)*100:.0f}% {np.nanmean(r)*100:+.0f}% 已賺五成 {np.nanmean(r>=.485)*100:.0f}%' for rule,_ in EXITS for r in [paths(u,i,rule,720,True)]})
def normal():
    p=pd.read_pickle(cache/'goal_panel.pkl');p=p[(p.drawdown<.20)&(p.t+720<n)].reset_index(drop=True);cols={}
    for rule,H in (('+50',720),('+100',720),('trail',720),('time',720)):cols[rule]=np.concatenate([outcome2(g.i.to_numpy(),t,rule,H)[0] for t,g in p.groupby('t',sort=True)])
    p=p.sort_values(['t','i']).reset_index(drop=True);flag={r:((p[k]*s).groupby(p.t).rank(pct=True)>.8).to_numpy() for r,(k,s) in RULES.items()};early=(p.date<'2017').to_numpy();rows=[]
    for rule,y in cols.items():
        for s in [()]+[(r,) for r in RULES]+list(combinations(RULES,2)):
            m=np.isfinite(y)
            for r in s:m=m&flag[r]
            row=dict(exit=rule,rule='＋'.join(s) or '全體')
            for tag,w in (('dev',early),('test',~early)):v=y[m&w];row|={tag+'_n':len(v),tag+'_win':(v>0).mean()*100 if len(v) else np.nan,tag+'_mean':v.mean()*100 if len(v) else np.nan,tag+'_hit50':(v>=.485).mean()*100 if len(v) else np.nan}
            rows.append(row)
    z=pd.DataFrame(rows);z.to_csv(OUT/'normal_exits.csv',**SAVE);b=z[(z.dev_n>=200)&(z.test_n>=200)]
    print('\n平時，最長 720 日，組合',len(z),'樣本足夠',len(b));print(z[z.rule=='全體'].round(1).to_string(index=False))
    for tag in ('dev','test'):print(tag,'達標',int(((b[tag+'_win']>=80)&(b[tag+'_mean']>=50)).sum()),'最高勝率',round(b[tag+'_win'].max(),1),'最高均值',round(b[tag+'_mean'].max(),1),'最高賺五成比例',round(b[tag+'_hit50'].max(),1))
    print(b.sort_values('dev_win',ascending=False).groupby('exit').head(2).round(1).to_string(index=False))
if __name__=='__main__':
    pd.set_option('display.unicode.east_asian_width',True);pd.set_option('display.width',240);pd.set_option('display.max_columns',30)
    {'loo':loo,'normal':normal}[sys.argv[1]]()
