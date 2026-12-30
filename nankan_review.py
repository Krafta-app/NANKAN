"""通常戦のD再判定と展開の信頼度。時計・通過順は必ず前日まで。"""
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import gzip
import json
import math
import statistics


def average(values):
    return sum(values) / len(values) if values else 0.


@lru_cache(maxsize=1)
def weights():
    with gzip.open(Path(__file__).with_suffix('.json.gz'), 'rt', encoding='utf8') as f:
        return json.load(f)


@lru_cache(maxsize=1)
def index(history):
    """累積履歴を日付順に格納。各レースからは日付で切った列だけを参照する。"""
    runners, riders, tracks, times = (defaultdict(list) for _ in range(4))
    for e in sorted(history.races.values(), key=lambda r: (r.day, r.place, r.rno)):
        if e.place not in ('大井', '船橋', '川崎', '浦和') or not e.first_three or not e.corner_positions:
            continue
        day = e.day.toordinal()
        c, d, early = e.place, e.dist, e.first_three
        prior = times[c, d]
        sample = [v for i, v in prior[-140:] if i < day][-120:]
        delta = statistics.median(sample) - early if len(sample) >= 15 else 0.
        z = delta / max(.4, statistics.stdev(sample)) if len(sample) >= 18 else None
        prior.append((day, early))
        field = [r for r in history.by_race.get(e.key, ())
                 if r.rank and 35 < (getattr(r, 'time_sec', None) or 0) < 300]
        if not field:
            continue
        best = min(r.time_sec for r in field)
        tracks[c].append((day, delta, z))
        for r in field:
            positions = e.corner_positions.get(r.umaban)
            if not positions:
                continue
            pos = positions[0]
            riders[r.jockey].append((day, pos == 1, pos <= 3, r.rank <= 3))
            end = r.agari or 0
            gap = r.time_sec - end - early if d == 1200 and 30 < end < 55 else 0.
            runners[r.horse].append((day, c, d, r.rank, pos, r.time_sec - best, gap))
    return runners, riders, tracks


def before(rows, day, count):
    stop = bisect_left(rows, (day,))
    return rows[max(0, stop - count):stop]


def rider_stats(riders, name, day):
    def seen(j):
        rows = riders.get(j)
        return rows and rows[0][0] < day
    if not seen(name):
        matches = [j for j in riders if j and name and name.startswith(j[0])
                   and set(j) <= set(name) and seen(j)]
        name = matches[0] if len(matches) == 1 else ''
    recent = before(riders.get(name, ()), day, 160)
    return [(sum(r[k] for r in recent) + v*30)/(len(recent)+30)
            for k, v in enumerate((.12, .3, .28), 1)]


def inputs(data, x, horse_features):
    runners, riders, tracks = data
    day = datetime.strptime(x['day'], '%Y%m%d').date().toordinal()
    course, dist = x['course'], x['dist']
    size = max(map(int, x['h']))
    logs = before(tracks.get(course, ()), day, 100)
    recent = [v for i,v,_ in logs if day-i <= 21]
    adj = [average(recent[-12:]), average(recent[-36:]), average(recent),
           day-logs[-1][0] if logs else 99]
    extra, placed = {}, {}
    for u, h in x['h'].items():
        records = [r for r in before(runners.get(h['name'], ()), day, 32) if day-r[0] <= 730]
        same = [r for r in records if r[1] == course and r[2] == dist]
        placed[u] = sum(r[3] <= 3 for r in same)
        if u not in horse_features:
            continue
        j = h.get('jockey') or ''
        past = h['prior']
        gate = (int(u)-.5)/size
        seq = [(p[1] == 1, p[1] <= 3, (p[1]-1)/max(1,p[2]-1),
                p[6]-1.6*(p[1]-1)/max(1,p[2]-1), p[3] <= 3) for p in past]
        close = [v for v,r in zip(seq,past) if abs(r[4]-dist) <= 100]
        mm = [average(col) for col in zip(*close)] if close else [-1]*5
        speed = [max(-1,min(4,r[6])) for r in records[-6:] if r[2] == 1200]
        last = past[0]
        extra[u] = [
            len(close), *mm, sum(v[0] for v in seq), average([v[2] for v in seq[:2]]),
            max(v[3] for v in seq), average([v[3] for v in seq[:2]]),
            average(speed) if speed else -1, min(speed,default=-1),
            min(5,average([r[5] for r in records[-4:]])), min(180,day-last[0]),
            len(same), placed[u], placed[u]/(len(same)+2), *rider_stats(riders,j,day),
            gate, gate-(last[5]-.5)/last[2],
            int(bool(j == last[-1] or (j and last[-1] and set(last[-1]) <= set(j))))]
    means, context = [], []
    for col in zip(*extra.values()):
        vals = sorted(col, reverse=True)
        means.append(average(vals))
        context.extend([means[-1], average(vals[:3]), vals[0]-vals[1]])
    rows = {u: horse_features[u]+vals+[a-b for a,b in zip(vals,means)]+adj
            for u,vals in extra.items()}
    return adj+context, rows, placed


def predict(data, x, features, infer):
    f, a = features
    context, rows, placed = inputs(data, x, a)
    models = weights()
    pace = infer('pace', f+context, models)[0]
    logits = infer('class', f+context, models)
    prob = [math.exp(v-max(logits)) for v in logits]
    return dict(placed=placed, pace=pace, classes=[p/sum(prob) for p in prob],
                h={u:infer('horse', r, models) for u,r in rows.items()})


def lead_pair(order, model, estimates):
    """想定隊列は動かさず、先頭に立つ可能性を2頭で示す。"""
    if len(order) < 3:
        return order[:2]
    old, new = model['h'], estimates['h']
    # 番手から1つ下がるごとに、先頭スコアに0.08の差を求める。拮抗時は前を優先。
    scores = {u: .7 * new[u][0] + .3 * old[u][0] - .08 * i
              for i, u in enumerate(order[1:6]) if u in new and u in old}
    return [order[0], max(scores, key=scores.get) if scores else order[1]]


def confidence(order, band, z, estimates):
    """検証時の区分。過去の区分別的中率を個別の的中確率には換算しない。"""
    probs = estimates['classes']
    pace = estimates['pace']
    aux = 'H' if pace > .4 else 'S' if pace < -.4 else 'M'
    if abs(z) >= .65:
        label = '高'
    elif band == aux == 'SMH'[probs.index(max(probs))] and max(probs) >= .5:
        label = '中'
    else:
        label = '低'
    scores = estimates['h']
    lead = '保留'
    if order and order[0] in scores:
        rival = max([scores[u][0] for u in order[1:] if u in scores]+[0])
        lead = '優勢' if scores[order[0]][0]-rival >= .15 else '混戦'
    return f'展開信頼度　ペース {band}・{label}　逃げ {lead}'


def rescue(horse, points):
    review = horse.get('review_d')
    if not review:
        return ''
    dist, prior, placed, score = review
    if prior and dist >= 1800 and dist-prior[0][4] >= 200 and placed:
        return '距離延長で過去2年に3着以内のある同場同距離へ'
    if (points >= 30 and prior and prior[0][3] > 3 and
            any(r[3] <= 3 and r[4] == dist for r in prior[1:3])):
        return '南関2〜3走前に同距離で3着以内、前走から巻き返し余地'
    if score >= .20:
        return '同条件の実績・近走・騎手成績から3着内の可能性を再評価'
    return ''


def parallel(data, x, order, z, old, estimates):
    """大井以外で比較用の予想を記録。公開する隊列や加点には使わない。"""
    day = datetime.strptime(x['day'], '%Y%m%d').date().toordinal()
    logs = before(data[2].get(x['course'], ()), day, 100)
    bias = 0.
    for target in (day-1, day-2):
        vals = [max(-2,min(2,v)) for i,_,v in logs if i == target and v is not None]
        if len(vals) >= 6:
            bias = max(-.30,min(.30,.35*average(vals)))
            break
    pace = 'H' if z+bias > .4 else 'S' if z+bias < -.4 else 'M'
    def strength(r):
        return 1.6*r[0]+r[1]+.6*r[2]
    scores = {u:.8*strength(estimates['h'][u])+.2*strength(old['h'][u])
              for u in order if u in estimates['h']}
    def rank(u):
        i = order.index(u)
        if u not in scores:
            return i
        return .55*i+.45*sum(s>scores[u] for s in scores.values())-.0001*scores[u]
    return pace, sorted(order,key=rank)[:5]
