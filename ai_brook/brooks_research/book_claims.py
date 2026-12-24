"""照字面檢驗「回檔後通常會再測前高」：不設停損，看多久內會碰到前高，並和同一天、同樣距離的隨機股票比較。

用法：python book_claims.py
"""
from book_scan import *
SET=('H1','GB20','MAGB','H2MA','WEDGE','DBBF','DEEP','TRB')
def touch(a):
    tag,part,parts=a;p=Panel(tag);d,c=sample(p,'DWM');keep=d.setup.isin(SET).to_numpy();d=d[keep].iloc[part::parts].reset_index(drop=True);c=c[keep][part::parts];g=(d.top/p.o[d.i,d.t+1]-1).to_numpy('float32');out=np.zeros((len(d),2,2),'float32');hi=p.window(480)[0]
    for k in range(0,len(d),4000):
        w=slice(k,k+4000);t=d.t.to_numpy()[w]
        for j,i in enumerate((d.i.to_numpy()[w],c[w,0])):
            h=hi[i,t+1]/p.o[i,t+1][:,None]>=(1+g[w])[:,None]*(1-EPS);out[w,j,0]=h[:,:120].any(1);out[w,j,1]=h.any(1)
    d['gap']=g
    for j,n in enumerate(('訊號','隨機')):
        for m,q in enumerate(('半年','兩年')):d[n+q]=out[:,j,m]
    return d[d.gap>.02]
if __name__=='__main__':
    table()
    with ProcessPoolExecutor(2) as pool:d=pd.concat(pool.map(touch,[('old',0,1),('new',0,1)]),ignore_index=True)
    g=d.groupby(['frame','setup']).agg(筆數=('gap','size'),前高距離=('gap',lambda v:v.median()*100),**{k:(k,lambda v:v.mean()*100) for k in ('訊號半年','隨機半年','訊號兩年','隨機兩年')}).reset_index();g['週期']=g.frame.map(FRAMES);g['型態']=g.setup.map(NAMES);g=g[['週期','型態','筆數','前高距離','訊號半年','隨機半年','訊號兩年','隨機兩年']];g.to_csv(OUT/'book_claims.csv',index=False,encoding='utf-8-sig',float_format='%.2f');print(g.round(1).to_string(index=False))
