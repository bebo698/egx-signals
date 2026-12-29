# -*- coding: utf-8 -*-
import json, statistics, os
P = json.load(open(os.environ.get('PRICES','/tmp/prices2.json')))
COST = 0.003; MAX_HOLD = 10; R = 2.0

def roll_mean(xs, n):
    out = [None]*len(xs); s = 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n: s -= xs[i-n]
        if i >= n-1: out[i] = s/n
    return out

def roll_std(xs, n):
    out = [None]*len(xs); s = 0.0; s2 = 0.0
    for i, x in enumerate(xs):
        s += x; s2 += x*x
        if i >= n: s -= xs[i-n]; s2 -= xs[i-n]*xs[i-n]
        if i >= n-1:
            m = s/n; v = max(s2/n - m*m, 0)
            out[i] = v**0.5
    return out

def rsi_series(cl, n=14):
    out = [None]*len(cl)
    if len(cl) < n+1: return out
    g = l = 0.0
    for i in range(1, n+1):
        d = cl[i]-cl[i-1]; g += max(d,0); l += max(-d,0)
    ag, al = g/n, l/n
    out[n] = 100-100/(1+ag/al) if al else 100.0
    for i in range(n+1, len(cl)):
        d = cl[i]-cl[i-1]
        ag = (ag*(n-1)+max(d,0))/n; al = (al*(n-1)+max(-d,0))/n
        out[i] = 100-100/(1+ag/al) if al else 100.0
    return out

def prep(rows):
    o=[r[1] for r in rows]; h=[r[2] for r in rows]; l=[r[3] for r in rows]
    c=[r[4] for r in rows]; v=[(r[5] or 0) for r in rows]
    m20=roll_mean(c,20); m50=roll_mean(c,50); m200=roll_mean(c,200)
    r14=rsi_series(c,14); sd20=roll_std(c,20)
    bbw=[None if (m is None or s is None or m==0) else 2*s/m for m,s in zip(m20,sd20)]
    v20=roll_mean(v,20)
    return dict(o=o,h=h,l=l,c=c,v=v,m20=m20,m50=m50,m200=m200,r14=r14,bbw=bbw,v20=v20)

def lowof(l,a,b): return min(l[max(0,a):b+1])
def highof(h,a,b): return max(h[max(0,a):b+1])

def p_pullback(X,i):
    m20,m50,m200,r,c = X['m20'][i],X['m50'][i],X['m200'][i],X['r14'][i],X['c'][i]
    if None in (m20,m50,m200,r): return None
    if c>m50 and m50>m200 and abs(c/m20-1)<=0.015 and 40<=r<=65:
        return dict(stop=lowof(X['l'],i-9,i))
def p_retest(X,i):
    if i<30: return None
    prior=highof(X['h'],i-30,i-11)
    broke=any(X['c'][j]>prior for j in range(i-9,i+1))
    m20=X['m20'][i]
    if broke and prior<=X['c'][i]<=prior*1.02 and m20 and X['c'][i]>m20:
        return dict(stop=prior*0.97)
def p_high52(X,i):
    if i<252: return None
    hi=max(X['c'][i-252:i]); v20=X['v20'][i]
    if hi and v20 and X['c'][i]>hi and X['v'][i]>=1.5*v20:
        return dict(stop=lowof(X['l'],i-4,i))
def p_engulf(X,i):
    if i<25: return None
    o1,c1=X['o'][i-1],X['c'][i-1]; o2,c2=X['o'][i],X['c'][i]
    if X['c'][i-3]>X['c'][i-1] and c1<o1 and c2>o2 and c2>=o1 and o2<=c1:
        return dict(stop=min(X['l'][i-1],X['l'][i])*0.995)
def p_hammer(X,i):
    o,h,l,c=X['o'][i],X['h'][i],X['l'][i],X['c'][i]
    rng=h-l
    if rng<=0: return None
    body=abs(c-o); lower=min(o,c)-l; upper=h-max(o,c); m50=X['m50'][i]
    if lower>=2*body and upper<=body and c>o and m50 and abs(c/m50-1)<=0.04:
        return dict(stop=l*0.99)
def p_cross(X,i):
    m20,m50,m20p,m50p=X['m20'][i],X['m50'][i],X['m20'][i-1],X['m50'][i-1]
    if None in (m20,m50,m20p,m50p): return None
    if m20p<=m50p and m20>m50 and X['c'][i]>m20:
        return dict(stop=lowof(X['l'],i-9,i))
def p_gap(X,i):
    prev_h=X['h'][i-1]; o=X['o'][i]; rng=X['h'][i]-X['l'][i]
    if rng>0 and o>prev_h*1.005 and X['c'][i]>o and (X['c'][i]-o)>0.3*rng:
        return dict(stop=prev_h*0.995)
def p_squeeze(X,i):
    if i<260: return None
    w=[x for x in X['bbw'][i-249:i+1] if x is not None]
    if len(w)<200: return None
    cur=X['bbw'][i]
    if cur is None: return None
    thr=sorted(w)[int(0.2*len(w))]
    if cur<=thr and X['c'][i]>X['h'][i-1]:
        return dict(stop=lowof(X['l'],i-4,i))
def p_div(X,i):
    if i<84: return None
    l_now=lowof(X['l'],i-4,i); l_prev=lowof(X['l'],i-24,i-14)
    r_now,r_prev=X['r14'][i],X['r14'][i-24]
    if r_now is None or r_prev is None: return None
    if l_now<l_prev and r_now>r_prev+3 and X['c'][i]>X['c'][i-1]:
        return dict(stop=l_now*0.99)
def p_dbottom(X,i):
    l1=lowof(X['l'],i-40,i-20); l2=lowof(X['l'],i-15,i); m20=X['m20'][i]
    if l1>0 and abs(l2/l1-1)<=0.02 and m20 and X['c'][i]>m20:
        return dict(stop=min(l1,l2)*0.985)

PATTERNS=[('ارتداد لمتوسط 20 في ترند صاعد',p_pullback),('اختراق ثم إعادة اختبار',p_retest),
 ('اختراق قمة 52 أسبوع بفوليوم 1.5×',p_high52),('شمعة ابتلاع صاعد بعد هبوط',p_engulf),
 ('مطرقة عند متوسط 50',p_hammer),('تقاطع MA20 فوق MA50',p_cross),('فجوة ساهمة صاعدة',p_gap),
 ('انضغاط بولينجر ثم اختراق',p_squeeze),('دايفرجنس RSI صاعد',p_div),('قاع مزدوج',p_dbottom)]

def bench(Xs, dates_idx, entry_date, days):
    vals=[]
    for t,X in Xs.items():
        di=dates_idx[t].get(entry_date)
        if di is None: continue
        j=di+days
        if j>=len(X['c']): continue
        vals.append(X['c'][j]/X['c'][di]-1-COST)
    return statistics.mean(vals) if vals else 0.0

def measure():
    Xs={t:prep(r) for t,r in P.items() if len(r)>=int(os.environ.get('MINBARS','120'))}
    dates_idx={t:{r[0]:i for i,r in enumerate(P[t])} for t in Xs}
    res={}
    for name,fn in PATTERNS:
        trades=[]
        for t,X in Xs.items():
            n=len(X['c'])
            for i in range(60,n-2):
                try: sig=fn(X,i)
                except Exception: sig=None
                if not sig: continue
                entry=X['o'][i+1]; stop=sig['stop']
                if not (entry>stop>0): continue
                tgt=entry+R*(entry-stop); kind=None; ret=None
                for j in range(i+1,min(i+1+MAX_HOLD,n)):
                    if X['l'][j]<=stop: kind,ret,jj='stop',stop/entry-1,j; break
                    if X['h'][j]>=tgt: kind,ret,jj='target',tgt/entry-1,j; break
                if kind is None:
                    jj=min(i+MAX_HOLD,n-1); kind,ret='expiry',X['c'][jj]/entry-1
                ed=P[t][i+1][0]
                trades.append((kind,ret-COST,jj-i,bench(Xs,dates_idx,ed,jj-i)))
        if trades:
            rets=[x[1] for x in trades]; wins=sum(1 for x in trades if x[0]=='target')
            pos=sum(1 for r in rets if r>0)
            mu=statistics.mean(rets); sd=statistics.stdev(rets) if len(rets)>2 else 0
            bm=statistics.mean([x[3] for x in trades])
            edges=[x[1]-x[3] for x in trades]
            se=statistics.stdev(edges)/len(edges)**0.5 if len(edges)>2 else 0
            res[name]=dict(n=len(trades),hit=round(100*wins/len(trades),1),pos=round(100*pos/len(trades),1),
                           exp=round(mu*100,2),bench=round(bm*100,2),edge=round((mu-bm)*100,2),
                           t_edge=round((mu-bm)/se,2) if se else 0,
                           t=round(mu/(sd/len(rets)**0.5),2) if sd else 0,
                           med_days=statistics.median([x[2] for x in trades]))
        else:
            res[name]=dict(n=0)
    return res

if __name__=='__main__':
    r=measure()
    json.dump(r,open('patterns_v3.json','w'),ensure_ascii=False,indent=1)
    print('%-38s %5s %7s %6s %8s %8s %8s %7s'%('pattern','n','target%','pos%','exp%','bench%','edge%','t_edge'))
    for k,v in r.items():
        if v['n']: print('%-38s %5d %7.1f %6.1f %8.2f %8.2f %8.2f %7.2f'%(k,v['n'],v['hit'],v['pos'],v['exp'],v['bench'],v['edge'],v['t_edge']))
        else: print('%-38s %5d    —      —      —      —     —'%(k,0))
