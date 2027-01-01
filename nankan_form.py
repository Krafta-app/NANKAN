"""南関通常戦の上限・下限の再検討。過去365日と当日の出走表のみを使用。"""
from bisect import bisect_left
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import gzip
import json
import math
import re
import unicodedata
import nar_history


def _mean(values):
    return sum(values) / len(values)


@lru_cache(maxsize=1)
def index(history):
    runners, jockeys, trainers = (defaultdict(list) for _ in range(3))
    for event in sorted(history.races.values(), key=lambda e:e.day):
        if event.place not in nar_history.NANKAN_PLACES:
            continue
        rows = [r for r in history.by_race.get(event.key, ()) if r.rank and 35 < (getattr(r,"time_sec",0) or 0) < 300]
        if len(rows) < 3:
            continue
        day = event.day.toordinal()
        winner = min(r.time_sec for r in rows)
        late = [r.agari for r in rows if 28 < (r.agari or 0) < 60]
        typical = _mean(late) if late else 0
        for r in rows:
            for pool, key in ((jockeys,r.jockey),(trainers,r.trainer)):
                if key:
                    pool[key].append((day, r.rank <= 3, r.rank == 1))
            n = max(len(rows), r.field_size, r.rank)
            if not r.pop or not event.dist or not 1 <= r.pop <= n:
                continue
            entry = event.corner_positions.get(r.umaban, ())
            pos = (n-entry[0])/(n-1) if entry else .5
            closing = typical-r.agari if typical and 28 < (r.agari or 0) < 60 else 0.
            gap = min(6., (r.time_sec-winner)*1400/event.dist)
            runners[r.horse].append((day, r.place, event.dist, r.jockey, (
                (n-r.rank)/(n-1), (n-r.pop)/(n-1), r.rank==1, r.rank<=3,
                r.pop==1, r.pop<=3, pos, gap, closing, r.pop, r.rank)))
    return runners, jockeys, trainers


def _past(rows, day, limit):
    # 同日の他レースを含めない。索引には後日のレースもあり得る。
    end = bisect_left(rows, (day,))
    start = bisect_left(rows, (day-365,), max(0,end-limit), end)
    return rows[start:end]


def _rates(pool, name, day):
    if not name:
        return '', [.27,.09]
    if name not in pool or pool[name][0][0] >= day:
        matches = {j:1 for j,rows in pool.items() if j[0]==name[0] and rows[0][0]<day}
        name = nar_history._resolve_short_name(name, matches)
    items = _past(pool.get(name, ()),day,300)
    return name, [(sum(x[i] for x in items)+base*30)/(30+len(items)) for i,base in [(1,.27),(2,.09)]]


def features(data, date, course, distance, horses):
    runners,jockeys,trainers=data
    day=date.toordinal()
    live = {u:h for u,h in horses.items() if not h.get('scratched')}
    size=len(live)
    if size<5 or not distance:
        return {}
    raw={}
    for u,h in live.items():
        name=unicodedata.normalize('NFKC',re.sub(r'^\[.*?\]', '', h.get('name') or '').strip())
        prev=_past(runners.get(name,()), day, 8)[::-1]
        if not prev:
            continue
        jockey,jr=_rates(jockeys,h.get('jockey'),day)
        _,tr=_rates(trainers,h.get('trainer'),day)
        last=prev[0]
        near=prev[:5]
        similar=[v for v in prev if v[1]==course and abs(v[2]-distance)<=100]
        w=[.74**i for i in range(len(near))]
        means=[sum(a*b for a,b in zip(w,values))/sum(w) for values in zip(*(v[4] for v in near))]
        raw[u]=[*jr,*tr,len(prev),day-last[0],int(jockey==last[3]),int(last[1]==course),
                distance-last[2],len(similar),sum(v[4][3] for v in similar),
                min(v[4][7] for v in near),max(v[4][8] for v in near),
                *last[4],*means]
    if len(raw)<max(4,size*.55):
        return {}
    context=[size, distance, len(raw),*[int(course==p) for p in ('浦和','船橋','大井','川崎')]]
    avgs=[_mean(c) for c in zip(*raw.values())]
    return {u:context+[(int(u)-.5)/size]+v+[x-y for x,y in zip(v,avgs)] for u,v in raw.items()}


@lru_cache(maxsize=1)
def model():
    with gzip.open(Path(__file__).with_suffix('.json.gz'),'rt') as f:
        return json.load(f)


def predict(history, day, course, distance, horses):
    if not history or not day or day.strftime('%Y%m%d')<'20260701':
        return {}
    import nankan_tactics
    values=features(index(history),day,course,distance,horses)
    return {u:1/(1+math.exp(-nankan_tactics.infer('place',x,model())[0])) for u,x in values.items()}


def _num(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _recent(horse):
    past=[]
    for r in (horse.get('hist') or [])[:5]:
        if not isinstance(r,dict) or re.search('能試|調試|取消|除外|取止',str(r.get('text') or '')):
            continue
        size,rank,pop=(_num(r.get(k)) for k in ('field_size','rank','pop'))
        if 3<=size<=18 and 1<=rank<=size and 1<=pop<=size:
            past.append(((size-pop)/(size-1),(size-rank)/(size-1),rank))
    return past


def _context(horse, score, points):
    review=horse.get('review_d')
    past=_recent(horse)
    if not (past and review and review[1]) or horse.get('tactic_place') is None or score.get('jockey_p_base') is None:
        return None
    # 過去の人気と着順を出走頭数に合わせて比較。今回の人気・オッズは参照しない。
    weights=[.75**i for i in range(len(past))]
    residual=sum(w*(pop-.85*finish) for w,(pop,finish,_) in zip(weights,past))/sum(weights)
    return residual+.35*past[0][0],points,past


def _screen(size, speed, blend, margin, form):
    # 7〜10月の保存予想で推定した縮小ロジスティック回帰。個別の確率としては表示しない。
    p=min(.985,max(.015,blend))
    speed_pos=(size-speed)/(size-1) if 1<=speed<=size else .5
    z=(-.2749825641-.6704030133*math.log((size-3)/3)
       +.4468599225*math.log(p/(1-p))+.8594797897*form+.0306230556*margin+.4713636560*speed_pos)
    return 1/(1+math.exp(-z))


def decide(grade, h, sc, size, gap, form, past):
    x=h.get('form_estimate')
    if x is None or not 0<=x<=1 or sc.get('kawasaki_note'):
        return grade,''
    q=h['review_d'][3]
    blend=.65*q+.35*h['tactic_place']
    combined=.7*x+.3*blend
    rider=_num(sc['jockey_p_base'])
    speed=_num(sc.get('common_speed_rank'))
    rank=_num(h.get('tactic_rank'))
    locked=bool({'直接対決','前走騎手が他馬に騎乗'}.intersection(sc.get('grade_reasons') or ()))
    placed=sum(r[2]<=3 for r in past)
    if grade in ('S','A'):
        if (combined>=.78 and q>=.5 and rider>=5 and 0<_num(sc.get('days_since_start'))<100
                and placed and (grade=='S' or not locked)):
            return 'S',f'近走・相手関係と展開の両方が高評価、近{len(past)}走で3着内{placed}回'
        if grade=='S':
            return 'A','近走・相手関係・展開を合わせたS条件に届かず'
        return grade,''
    if grade=='E' and x>=.10 and q>=.10:
        return 'D','近走と相手関係から巻き返す余地がありEを回避'
    if grade not in ('C','D'):
        return grade,''
    risk=_screen(size,speed,blend,gap,form)
    if grade=='D' and (x>=.18 or (risk+x)/2>=.125):
        return 'C','近走の着差や対戦相手から巻き返しを考慮'
    if len(past)<3 or 1<=speed<=3 or not 1<=rank<=size:
        return grade,''
    led=any(1<=r[1]<=2 for r in h['review_d'][1][:3])
    if risk<=.025 and rank>=4 and x<=.08 and q<=.08 and rider<6 and not placed and not led:
        return 'E',f'近{len(past)}走で3着内なし、想定{rank}番手、複数の予測で低評価'
    if grade=='C' and ((rank>=4 and (x+risk)/2<=.085) or (combined<=.105 and gap<=-10)):
        return 'D','近走の着差と今回の相手関係で低評価'
    return grade,''


def _weak_d(horse, score, points, size, past):
    """通常戦のDのみ。多頭数で速度と隊列がともに下位、近走も低迷した馬を絞る。"""
    rank = _num(horse.get('tactic_rank'))
    speed = _num(score.get('common_speed_rank'))
    rider = score.get('jockey_p_base')
    if (size < 12 or not 0 <= points <= 30 or not size / 2 < speed <= size
            or not 2 * size / 3 < rank <= size or not isinstance(rider, (float, int))
            or not 0 <= rider <= 5 or not 1 <= _num(score.get('days_since_start')) <= 90
            or _num(score.get('score_pace')) > 0 or score.get('kawasaki_note')):
        return ''
    # 通過順が欠けた走は後方扱いしない。着順が判明している近5走に4着以内があれば保護。
    runs = (horse.get('hist') or [])[:5]
    if len(past) < 3 or len(runs) < 3 or min(r[2] for r in past) < 5:
        return ''
    for i, run in enumerate(runs):
        if not isinstance(run, dict) or 1 <= _num(run.get('rank')) <= 4:
            return ''
        if i < 3:
            pos = _num(str(run.get('pas') or '').split('-')[0])
            field = _num(run.get('field_size'))
            if not (4 <= pos <= field <= 18 and 5 <= _num(run.get('rank')) <= field):
                return ''
    x, q, t = horse.get('form_estimate'), horse['review_d'][3], horse.get('tactic_place')
    # 回帰出力が負でも、他の予測値を打ち消す材料にはしない。
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and v <= .08 for v in (x, q, t)):
        return ''
    if not 0 <= x or .7 * x + .3 * (.65 * max(0., q) + .35 * max(0., t)) > .035:
        return ''
    return f'近3走とも5着以下・序盤4番手以下。速度{speed}位、想定{rank}番手で近走・相手・展開の予測も低め'


def adjust(grades,horses,scores,names,totals,locks):
    active=[u for u,h in horses.items() if not h.get('scratched') and names[u] in grades]
    size=len(active)
    if size<5 or not any(horses[u].get('form_estimate') is not None for u in active):
        return grades
    rows={u:_context(horses[u],scores[u],totals[u]) for u in active}
    rows={u:row for u,row in rows.items() if row}
    if len(rows)<max(4,.55*size):
        return grades
    fm,pm=(_mean([v[j] for v in rows.values()]) for j in (0,1))
    result=dict(grades)
    reasons={}
    for u,(value,points,past) in rows.items():
        name=names[u]
        grade,note=decide(grades[name],horses[u],scores[u],size,points-pm,value-fm,past)
        if grades[name] == grade == 'D' and not note:
            note = _weak_d(horses[u], scores[u], points, size, past)
            if note:
                grade = 'E'
        if note:
            result[name]=grade
            reasons[name]=(u,note)
    # 南関の長期休養など、裏付けがない馬をSに据え置かない。
    for u in active:
        name=names[u]
        if result[name]=='S' and name not in reasons:
            result[name]='A'
            reasons[name]=(u,'S判定に必要な近走資料が不足')
    # 上位の裏付けを優先し、対戦した相手だけがSになる逆転も避ける。
    by_name={names[u]:u for u in active}
    # 変更の取り消し、またはSからAへの変更のみで収束する。
    order='SABCDE'
    while True:
        reverted=False
        for link in locks or ():
            win,lose=link.get('winner'),link.get('loser')
            if win not in result or lose not in result:
                continue
            def margin(g):
                return order.index(g[lose])-order.index(g[win])
            if margin(result)>=min(int(link.get('strength')=='strong'),margin(grades)):
                continue
            if result[win]=='A' and result[lose]=='S' and grades[win]=='S' and lose in by_name:
                result[lose]='A'
                reasons[lose]=(by_name[lose],'直接対戦の相手との比較でSを見送り')
                reverted=True
                continue
            for name in (win,lose):
                if result[name]!=grades[name]:
                    # S条件を満たさなかった馬は戻さない。S同士の順序逆転は昇格を止める。
                    if grades[name]=='S' and result[name]=='A':
                        continue
                    result[name]=grades[name]
                    reasons.pop(name,None)
                    reverted=True
        if not reverted:
            break
    for name,(u,note) in reasons.items():
        sc=scores[u]
        sc['boundary_note']=note
        if result[name]!=grades[name]:
            sc.setdefault('grade_reasons',[]).append(note)
        sc['form_note']=note
    return result
