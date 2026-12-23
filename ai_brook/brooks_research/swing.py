from engine import *
SWING=[(8,12,40),(10,15,60),(12,15,60),(10,10,60),(12,18,80),(15,15,80)]
def groups(df):
    d=df.copy()
    t=d.t.to_numpy()
    i=d.i.to_numpy()
    def close(j):return bars[i,3,t-j]*bars[i,6,t-j]
    strength=(close(0)/close(120))/(m[t]/m[t-120])-1
    fast=pd.Series(m).rolling(20).mean().to_numpy()
    regime=bull[t]&(fast[t]>fast[t-5])
    stable=d.atr<=.035
    family=d.rule.isin(['H2','EMA','BOP','GAP20'])
    for name,cond in [('trend',family),('turn',d.rule.isin(['RECLAIM','MTR','TR'])),('break',d.rule=='BO'),
                      ('dip',d.rule.isin(['LOW','PULL'])),('pressure',d.rule=='TREND')]:
        for filt,mask in [('all',True),('market',regime),('leader',strength>=.15),('stable',stable),('steady',stable&regime),('liquid',d.amount>=5e8)]:
            yield name+'_'+filt,d[cond&mask].drop_duplicates('id')
def run(phase):
    df,end=load(phase,82)
    rows=[]
    for cfg in SWING:
        d=single(df,cfg,end)
        for k,g in groups(d):
            x=select(g,2,10)
            rows.append(dict(rule=k,config=str(cfg),**stats(x)))
    result=pd.DataFrame(rows)
    result.to_csv(root/('swing_'+phase+'.csv'),index=False)
    print(result.query("n>=80 and win>=60").sort_values('mean',ascending=False).round(2).head(20).to_string(index=False))
    print(result.sort_values('mean',ascending=False).drop_duplicates('rule').head(8).round(2).to_string(index=False))
if __name__=='__main__':
    import sys
    run(sys.argv[1])
