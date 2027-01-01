"""保存通過順の最初の数字で、単独先頭と同列先頭を分けて予測する。"""
from bisect import bisect_left
from collections import defaultdict, Counter
from functools import lru_cache
from pathlib import Path
from datetime import date
import gzip
import json
import math
import re

import nar_history as nar
import sequence_model as seq

DAYS = 180
MIN_RIDES = 12
# 2026年4月から複数馬が同じ先頭として記録される頻度が変化した。
START = date(2026, 4, 1).toordinal()


def _recent(records, day):
    stop = bisect_left(records, (day,))
    return [r for r in records[max(0, stop-6):stop][::-1] if 0 < day-r[0] <= DAYS]


def _has_lead(runs):
    return any(r[1] == 1 for r in runs[:3])


def _key(name):
    return re.sub(r'^\[.*?\]', '', name or '').strip()


def _window(table, key, day, length):
    if key not in table:
        return (0.,)*length
    dates, values = table[key]
    stop = bisect_left(dates, day)
    start = bisect_left(dates, max(START, day-DAYS))
    return tuple(b-a for a,b in zip(values[start],values[stop]))


@lru_cache(maxsize=2)
def build_index(history):
    runners, rides, courses = defaultdict(list), {}, {}
    for race in sorted(history.races.values(), key=lambda r:(r.day, r.place, r.rno)):
        if not race.corner_positions or race.place not in seq.COURSES or not race.dist:
            continue
        day = race.day.toordinal()
        field = [(r, race.corner_positions[r.umaban][0] if race.corner_positions.get(r.umaban) else 0)
                 for r in history.by_race.get(race.key,()) if r.rank or race.corner_positions.get(r.umaban)]
        if not 3 <= len(field) <= 16:
            continue
        size = max(len(field), race.field_size or 0, max(r.umaban for r,p in field))
        if size>16 or any(p<0 or p>size for r,p in field):
            continue
        heads = sum(p==1 for r,p in field) if day >= START else 0
        # 条件は各レースの前に判明している先頭経験から作る。
        tagged = {r.umaban for r,p in field if _has_lead(_recent(runners[r.horse],day))}
        if heads:
            for key in (race.place, (race.place,race.dist)):
                seq._append(courses,key,day,(1,int(heads>1),heads))
        for r,p in field:
            if heads and p and r.jockey:
                vals = (1,int(p==1 and heads==1),int(p==1 and heads>1),int(p<=3))
                seq._append(rides,(r.jockey,0),day,vals)
                if r.umaban in tagged and len(tagged)>=2:
                    seq._append(rides,(r.jockey,1),day,vals)
                    seq._append(rides,('',1),day,vals)
            runners[r.horse].append((day,p,heads,race.place,race.dist,r.umaban,size,r.rank or 99,
                                      race.opening or 0,race.first_three or 0,r.jockey or ''))
    return runners, rides, courses


@lru_cache(maxsize=30)
def _rider_pool(history,day):
    riders=build_index(history)[1]
    return Counter({j:_window(riders,(j,0),day,4)[0] for j,k in riders
                    if k==0 and _window(riders,(j,0),day,4)[0]})


def inputs(history,day,course,dist,horses):
    runners, rides, courses = build_index(history)
    field = {u:h for u,h in horses.items() if not h.get('scratched')}
    if (day <= START or course not in seq.COURSES or not dist or len(field)<5 or
            not all(str(u).isdigit() and 1<=int(u)<=16 for u in horses)):
        return None
    size=max(map(int,horses))
    rec={u:_recent(runners.get(_key(h.get('name')),()),day) for u,h in field.items()}
    known={u:r for u,r in rec.items() if any(v[1] for v in r)}
    if len(known)<max(4,len(field)*.55):
        return None
    types={u for u,rs in rec.items() if _has_lead(rs)}
    n,ss,jj,ff=_window(rides,('',1),day,4)
    ca,cb,cc=_window(courses,course,day,3)
    na,nb,nc=_window(courses,(course,dist),day,3)
    if ca<5 or n<30:
        return None
    shared=[len(field),dist,size,len(types),len(known)/len(field),*(int(course==c) for c in seq.COURSES),
            cb/ca,cc/ca,(nb+10*cb/ca)/(na+10),(nc+10*cc/ca)/(na+10),min(na,200)]
    pool=_rider_pool(history,day)
    rows,stats,measure={}, {}, {}
    for u,h in field.items():
        g=int(u)
        rs=rec[u]
        shape=[]
        entries=[]
        for when,p,heads,place,d,gate,m,rank,lap,first,j in rs:
            if not p:
                continue
            meters=d%200 or 200
            if meters<150:
                meters+=200
            speed=3.6*meters/(lap+.1*(p-1)) if 8<lap<26 else 0.
            entries.append((int(p==1),int(p==1 and heads==1),int(p==1 and heads>1),int(p<=3),
                            (m-p)/max(1,m-1),1/p, int(p==1 and rank<=3),int(rank<=3),int(heads>1),
                            speed, (first+.1*(p-1)) if 18<first<55 else 0., int(place==course), (d-dist)/400,
                            (gate-.5)/m,day-when,int(p==1 and d<=dist)))
        for batch in (entries[:3], entries, entries[:1], [v for v in entries if v[11] and not v[12]]):
            shape.extend([sum(v)/(len(batch)+.25) for v in zip(*batch)] if batch else [0.]*16)
        shape.extend([len(entries),int(u in types),g,(g-.5)/size,int(g==1),int(g==size)])
        rider=nar._resolve_short_name(h.get('jockey') or '',pool)
        a,b,c,d=_window(rides,(rider,0),day,4) if rider else (0,0,0,0)
        k,l,t,f=_window(rides,(rider,1),day,4) if rider else (0,0,0,0)
        active=len(types)>=2 and u in types
        stats[u]=dict(active=active,n=int(k),alone=int(l),shared=int(t),results=lead_results(rs))
        # 小標本は平均へ寄せる。条件不成立の馬に条件付き騎手実績を加算しない。
        if not active or k<MIN_RIDES:
            k,l,t,f=0,0,0,0
        ratios=[(b+3)/(a+35),(c+3)/(a+35),(d+11)/(a+35),
                (l-k*ss/n)/(k+35),(t-k*jj/n)/(k+35),(f-k*ff/n)/(k+35),
                (t-(t+l)*jj/max(ss+jj,1))/(l+t+20)]
        rows[u]=shape+ratios
        measure[u]=.4*shape[0]+.23*shape[5]+.17*shape[32]+.15*shape[3]+.05*shape[16]
    order=sorted(rows,key=lambda u:(-measure[u],int(u)))
    vectors={}
    for u in order:
        compare=[]
        for idx in (0,1,2,3,5,9,32,73,74):
            others=[rows[o][idx] for o in order if o!=u]
            v=rows[u][idx]
            compare.extend((v-max(others),sum(x>v for x in others)))
        vectors[u]=shared+rows[u]+compare+[order.index(u),measure[u],measure[u]-max(measure[t] for t in order if t!=u)]
    return shared,vectors,stats

def lead_results(runs):
    """近6走のうち着順まで判明した逃げの実績。先頭記録のない走・旧表記は除く。"""
    groups = []
    for label, single in (("単騎", True), ("同列", False)):
        ranks = [r[7] for r in runs if r[1] == 1 and r[2] and (r[2] == 1) == single and 1 <= r[7] <= 16]
        if ranks:
            groups.append(label + " " + "・".join(map(str, ranks)) + "着")
    return "　".join(groups)


@lru_cache(maxsize=1)
def weights():
    with gzip.open(Path(__file__).with_suffix(".json.gz"), "rt", encoding="utf-8") as fp:
        return json.load(fp)


def predict(vectors, stats):
    """各馬の非先頭・単騎先頭・同列先頭を多クラス分類。2026年4〜6月で学習。"""
    from nankan_tactics import infer
    out = {}
    for u, values in vectors.items():
        logits = infer("horse", values, weights())
        peak = max(logits)
        a, b, c = [math.exp(x-peak) for x in logits]
        out[u] = dict(stats[u], solo=b/(a+b+c), joint=c/(a+b+c))
    return out


def _eligible(row):
    return row.get("active") and row.get("n", 0) >= MIN_RIDES


def assess(shared, profiles, order, predicted, estimates):
    """レース全体の同列見込みと、特定の2頭が並ぶ注意信号を分ける。"""
    positions, shifts, rivals = [], [], []
    for u in order[:3]:
        p = profiles[u]
        lead = p["solo"] + p["joint"]
        z = predicted.get(u)
        pos = .65*z[4] + .35*z[0] if z else lead
        positions.append(pos)
        # 小標本を縮小し、条件外の時はゼロ。基準値は単騎13%、同列25%。
        solo = joint = 0.
        if _eligible(p):
            n = p["n"]
            solo = (p["alone"] - .13*n)/(n+35)
            joint = (p["shared"] - .25*n)/(n+35)
        shifts.append(joint - solo)
        rival = estimates["h"].get(u, [pos])[0]
        rivals.append(.55*p["joint"] + .20*(z[4] if z else lead) + .25*rival + .18*joint)
    gap = positions[0] - max(positions[1:])
    course, distance = shared[9], shared[11]
    tie = .65*course + .35*distance + .08*(.20-gap) + .25*sum(shifts)/3
    return min(.99, max(.01, tie)), min(rivals[:2]) >= .32


def attach(history, day, course, dist, horses, order, predicted, estimates):
    if len(order) < 3 or not predicted or not estimates:
        return
    data = inputs(history, day, course, dist, horses)
    if data is None:
        return
    shared, vectors, stats = data
    if any(u not in vectors for u in order[:3]):
        return
    profiles = predict(vectors, stats)
    tie, close = assess(shared, profiles, order, predicted, estimates)
    for u, profile in profiles.items():
        horses[u]["duel_profile"] = dict(profile, tie=tie, close=close and u in order[:2])


def rider_note(p):
    if not p or not _eligible(p):
        return ""
    n = p["n"]
    counts = [p["alone"], p["shared"], n - p["alone"] - p["shared"]]
    # 最大剰余法で表示上も合計100%。
    rates = [k*100//n for k in counts]
    for i in sorted(range(3), key=lambda i: -(counts[i]*100 % n))[:100-sum(rates)]:
        rates[i] += 1
    return (f"同型がいる時の騎手　単騎{rates[0]}%・同列{rates[1]}%・2番手以下{rates[2]}%"
            f"（南関180日・{n}走）")


def shape_line(p):
    pct = round(100*p["tie"])
    label = "同列寄り" if p["tie"] >= .5 else "単騎寄り"
    return f"◆先頭の形　{label}（同列の推定{pct}%）"
