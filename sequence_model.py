"""南関の序盤。開催日より前の記録だけから、先頭・3番手以内・隊列の順を別々に予測。"""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
import re

import nar_history as nar

COURSES = ('大井', '川崎', '船橋', '浦和')
WINDOW = 365


def mean(values):
    return sum(values) / len(values) if values else 0.


def zone(gate, n):
    return min(2, int(3 * (gate-.5) / n))


def frame(gate, n):
    # 9〜16頭では外の枠から順に2頭になる。取消時は元の馬番を残す。
    if n <= 8:
        return gate
    split = 16 - n
    return gate if gate <= split else split + (gate - split + 1)//2


def _append(table, key, day, values):
    """開催日で切り出せるように累積和を格納する。"""
    dates, sums = table.setdefault(key, ([], [(0.,) * len(values)]))
    dates.append(day)
    sums.append(tuple(a+b for a,b in zip(sums[-1],values)))


def _window(table, key, day, size):
    if key not in table:
        return (0.,)*size
    dates, sums = table[key]
    # 枠・騎手の補正にさらに180日の前歴を使うため、合計360日に収める。
    left = bisect_left(dates, day - (180 if size in (5,7) else WINDOW))
    right = bisect_left(dates, day)
    return tuple(a-b for a,b in zip(sums[right],sums[left]))


@lru_cache(maxsize=2)
def history_index(history):
    gates, riders, laps = {}, {}, {}
    horses = defaultdict(list)
    for e in sorted(history.races.values(), key=lambda r:(r.day,r.place,r.rno)):
        c,d,day = e.place,e.dist,e.day.toordinal()
        if c not in COURSES or not d or not e.corner_positions:
            continue
        field = [(r,e.corner_positions[r.umaban][0]) for r in history.by_race.get(e.key,())
                 if e.corner_positions.get(r.umaban)]
        if len(field) < 3:
            continue
        n = max(e.field_size or 0, max(r.umaban for r,p in field),len(field))
        if n>16 or any(p<1 or p>n for r,p in field):
            continue
        # 過去のレースラップであって、各馬の個別実測タイムではない。
        opening = e.opening or 0
        if 8 < opening < 26 and e.first_three:
            _append(laps,(c,d),day,(1,opening,e.first_three))
        observations = []
        for r,p in field:
            prior = [v for v in horses[r.horse][-5:] if 0 < day-v[0] <= 180]
            probs = [sum(v[1] <= j for v in prior)/(len(prior)+2) for j in (1,3)]
            outcomes = (int(p==1), int(p<=3))
            observations.append((r, *outcomes, *probs))
            _append(riders,r.jockey,day,(1,*outcomes,*probs))
            total, final = getattr(r,'time_sec',0) or 0, getattr(r,'agari',0) or 0
            early = (total-final)*200/(d-600) if d>600 and 28<final<55 and total>final else 0
            horses[r.horse].append((day,p,n,r.umaban,c,d,opening,e.first_three or 0,
                                    early if 9<early<18 else 0,r.jockey,r.rank or 99))
        # 同列先頭や少頭数、もともと先行馬が偏った組み合わせも考慮する。
        base = [mean(v) for v in zip(*(a[1:] for a in observations))]
        for r,a,b,x,y in observations:
            g = r.umaban
            f = getattr(r,'waku',0) or frame(g,n)
            data = (1,a,b, a-base[0], b-base[1], a-base[0]-(x-base[2]), b-base[1]-(y-base[3]))
            for key in ((c,d,zone(g,n)),(c,d,10+f)):
                _append(gates,key,day,data)
    return horses,gates,riders,laps


def draw_history(gates, course, dist, day, gate, size):
    """内中外と実枠番。標本が少ない区分の平均との差は0に縮める。"""
    z = zone(gate,size)
    rows = []
    for k,shrink in ((z,120),(10+frame(gate,size),180)):
        n,a,b,da,db,xa,xb = _window(gates,(course,dist,k),day,7)
        rows.extend((n,da/(n+shrink),db/(n+shrink),xa/(n+shrink),xb/(n+shrink)))
    return rows


def _profile(index, day, course, dist, size, u, horse):
    horses,gates,riders,laps = index
    name = re.sub(r'^\[.*?\]', '', horse.get('name','')).strip()
    records = horses.get(name,())
    end = bisect_left(records,(day,))
    runs = [r for r in records[max(0,end-6):end] if 0 < day-r[0] <= WINDOW][::-1]
    if not runs:
        return None
    gate = int(u)
    side = zone(gate,size)
    history = []
    for when,p,n,g,c,d,opening,three,early,j,rank in runs:
        num,sec,sec3 = _window(laps,(c,d),day,3)
        meters = d % 200 or 200
        if meters < 150:
            meters += 200
        # 同場・同距離の平年値と比較し、先頭との距離を1列0.1秒として推定。
        ok = num >= 20 and 8 < opening < 26 and 15 < three < 60
        lag = min(10,p-1) * .1
        speed = 3.6*meters*(1/(opening+lag)-num/sec) if ok else 0.
        pressure = sec3/num-three-lag if ok else 0.
        history.append((
            int(p==1),int(p<=3),1-(p-1)/(n-1),p,
            int(rank<=3),int(rank==1),int(rank<=3 and p==1),
            speed,pressure,early or 0.,(dist-d)/400.,int(c==course),int(d==dist),
            int(abs(dist-d)<=100),int(zone(g,n)==side),(g-.5)/n,
            int(ok),int(early>0),int(c==course and d==dist), day-when))
    weights = [.76**i/(1+abs(row[10])*.8) for i,row in enumerate(history)]
    avg = [sum(x*w for x,w in zip(col,weights))/sum(weights) for col in zip(*history)]
    recent = [mean(col) for col in zip(*history[:3])]
    best = [max(col) for col in zip(*history)]
    shape = avg + list(history[0]) + recent[:11] + best[:9] + [len(history)]
    for k in (18,14,16,17):
        subset = [row for row in history if row[k]]
        shape.append(len(subset))
        shape.extend((sum(row[t] for row in subset)+avg[t]*1.5)/(len(subset)+1.5)
                     for t in (0,1,2,7,8,9))
    j = horse.get('jockey') or ''
    if j not in riders:
        options = [key for key in riders if key and j and j.startswith(key[0]) and set(key)<=set(j)
                   and _window(riders,key,day,5)[0]]
        j = options[0] if len(options)==1 else ''
    rides,a,b,ex,ey = _window(riders,j,day,5)
    rider = [(a+5)/(rides+35),(b+12)/(rides+35),(a-ex)/(rides+35),(b-ey)/(rides+35),
             min(400,rides),int(bool(j) and j==runs[0][9])]
    for k in ('lead','front'):
        item = (horse.get('rider_rates') or {}).get(k) or {}
        active = item.get('active') is True
        rider.extend((int(active),item.get('delta',0.) if active and item.get('n',0)>=12 else 0.))
    draw = draw_history(gates,course,dist,day,gate,size)
    return shape, rider, draw


def features(index, day, course, dist, horses):
    active = {u:h for u,h in horses.items() if not h.get('scratched')}
    if course not in COURSES or len(active)<5 or not all(str(u).isdigit() for u in horses):
        return {}
    size = max(map(int,horses))
    if not len(active)<=size<=16 or min(map(int,horses))<1 or not dist:
        return {}
    field = {}
    for u,h in active.items():
        profile = _profile(index,day,course,dist,size,u,h)
        if profile:
            field[u] = profile
    if len(field)<max(4,.55*len(active)):
        return {}
    result = {}
    for u,(shape,rider,draw) in field.items():
        gate = int(u)
        context = []
        for i in (0,1,2,7,8,20,21,22):
            inner = [v[0][i] for t,v in field.items() if int(t)<gate]
            outer = [v[0][i] for t,v in field.items() if int(t)>gate]
            values = inner+outer
            x = shape[i]
            context.extend((x-mean(values), x-max(values),sum(y>x for y in values),
                            max(inner,default=0),max(outer,default=0)))
        geom = [len(active),size,dist,gate,frame(gate,size),(gate-.5)/size,
                int(gate==1),int(gate==size),*(int(course==c) for c in COURSES)]
        result[u] = [*geom,*shape,*context,*rider,*draw]
    return result


@lru_cache(maxsize=1)
def weights():
    with gzip.open(Path(__file__).with_suffix('.json.gz'),'rt',encoding='utf8') as f:
        return json.load(f)


def predict(rows):
    """2026年6月までの固定モデル。本番の推論には追加ライブラリを使わない。"""
    import nankan_tactics as tactics
    models = weights()
    result = {}
    for u,x in rows.items():
        vals = tactics.infer('sequence', x, models)
        for task in ('lead','front'):
            z = tactics.infer(task,x,models)[0]
            vals.append(1/(1+math.exp(-z)))
        vals.extend(tactics.infer('rank',x,models))
        result[u] = vals
    return result


def explain(index, day, course, distance, gate, size, row):
    # コース別の抽出条件と母数を明示。補正値やモデルの出力と実測率を分ける。
    parts = []
    form = row[12:]
    if form[16] > 0:
        speed = form[7]/form[16]
        parts.append(f"推定テン　過去走の場・距離別平均比{speed:+.1f}km/h")
    bucket = zone(gate,size)
    n,lead,front,*_ = _window(index[1],(course,distance,bucket),day,7)
    if n>=40:
        label = ('内','中','外')[bucket]
        parts.append(f"{course}{distance}m・馬番{label}側" if bucket!=1 else f"{course}{distance}m・馬番中央")
        parts[-1] += f"　逃げ{lead/n:.1%}・先行{front/n:.1%}（過去180日・{int(n)}走）"
    return '／'.join(parts)


def rerank(course, order, horses, base, review, predicted):
    """現行の順を事前情報とし、序盤の先頭と2番手以降は別に比較する。"""
    from kawasaki_lead import _recent
    if len(order)<3 or not predicted or not base or not review or course not in COURSES:
        return order
    missing = [u for u in order if u not in horses or horses[u].get('scratched')]
    if missing or len(order)!=len(set(order)):
        return order
    old, refined = base['h'], review['h']
    candidates = [u for u in order if u in predicted and u in old and u in refined]
    if len(candidates)<max(4,.55*len(order)):
        return order

    def prior(u, column):
        return .7*refined[u][column] + .3*old[u][column]

    def early(u, column):
        v = predicted[u]
        return .65*v[4+column] + .35*v[column]

    def lead(u):
        return .75*early(u,0) + .25*prior(u,0)

    def follower(u):
        v = predicted[u]
        relative = .4*v[3] + .6*v[6]
        current = .50*early(u,1) + .30*relative + .12*v[2] + .08*early(u,0)
        established = .60*prior(u,1) + .40*prior(u,2)
        return .5*current + .5*established - .05*order.index(u)

    leader = order[0]
    if leader in candidates:
        contenders = [u for u in order[:4] if u in candidates]
        best = max(contenders, key=lambda u:lead(u)-.02*order.index(u))
        margin = .08 if course in ('大井','川崎') else 0.
        if best!=leader and lead(best)-lead(leader)>margin+.02*order.index(best):
            if course=='川崎':
                recent = _recent(horses[leader])
                if len(recent)<2 or recent.count(1)==3 or len(_recent(horses[best]))<2:
                    best = leader
            leader = best

    sequence = [leader]+[u for u in order if u!=leader]
    if course=='浦和':
        return sequence
    # 大井は前5頭に限定。入力の足りない馬は比較から外し、残った枠に順に戻す。
    limit = 5 if course=='大井' else len(sequence)
    movable = [u for u in sequence[1:limit] if u in candidates]
    ranked = iter(sorted(movable,key=follower,reverse=True))
    return [next(ranked) if u in movable else u for u in sequence]


def refine_leader(order, sequence, horses, base, review, predicted):
    """前3頭の顔ぶれと4番手以降を固定し、先頭だけを再検討する。"""
    from kawasaki_lead import _recent

    if (len(sequence) < 3 or not base or not review or not predicted
            or len(order) != len(sequence) or set(order) != set(sequence)
            or len(set(sequence)) != len(sequence)):
        return sequence
    front = sequence[:3]
    if any(u not in horses or not str(u).isdecimal() or horses[u].get('scratched') for u in sequence):
        return sequence

    def available(u):
        return u in predicted and u in base['h'] and u in review['h']

    def promote(u):
        return [u] + [v for v in front if v != u] + sequence[3:]

    current, original = front[0], order[0]
    if not available(current) or sum(available(u) for u in order) < max(4, .55 * len(order)):
        return sequence
    recent = _recent(horses[current])
    if original != current and original in front and available(original):
        # 先頭候補の外で並走しそうな2番手を、先頭に繰り上げすぎない。
        outside = current == order[1] and int(current) > int(original)
        prior = _recent(horses[original])
        # 近走の逃げ回数は既に序盤モデルに含まれる。基礎予測と割れたら慎重に扱う。
        frequent = len(recent) == len(prior) == 3 and recent.count(1) > prior.count(1)
        if outside or frequent:
            return promote(original)

    # 一度も逃げていないという判断には直近3走の全ての記録が必要。
    if len(recent) != 3 or 1 in recent:
        return sequence
    challengers = [u for u in front[1:] if available(u)]
    if not challengers:
        return sequence

    def leader(u):
        return .7 * review['h'][u][0] + .3 * base['h'][u][0]

    def forward(u):
        return .65 * predicted[u][5] + .35 * predicted[u][1]

    best = max(challengers, key=leader)
    if (leader(best) - leader(current) > .05 and forward(best) >= forward(current)
            and len(_recent(horses[best])) >= 2):
        return promote(best)
    return sequence


def apply(history, day, course, dist, horses, order, model, estimates):
    if not history or not getattr(history,'runs',None) or not model or not estimates:
        return order
    day_id = day.toordinal()
    index = history_index(history)
    rows = features(index,day_id,course,dist,horses)
    if not rows:
        return order
    predicted = predict(rows)
    initial = rerank(course,order,horses,model,estimates,predicted)
    selected = refine_leader(order, initial, horses, model, estimates, predicted)
    import nankan_duel
    nankan_duel.attach(history, day_id, course, dist, horses, selected, predicted, estimates)
    size = max(map(int,horses))
    for u,row in rows.items():
        horses[u]['sequence_note'] = explain(index,day_id,course,dist,int(u),size,row)
    if order and selected[0]!=order[0]:
        horses[order[0]].pop('rider_lead_note',None)
        horses[selected[0]]['rider_lead_note'] = '近走の通過順、推定テン、騎手とこの距離の枠傾向を合わせて先頭候補を変更。'
    return selected
