import gzip, json, math, statistics as st, datetime as dt
def gz(n): return json.load(gzip.open('data/intraday/%s.json.gz'%n,'rt'))['rows']
US={x[0]:x[1] for x in gz('usdt_coinbase_1h')}
def tst(v):
    n=len(v)
    if n<8: return 'n=%d'%n
    m=sum(v)/n; s=st.stdev(v); return 'n=%3d mean %+.2f%% t=%+.2f up %.0f%%'%(n,100*m,m/(s/math.sqrt(n)) if s else 0,100*sum(x>0 for x in v)/n)
def spear(a,b):
    def rk(v):
        o=sorted(range(len(v)),key=lambda i:v[i]); r=[0]*len(v)
        for i,j in enumerate(o): r[j]=i
        return r
    ra,rb=rk(a),rk(b); n=len(a); ma=(n-1)/2
    num=sum((x-ma)*(y-ma) for x,y in zip(ra,rb)); den=sum((x-ma)**2 for x in ra)
    return num/den
H=3600000
for coin in ('btc','eth'):
    BN={x[0]:x[1] for x in gz(coin+'_30m')}; CB={x[0]:x[1] for x in gz(coin+'_coinbase_1h')}
    ts=sorted(t for t in CB if t in BN and t%H==0)
    prem={}; raw={}
    for t in ts:
        raw[t]=CB[t]/BN[t]-1
        if t in US: prem[t]=CB[t]/(BN[t]*US[t])-1
    print('\n=====',coin.upper(),'hours',len(ts),'with usdt',len(prem),'| premium bps pctiles',[round(1e4*sorted(prem.values())[int(p*(len(prem)-1))],1) for p in (.05,.25,.5,.75,.95)])
    # daily series
    days={}
    for t,v in prem.items(): days.setdefault(t//86400000,[]).append((t,v))
    dk=sorted(d for d in days if len(days[d])>=20)
    px={d:BN.get(d*86400000) for d in dk}
    def series(sel):
        out=[]
        for d in dk:
            v=[x for t,x in days[d] if sel((t//H)%24)]
            out.append(sum(v)/len(v) if v else None)
        return out
    def roll(v,n,need):
        o=[]
        for i in range(len(v)):
            w=[x for x in v[max(0,i-n+1):i+1] if x is not None]; o.append(sum(w)/len(w) if len(w)>=need else None)
        return o
    def z(v,win=180,need=60):
        o=[]
        for i in range(len(v)):
            if v[i] is None: o.append(None); continue
            w=[x for x in v[max(0,i-win+1):i+1] if x is not None]
            if len(w)<need: o.append(None); continue
            s=st.stdev(w); o.append((v[i]-sum(w)/len(w))/s if s else 0)
        return o
    n=len(dk); cut=int(0.6*n)
    # value known at end of day d -> forward from open of d+1
    def fwd(i,h):
        a=px.get(dk[i]+1); b=px.get(dk[i]+1+h)
        return math.log(b/a) if a and b else None
    for label,sel in (('all 24 hours',lambda h:True),('US hours 13-21 UTC',lambda h:13<=h<21),('non-US hours',lambda h:not 13<=h<21)):
        d1=series(sel)
        for win in (1,3,7,14):
            zz=z(roll(d1,win,max(1,win//2+1)))
            row=[]
            for h in (1,3,7):
                res=[]
                for lo,hi in ((0,cut),(cut,n)):
                    p=[(zz[i],fwd(i,h)) for i in range(lo,hi) if zz[i] is not None and fwd(i,h) is not None]
                    res.append(spear([a for a,_ in p],[b for _,b in p]))
                row.append('fwd%dd rho %+.2f/%+.2f'%(h,res[0],res[1]))
            print('  daily premium (%s), %2d-day mean, z:  %s'%(label,win,'   '.join(row)))
    # chosen spec check: all hours, 7-day mean; non-overlapping weekly samples
    zz=z(roll(series(lambda h:True),7,4))
    for lo,hi,nm in ((0,cut,'first 60%'),(cut,n,'last 40%'),(0,n,'whole')):
        for off in (0,3):
            idx=[i for i in range(lo+off,hi,7) if zz[i] is not None and fwd(i,7) is not None]
            hi_=[fwd(i,7) for i in idx if zz[i]>0.5]; lo_=[fwd(i,7) for i in idx if zz[i]<-0.5]
            print('  weekly non-overlap (%s, offset %d): premium high -> %s | premium low -> %s'%(nm,off,tst(hi_),tst(lo_)))
    # all days (overlapping) summary for communication
    allh=[fwd(i,7) for i in range(n) if zz[i] is not None and fwd(i,7) is not None and zz[i]>1]; alll=[fwd(i,7) for i in range(n) if zz[i] is not None and fwd(i,7) is not None and zz[i]<-1]
    print('  all days z>1:',tst(allh),'| z<-1:',tst(alll))
    for Y in (2024,2025,2026):
        ii=[i for i in range(n) if dt.datetime.utcfromtimestamp(dk[i]*86400).year==Y and zz[i] is not None and fwd(i,7) is not None]
        a=[fwd(i,7) for i in ii if zz[i]>0.5]; b=[fwd(i,7) for i in ii if zz[i]<-0.5]
        print('  %d: high -> mean %+.2f%% up %.0f%% (n%d) | low -> mean %+.2f%% up %.0f%% (n%d)'%(Y,100*sum(a)/len(a),100*sum(x>0 for x in a)/len(a),len(a),100*sum(b)/len(b),100*sum(x>0 for x in b)/len(b),len(b)))
    # intraday: 24h mean premium z vs trailing 30d of hourly 24h-means -> forward returns, non-overlapping
    hs=[t for t in ts if t in prem]; pv=[prem[t] for t in hs]
    m24=[sum(pv[i-23:i+1])/24 if i>=23 else None for i in range(len(hs))]
    hc=int(0.6*len(hs))
    for hor in (4,12,24,72):
        res=[]
        for lo,hi in ((0,hc),(hc,len(hs))):
            up=[];dn=[]
            for i in range(max(lo,24*30+24),hi-hor-1,hor):
                w=[x for x in m24[i-24*30:i+1:6] if x is not None]
                if len(w)<60 or hs[i+hor]-hs[i]!=hor*H: continue
                s=st.stdev(w); zz_=(m24[i]-sum(w)/len(w))/s if s else 0
                r=math.log(BN[hs[i+hor]]/BN[hs[i]])
                if zz_>1: up.append(r)
                if zz_<-1: dn.append(r)
            res.append('high: %s | low: %s'%(tst(up),tst(dn)))
        print('  intraday 24h premium -> next %2dh  first60: %s\n%32slast40: %s'%(hor,res[0],'',res[1]))
