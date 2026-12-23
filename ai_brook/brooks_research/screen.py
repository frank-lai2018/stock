"""Historical end-of-day signal replay, without using subsequent bars."""
from signals import *
def screen(asof,held=()):
    t=dates.searchsorted(asof)
    if t>=len(dates) or dates[t]!=asof or t<124:
        raise ValueError('請指定快照中有 125 個交易日暖機的交易日')
    frame=[]
    if not (bull[t] and m[t-19:t+1].mean()>m[t-24:t-4].mean()):
        return []
    for i in range(0,len(codes),100):
        a=bars[i:i+100,:,:t+1]
        # Compute the full EMA history for the short list passing basic rules.
        c=a[:,3,-1]
        amt=a[:,5,-20:].mean(axis=1)
        mask=(c>=10)&(amt>=2e7)&~np.isin(codes[i:i+100],held)
        if not mask.any():continue
        b=a[mask]
        o,h,l,p,v,money,f=b.transpose(1,0,2)
        h,l,p=h*f,l*f,p*f
        avg=ema(p,20)
        slow=p[:,-60:].mean(axis=1)
        prev=lag(p)
        tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
        vol=tr[:,-14:].mean(axis=1)/p[:,-1]
        ok=(np.isfinite(p[:,-125:]).all(axis=1)&(h[:,-1]>l[:,-1])&
            (abs(p[:,-60:]/prev[:,-60:]-1).max(axis=1)<=.105)&(vol<=.035)&
            (avg[:,-1]>avg[:,-6])&(avg[:,-1]>slow)&(slow>p[:,-70:-10].mean(axis=1))&
            (l[:,-1]<=1.02*avg[:,-1])&(p[:,-1]>=avg[:,-1])&(l[:,-1]<=l[:,-6:-1].min(axis=1)))
        for k in np.flatnonzero(ok):
            frame.append(dict(stock_id=int(codes[i:i+100][mask][k]),close=float(c[mask][k]),
                amount=float(amt[mask][k]),atr_pct=round(100*vol[k],4),ema20=round(avg[k,-1]/f[k,-1],4)))
    return sorted(frame,key=lambda s:(-s['amount'],s['stock_id']))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='A 系列歷史收盤候選，須另外提供已持有代碼。')
    parser.add_argument('date')
    parser.add_argument('--held',type=int,nargs='*',default=[])
    args=parser.parse_args()
    names=screen(args.date,args.held)
    print('符合檔數',len(names),'次日觀察名單上限',min(2,max(0,10-len(set(args.held)))))
    for item in names[:min(2,max(0,10-len(set(args.held))))]:print(item)
