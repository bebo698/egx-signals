# -*- coding: utf-8 -*-
import json,collections
calls=json.load(open('calls_ind.json'))
def score(c):
    i=c.get('ind') or {}
    s=0; parts=[]
    if i.get('px_vs_ma20') is not None and i['px_vs_ma20']>0: s+=1; parts.append('MA20+')
    if i.get('macd_hist') is not None and i['macd_hist']>0: s+=1; parts.append('MACD+')
    if i.get('vol_ratio') is not None and i['vol_ratio']>1.2: s+=1; parts.append('VOL+')
    if i.get('rsi14') is not None and 50<=i['rsi14']<=70: s+=1; parts.append('RSI50-70')
    fh=i.get('from_52w_high')
    if fh is not None and (fh>-5 or fh<-20): s+=1; parts.append('52W')
    return s,parts
for c in calls:
    c['score'],c['score_parts']=score(c)
closed=[c for c in calls if c['status'] in ('هدف','وقف') and not c['recap']]
g=collections.defaultdict(list)
for c in closed: g[c['score']].append(c)
print('score | n | hit% | avg | exp')
for k in sorted(g):
    l=g[k]; w=[c for c in l if c['status']=='هدف']
    p=len(w)/len(l); aw=sum(c['ret'] for c in w)/len(w) if w else 0
    al=sum(c['ret'] for c in l if c['status']=='وقف')/max(1,len([c for c in l if c['status']=='وقف']))
    print(k,len(l),round(100*p,1),round(sum(c['ret'] for c in l)/len(l),2),round(p*aw+(1-p)*al,2))
json.dump(calls,open('calls_score.json','w'),ensure_ascii=False)
