import gzip, json, math, datetime as dt, statistics as st, sys
from zoneinfo import ZoneInfo
NY=ZoneInfo("America/New_York"); UTC=dt.timezone.utc; STEP=1800000
def load(coin):
    r=json.load(gzip.open('data/intraday/%s_30m.json.gz'%coin,'rt'))['rows']
    return r
def tstat(v):
    n=len(v)
    if n<8: return (n,float('nan'),float('nan'),float('nan'))
    m=sum(v)/n; s=st.stdev(v)
    return (n,100*m,(m/(s/math.sqrt(n)) if s else 0),100*sum(x>0 for x in v)/n)
def corr(a,b):
    n=len(a); ma=sum(a)/n; mb=sum(b)/n
    sa=math.sqrt(sum((x-ma)**2 for x in a)); sb=math.sqrt(sum((y-mb)**2 for y in b))
    r=sum((x-ma)*(y-mb) for x,y in zip(a,b))/(sa*sb) if sa and sb else 0
    return r, r*math.sqrt((n-2)/(1-r*r)) if abs(r)<1 else 0
OUT=[]
def rep(test,coin,h1,h2,kind='mean'):
    OUT.append((test,coin,h1,h2,kind))
for coin in ('btc','eth'):
    R=load(coin); N=len(R); T=[x[0] for x in R]; O=[x[1] for x in R]; H=[x[2] for x in R]; L=[x[3] for x in R]; Cl=[x[4] for x in R]
    idx={t:i for i,t in enumerate(T)}
    cut=T[0]+int(0.6*(T[-1]-T[0]))
    half=lambda t: 0 if t<cut else 1
    def split(samples):  # samples: list of (t, value)
        return [ [v for t,v in samples if half(t)==k] for k in (0,1)]
    def add(test,samples):
        a,b=split(samples); rep(test,coin,tstat(a),tstat(b))
    lr=lambda i,j: math.log(O[j]/O[i])
    # T1 hour of day UTC (two bars)
    for hod in range(24):
        s=[]
        for i,t in enumerate(T):
            d=dt.datetime.fromtimestamp(t/1000,UTC)
            if d.hour==hod and d.minute==0 and i+2<N and T[i+2]-t==2*STEP: s.append((t,lr(i,i+2)))
        add('hour %02d UTC'%hod,s)
    # daily (UTC) helpers
    days={}
    for i,t in enumerate(T):
        d=dt.datetime.fromtimestamp(t/1000,UTC).date(); days.setdefault(d,[]).append(i)
    dl=sorted(d for d in days if len(days[d])==48)
    def at(d,h,m=0,tz=UTC):
        t=int(dt.datetime(d.year,d.month,d.day,h,m,tzinfo=tz).astimezone(UTC).timestamp()*1000); return idx.get(t)
    # T2 sessions
    sess={'Asia 00-08 UTC':(0,8),'Europe 08-13 UTC':(8,13),'US 13-21 UTC':(13,21),'Late 21-24 UTC':(21,24)}
    for name,(a,b) in sess.items():
        s=[]
        for d in dl:
            i=at(d,a); j=at(d,b) if b<24 else at(d+dt.timedelta(days=1),0)
            if i is not None and j is not None: s.append((T[i],lr(i,j)))
        add('session '+name,s)
    # T3 day of week
    for wd,nm in enumerate(['Mon','Tue','Wed','Thu','Fri','Sat','Sun']):
        s=[]
        for d in dl:
            if d.weekday()==wd:
                i=at(d,0); j=at(d+dt.timedelta(days=1),0)
                if i is not None and j is not None: s.append((T[i],lr(i,j)))
        add('weekday '+nm,s)
    # T4/T12 weekend: CME close Fri 17:00 ET -> reopen Sun 18:00 ET; then following days
    wk=[]
    for d in dl:
        if d.weekday()==4:
            i=at(d,17,0,NY); j=at(d+dt.timedelta(days=2),18,0,NY)
            if i is None or j is None: continue
            g=lr(i,j); lvl=O[i]; mirror=O[j]*math.exp(g)
            res={}
            for nm,bars in (('24h',48),('72h',144),('120h',240)):
                seg=range(j,min(N,j+bars))
                fill=any(L[k]<=lvl<=H[k] or (g>0 and L[k]<=lvl) or (g<0 and H[k]>=lvl) for k in seg)
                mir=any((g>0 and H[k]>=mirror) or (g<0 and L[k]<=mirror) for k in seg)
                res[nm]=(fill,mir)
            k24=min(N-1,j+48); k120=min(N-1,j+240)
            wk.append((T[i],g,res,lr(j,k24),lr(j,k120)))
    for thr in (0.005,0.01):
        s=[(t,-math.copysign(1,g)*r24) for t,g,res,r24,r120 in wk if abs(g)>thr]
        add('weekend move >%.1f%% -> next 24h reversal (signed)'%(100*thr),s)
        s=[(t,-math.copysign(1,g)*r120) for t,g,res,r24,r120 in wk if abs(g)>thr]
        add('weekend move >%.1f%% -> next 5d reversal (signed)'%(100*thr),s)
        for nm in ('24h','72h','120h'):
            a,b=split([(t,(res[nm][0],res[nm][1])) for t,g,res,r24,r120 in wk if abs(g)>thr])
            f=lambda v:(len(v),100*sum(x[0] for x in v)/max(1,len(v)),100*sum(x[1] for x in v)/max(1,len(v)))
            OUT.append(('CME gap >%.1f%% filled within %s: fill%% vs mirror%%'%(100*thr,nm),coin,f(a),f(b),'gap'))
    # US session structure
    us=[]
    prev=None
    for d in dl:
        if d.weekday()<5:
            ix={k:at(d,*k,NY) for k in [(9,30),(10,0),(10,30),(15,30),(16,0)]}
            a0=at(d,0)
            if all(v is not None for v in ix.values()):
                rec=dict(t=T[ix[(9,30)]],first30=lr(ix[(9,30)],ix[(10,0)]),last30=lr(ix[(15,30)],ix[(16,0)]),sess=lr(ix[(9,30)],ix[(16,0)]),mid=lr(ix[(10,0)],ix[(15,30)]))
                rec['overnight']=lr(prev,ix[(9,30)]) if prev is not None and T[ix[(9,30)]]-T[prev]<4*86400000 else None
                # Asia (00-08 UTC) of same UTC day
                i8=at(d,8)
                rec['asia']=lr(a0,i8) if a0 is not None and i8 is not None else None
                us.append(rec); prev=ix[(16,0)]
    def addc(test,xs,ys,ts):
        res=[]
        for k in (0,1):
            p=[(x,y) for x,y,t in zip(xs,ys,ts) if half(t)==k and x is not None and y is not None]
            r,tt=corr([a for a,_ in p],[b for _,b in p]); res.append((len(p),r,tt,float('nan')))
        OUT.append((test,coin,res[0],res[1],'corr'))
    ts=[r['t'] for r in us]
    addc('corr first 30m of US session vs last 30m',[r['first30'] for r in us],[r['last30'] for r in us],ts)
    addc('corr overnight (16:00->9:30 ET) vs US session',[r['overnight'] for r in us],[r['sess'] for r in us],ts)
    addc('corr Asia session vs US session same day',[r['asia'] for r in us],[r['sess'] for r in us],ts)
    addc('corr US session vs next overnight',[r['sess'] for r in us[:-1]],[r['overnight'] for r in us[1:]],ts[:-1])
    # T8 previous-day high/low sweeps (UTC day)
    for scope in ('day','week'):
        ev={'high rejected':[], 'high accepted':[], 'low rejected':[], 'low accepted':[]}
        for n_,d in enumerate(dl[7:],7):
            if scope=='day':
                p=days[dl[n_-1]]
            else:
                p=[k for dd in dl[n_-7:n_] for k in days[dd]]
                if d.weekday()!=0: 
                    pass
            ph=max(H[k] for k in p); pl=min(L[k] for k in p)
            doneh=donel=False
            for k in days[d]:
                if not doneh and H[k]>ph:
                    doneh=True; ev['high rejected' if Cl[k]<ph else 'high accepted'].append(k)
                if not donel and L[k]<pl:
                    donel=True; ev['low rejected' if Cl[k]>pl else 'low accepted'].append(k)
        for nm,ks in ev.items():
            sign=-1 if 'high' in nm else 1   # signed so that positive = move back inside the old range (reversal)
            for lab,bars in (('4h',8),('12h',24),('24h',48)):
                s=[(T[k],sign*math.log(Cl[min(N-1,k+bars)]/Cl[k])) for k in ks if k+bars<N]
                add('prev-%s %s -> %s move back inside (signed)'%(scope,nm,lab),s)
    # T10 large daily move follow-through
    dr=[]
    for d in dl:
        i=at(d,0); j=at(d+dt.timedelta(days=1),0)
        if i is not None and j is not None: dr.append((T[i],lr(i,j)))
    for k in range(31,len(dr)-1):
        pass
    big_up=[];big_dn=[]
    for k in range(31,len(dr)-1):
        sd=st.stdev([x[1] for x in dr[k-30:k]])
        z=dr[k][1]/sd
        if z>2: big_up.append((dr[k][0],dr[k+1][1]))
        if z<-2: big_dn.append((dr[k][0],dr[k+1][1]))
    add('day after a +2 sigma day',big_up); add('day after a -2 sigma day',big_dn)
    # T18 shock bar follow-through (signed with the shock)
    absr=[abs(math.log(Cl[i]/O[i])) for i in range(N)]
    for lab,bars in (('1h',2),('4h',8),('12h',24)):
        s=[]; last=-999
        for i in range(48*30,N-bars-1):
            if i-last<8: continue
            ref=sorted(absr[i-48*30:i])[len(absr[i-48*30:i])//2]
            if absr[i]>8*ref and absr[i]>0.006:
                sg=1 if Cl[i]>O[i] else -1
                s.append((T[i],sg*math.log(Cl[i+bars]/Cl[i]))); last=i
        add('after a shock half-hour -> next %s in the same direction (signed)'%lab,s)
    # T11 volatility predictability
    rng=[(dl[k],math.log(max(H[i] for i in days[dl[k]])/min(L[i] for i in days[dl[k]]))) for k in range(len(dl))]
    xs=[rng[k][1] for k in range(len(rng)-1)]; ys=[rng[k+1][1] for k in range(len(rng)-1)]; tt=[int(dt.datetime(d.year,d.month,d.day,tzinfo=UTC).timestamp()*1000) for d,_ in rng[:-1]]
    addc('corr today range vs tomorrow range (size of move)',xs,ys,tt)
    nr=[]
    for k in range(7,len(rng)-1):
        if rng[k][1]==min(x[1] for x in rng[k-6:k+1]):
            avg=sum(x[1] for x in rng[k-6:k+1])/7
            nr.append((tt[k],math.log(rng[k+1][1]/rng[k][1])))
    add('narrowest day of 7 -> next day range growth (log ratio)',nr)
print('%-70s %-4s | %-34s | %-34s'%('test','coin','first 60% (n, mean%/r, t, up%)','last 40% (n, mean%/r, t, up%)'))
keep=[]
for test,coin,a,b,kind in OUT:
    if kind=='gap':
        print('%-70s %-4s | n=%3d fill %5.1f%% mirror %5.1f%%        | n=%3d fill %5.1f%% mirror %5.1f%%'%(test,coin,a[0],a[1],a[2],b[0],b[1],b[2])); continue
    f=lambda x:'n=%4d %+7.3f t=%+5.2f up=%4.1f'%x if kind=='mean' else 'n=%4d r=%+5.2f t=%+5.2f       '%x[:3]
    star=''
    if not any(math.isnan(v) for v in (a[2],b[2])) and a[2]*b[2]>0 and abs(a[2])>=2 and abs(b[2])>=2: star=' ***'; keep.append((test,coin))
    elif not any(math.isnan(v) for v in (a[2],b[2])) and a[2]*b[2]>0 and abs(a[2])>=1.5 and abs(b[2])>=1.5: star=' *'
    if len(sys.argv)>1 or star or not test.startswith(('hour','weekday')): print('%-70s %-4s | %-34s | %-34s%s'%(test,coin,f(a),f(b),star))
print('\nSURVIVORS (|t|>=2 same sign in both parts):',keep)
