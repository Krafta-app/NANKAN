"""南関の過去時計、相手の強さ、乗り替わりを出走馬間で比較。対象日の記録は除く。"""
from collections import defaultdict
from bisect import bisect_left
from functools import lru_cache
from statistics import median
import re
import unicodedata
import math
from pathlib import Path
import gzip
import json

import nar_history

COURSES = ("浦和", "川崎", "大井", "船橋")


def _mean(v):
    return sum(v) / len(v) if v else 0.


def _class(title):
    s = unicodedata.normalize("NFKC", title or "").upper()
    m = re.search(r"[ABC][1-3一二三]?", s)
    if m:
        w = m[0]
        return 3 * (2 - "ABC".index(w[0])) + (3 - int(w[-1].translate(str.maketrans("一二三", "123"))) if len(w)>1 else 1)
    if re.search("オープン|重賞|JPN|S[ⅠⅡⅢI]",s):
        return 9
    return -1


@lru_cache(maxsize=1)
def index(history):
    horses, riders, yards, pairs = (defaultdict(list) for _ in range(4))
    days, tracks = defaultdict(list), defaultdict(list)
    for e in history.races.values():
        if e.place not in COURSES or not e.dist:
            continue
        runs = [r for r in history.by_race.get(e.key, ()) if r.rank and 30 < (getattr(r, "time_sec", None) or 0) < 310]
        if len(runs) < 3:
            continue
        date = e.day.toordinal()
        days[date, e.place].append((e, runs))
        tracks[e.place,e.dist].append((date, min(r.time_sec for r in runs)))
    for times in tracks.values():
        times.sort()
    for (day,place), events in sorted(days.items()):
        residuals = []
        for e, runs in events:
            series = tracks[place,e.dist]
            left, right = bisect_left(series, (day-180,)), bisect_left(series, (day,))
            ref = median(t for _,t in series[left:right]) if right-left>=5 else min(r.time_sec for r in runs)
            residuals.append((min(r.time_sec for r in runs)-ref)*1400/e.dist)
        adjust = median(residuals)
        for (e, runs), offset in zip(events, residuals):
            size = max(len(runs), max(r.rank for r in runs), e.field_size or 0)
            typical = [r.agari for r in runs if 28 < (r.agari or 0) < 65]
            best = min(r.time_sec for r in runs)
            level = _class(e.race_name)
            for r in runs:
                if not r.pop or r.pop>size:
                    continue
                rank = (size-r.rank)/(size-1)
                market = (size-r.pop)/(size-1)
                gap = min(8., (r.time_sec-best)*1400/e.dist)
                speed = -(gap+offset-adjust)
                closing = _mean(typical)-r.agari if 28 < (r.agari or 0) < 65 else 0.
                pos = e.corner_positions.get(r.umaban)
                early = (size-pos[0])/(size-1) if pos else .5
                fields = (rank, market, rank-market, int(r.rank<=3), int(r.rank==1),
                          int(r.pop<=3),int(r.pop==1),1/r.pop,1/r.rank,early,rank-early,
                          -gap,speed,closing,level, size, r.age or 0, r.pop, r.rank)
                horses[r.horse].append((day,e.dist,e.place,r.jockey,fields))
                result = (day,int(r.rank<=3),int(r.rank==1),market,rank,int(r.pop<=3))
                riders[r.jockey].append(result)
                yards[r.trainer].append(result)
                pairs[r.jockey,r.trainer].append(result)
    return horses, riders, yards, pairs


def _before(seq,day,limit):
    stop=bisect_left(seq,(day,))
    start=bisect_left(seq,(day-365,),max(0,stop-limit),stop)
    return seq[start:stop]


@lru_cache(maxsize=1)
def _names(history,day):
    out=[]
    for pool in index(history)[1:3]:
        counts={}
        for key,rows in pool.items():
            total=bisect_left(rows,(day,))-bisect_left(rows,(day-365,))
            if key and total:counts[key]=total
        out.append(counts)
    return out


def _connections(rows,day):
    a=_before(rows,day,300)
    n=len(a)
    p=[(sum(v[j] for v in a)+b*25)/(n+25) for j,b in enumerate((0,.26,.09,.5,.5,.26)) if j]
    return [*p,p[3]-p[2],n]


def features(history,day,place,dist,horses):
    live={str(u):h for u,h in horses.items() if not h.get("scratched")}
    n=len(live)
    if n<5 or place not in COURSES or not dist or not all(u.isdigit() for u in live):
        return {}
    names, riders, yards, pairs = index(history)
    rnames,tnames=_names(history,day)
    raw={}
    for u,h in live.items():
        name=unicodedata.normalize("NFKC",re.sub(r"^\[.*?\]","",h.get("name") or "").strip())
        rs=_before(names.get(name,()),day,10)[::-1]
        if not rs:continue
        j=nar_history._resolve_short_name(h.get('jockey'),rnames)
        t=nar_history._resolve_short_name(h.get('trainer'),tnames)
        j0=rs[0][3]
        new=_connections(riders.get(j,()),day)
        old=_connections(riders.get(j0,()),day)
        connections=[*new,*_connections(yards.get(t,()),day),*_connections(pairs.get((j,t),()),day),
                     (new[0]-old[0]),new[2]-old[2],int(j==j0)]
        similar=[v for v in rs if v[2]==place and abs(v[1]-dist)<=100]
        previous=[r[4] for r in rs]
        last=previous[0]
        avg=[]
        for column in zip(*previous):
            w=[.68**i for i in range(len(column))]
            avg.append(sum(x*v for x,v in zip(column,w))/sum(w))
        form=[len(rs),day-rs[0][0],day-rs[-1][0],dist-rs[0][1],int(rs[0][2]==place),len(similar)]
        for col in [0,1,3,6,9,11,12,13,14]:
            vals=[v[col] for v in previous]
            form.extend([max(vals[:4]),min(vals[:4]),_mean(vals),_mean([v[4][col] for v in similar])])
        raw[u]=[*connections,*last,*avg,*form]
    if len(raw)<max(4,.55*n):return {}
    ctx=[n,dist,*[int(place==c) for c in COURSES]]
    avg=[_mean(c) for c in zip(*raw.values())]
    out={}
    for u,r in raw.items():
        comp=[]
        for i in (0,2,7,24,25,35,36,43,44,54,55,57):
            others=[z[i] for k,z in raw.items() if k!=u]
            comp.extend((r[i]-max(others),sum(v>r[i] for v in others)))
        out[u]=ctx+[int(u),(int(u)-.5)/n]+r+[x-y for x,y in zip(r,avg)]+comp
    return out


@lru_cache(maxsize=1)
def weights():
    # 2024/01〜2026/06 南関84,142頭。y は少頭数で2着、他は3着以内。w は1着。
    with gzip.open(Path(__file__).with_suffix(".json.gz"), "rt", encoding="utf-8") as fp:
        return json.load(fp)


def predict(history, day, place, dist, horses):
    if not history or not day or day.strftime("%Y%m%d") < "20260701":
        return {}
    from nankan_tactics import infer
    rows = features(history, day.toordinal(), place, dist, horses)
    return {u: tuple(1 / (1 + math.exp(-infer(kind, row, weights())[0])) for kind in ("y", "w"))
            for u, row in rows.items()}
