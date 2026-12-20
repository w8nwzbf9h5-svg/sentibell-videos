import gzip, json, math, datetime as dt, statistics as st
from zoneinfo import ZoneInfo
NY=ZoneInfo("America/New_York"); UTC=dt.timezone.utc
HOL="""2024-01-01 2024-01-15 2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-04 2024-09-02 2024-11-28 2024-12-25
2025-01-01 2025-01-09 2025-01-20 2025-02-17 2025-04-18 2025-05-26 2025-06-19 2025-07-04 2025-09-01 2025-11-27 2025-12-25
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25""".split()
EARLY="2024-07-03 2024-11-29 2024-12-24 2025-07-03 2025-11-28 2025-12-24 2026-11-27 2026-12-24".split()
FOMC="""2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18 2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09""".split()
def load(coin):
    r=json.load(gzip.open('data/intraday/%s_30m.json.gz'%coin,'rt'))['rows']
    return {x[0]:x for x in r}, r[0][0], r[-1][0]
def ms(d,h,m): return int(dt.datetime(d.year,d.month,d.day,h,m,tzinfo=NY).astimezone(UTC).timestamp()*1000)
def analyse(coin):
    K,t0,t1=load(coin)
    def px(d,h,m):
        x=K.get(ms(d,h,m)); return x[1] if x else None
    days=[]; d=dt.datetime.fromtimestamp(t0/1000,UTC).date()+dt.timedelta(days=1); end=dt.datetime.fromtimestamp(t1/1000,UTC).date()-dt.timedelta(days=1)
    while d<=end:
        s=d.isoformat()
        if d.weekday()<5 and s not in HOL and s not in EARLY:
            T={k:px(d,*k) for k in [(8,0),(8,30),(9,30),(10,30),(11,0),(11,30),(16,0)]}
            if all(v for v in T.values()):
                bars=[]
                t=ms(d,8,0)
                while t<ms(d,16,0):
                    x=K.get(t); 
                    if x: bars.append(abs(math.log(x[4]/x[1])))
                    t+=1800000
                r=lambda a,b: math.log(T[b]/T[a])
                days.append(dict(date=s,A=r((8,30),(11,30)),B=r((8,0),(11,0)),pre=r((8,30),(9,30)),h1=r((9,30),(10,30)),rest=r((10,30),(16,0)),sess=r((9,30),(16,0)),maxbar=max(bars),medbar=st.median(bars)))
        d+=dt.timedelta(days=1)
    # shock days: one half-hour bar far larger than what was normal over the previous 60 trading days
    for i,x in enumerate(days):
        ref=[y['medbar'] for y in days[max(0,i-60):i]] or [x['medbar']]
        x['shock']=x['maxbar']>6*st.median(ref)
        x['normal']=not x['shock'] and x['date'] not in FOMC
    return K,days
def stat(v):
    n=len(v); up=sum(x>0 for x in v)/n; band=1.96*math.sqrt(.25/n)
    return n,100*up,100*band,100*sum(v)/n,100*st.median(v)
def line(name,v):
    n,up,band,mean,med=stat(v); flag='' if abs(up-50)<=band else '  <-- outside chance band'
    print('   %-46s n=%3d  up %4.1f%% (chance 50±%.1f)  mean %+.2f%%  median %+.2f%%%s'%(name,n,up,band,mean,med,flag))
for coin in ('btc','eth'):
    K,days=analyse(coin)
    print('\n=====',coin.upper(),'| US trading days',len(days),days[0]['date'],'->',days[-1]['date'],'| shock days',sum(x['shock'] for x in days),'| FOMC days',sum(x['date'] in FOMC for x in days),'| normal days',sum(x['normal'] for x in days))
    for label,sel in (('ALL TRADING DAYS',days),('NORMAL DAYS (no shock bar, no Fed decision)',[x for x in days if x['normal']])):
        print(' --',label)
        line('8:30-11:30 ET (1h before + 2h after open)',[x['A'] for x in sel])
        line('8:00-11:00 ET (1.5h before + 1.5h after)',[x['B'] for x in sel])
        line('hour before the open 8:30-9:30',[x['pre'] for x in sel])
        line('first hour 9:30-10:30',[x['h1'] for x in sel])
        line('rest of session 10:30-16:00',[x['rest'] for x in sel])
        line('whole session 9:30-16:00',[x['sess'] for x in sel])
        line('IF first hour UP -> rest of session',[x['rest'] for x in sel if x['h1']>0])
        line('IF first hour DOWN -> rest of session',[x['rest'] for x in sel if x['h1']<0])
        line('IF first hour UP > +0.5% -> rest',[x['rest'] for x in sel if x['h1']>0.005])
        line('IF first hour DOWN < -0.5% -> rest',[x['rest'] for x in sel if x['h1']<-0.005])
        line('IF pre-open hour UP -> first hour',[x['h1'] for x in sel if x['pre']>0])
        line('IF pre-open hour DOWN -> first hour',[x['h1'] for x in sel if x['pre']<0])
        line('IF window 8:30-11:30 UP -> 11:30-16:00',[x['sess']-( x['A']-x['pre']) for x in sel if x['A']>0])
        line('IF window 8:30-11:30 DOWN -> 11:30-16:00',[x['sess']-( x['A']-x['pre']) for x in sel if x['A']<0])
        same=sum((x['h1']>0)==(x['rest']>0) for x in sel)/len(sel); print('   first hour and rest of session in the same direction: %.1f%%'%(100*same))
    nd=[x for x in days if x['normal']]
    for Y in ('2024','2025','2026'):
        s=[x for x in nd if x['date'].startswith(Y)]
        u=[x['rest'] for x in s if x['h1']>0]; dn=[x['rest'] for x in s if x['h1']<0]
        print('   %s normal days n=%d | window A up %.0f%% | h1 up->rest up %.0f%% (n%d) | h1 down->rest up %.0f%% (n%d) | price that year %+.0f%%'%(Y,len(s),100*sum(x['A']>0 for x in s)/len(s),100*sum(v>0 for v in u)/len(u),len(u),100*sum(v>0 for v in dn)/len(dn),len(dn),100*(math.exp(sum(x['sess'] for x in s))-1)))
    # activity by half-hour slot (ET), trading days only
    slot={}
    ds=set(x['date'] for x in days)
    for t,x in K.items():
        loc=dt.datetime.fromtimestamp(t/1000,UTC).astimezone(NY)
        if loc.date().isoformat() in ds: slot.setdefault((loc.hour,loc.minute),[]).append(abs(math.log(x[4]/x[1])))
    avg={k:sum(v)/len(v) for k,v in slot.items()}; tot=sum(avg.values())
    top=sorted(avg.items(),key=lambda kv:-kv[1])[:8]
    print('   busiest half-hours ET (mean abs move):',', '.join('%02d:%02d %.2f%%'%(h,m,100*v) for (h,m),v in top))
    win=lambda a,b: sum(v for (h,m),v in avg.items() if a<=h*60+m<b)/tot
    print('   share of the 24h movement: 8:30-11:30 = %.1f%% (3h = 12.5%% of the day) | 9:30-16:00 = %.1f%% (27.1%% of the day) | quietest 3h block = %.1f%%'%(100*win(510,690),100*win(570,960),100*min(win(s,s+180) for s in range(0,1260,30))))
