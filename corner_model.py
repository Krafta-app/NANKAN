"""南関の最初の記録地点を推定する。学習済み対称木の推論は標準ライブラリのみ。"""
from functools import lru_cache
import json
from pathlib import Path
import re

from pace_intent import first, intent

MODEL_PATH = Path(__file__).with_name('corner_model.json')


def number(value, default=0):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


# 2023年1月〜2026年6月のNARからコースごとに求めた中央値。
# 最初の区間、残り600mまでの200m換算、上がり600m（秒）。
REFERENCES = {'大井1000': [12.2, 12.1, 37.1],
              '大井1200': [12.6, 12.27, 38.9],
              '大井1400': [13.2, 12.62, 39.4],
              '大井1600': [12.8, 12.86, 40.7],
              '大井1650': [15.5, 12.72, 40.8],
              '大井1700': [19.2, 13.02, 40.1],
              '大井1800': [12.8, 12.92, 39.7],
              '大井2000': [12.5, 12.99, 40.3],
              '大井2400': [13.3, 13.33, 40.1],
              '大井2600': [12.8, 13.25, 40.45],
              '川崎1400': [13.0, 13.23, 41.5],
              '川崎1500': [17.6, 12.91, 41.6],
              '川崎1600': [12.8, 13.06, 41.1],
              '川崎2000': [12.7, 13.63, 42.0],
              '川崎2100': [18.1, 13.29, 40.8],
              '川崎900': [17.4, 12.07, 38.5],
              '浦和1300': [18.6, 13.06, 39.85],
              '浦和1400': [12.5, 12.93, 40.2],
              '浦和1500': [18.8, 13.0, 40.1],
              '浦和2000': [13.0, 13.41, 40.9],
              '浦和800': [12.1, 12.7, 36.3],
              '船橋1000': [12.2, 12.15, 38.6],
              '船橋1200': [12.6, 12.5, 39.7],
              '船橋1500': [19.4, 13.11, 40.8],
              '船橋1600': [12.7, 12.96, 40.4],
              '船橋1700': [18.5, 13.0, 40.5],
              '船橋1800': [12.3, 13.03, 40.8],
              '船橋2200': [13.2, 13.62, 41.3]}


def splits(run, distance):
    ref = REFERENCES.get(str(run.get('place')) + str(distance))
    if not ref or distance <= 600:
        return 0., 0., 0.
    lap, total, final = run.get('opening'), run.get('total_time'), run.get('last600')
    if not total and run.get('time'):
        # 同期できない日は出馬表の走破時計と上がりを使う。区間の異常値は除外。
        match = re.search(r'3F\s*([0-9]+\.[0-9])', str(run.get('text') or ''))
        if match:
            total, final = run['time'], float(match[1])
            if not isinstance(total, (float, int)) or not 9 < (total-final)*200/(distance-600) < 18:
                total = None

    def clip(v):
        return max(-1.5, min(1.5, v))

    tempo = clip(ref[0]-lap) if lap else 0.
    if not total or not final or not 28 <= final <= 55:
        return tempo, 0., 0.
    return tempo, clip(ref[1] - (total-final)*200/(distance-600)), clip((ref[2]-final)/3)


def profile(horse, gate, size, distance, course):
    runs = []
    rider = horse.get('jockey')
    for run in (horse.get('hist') or [])[:5]:
        if not isinstance(run, dict):
            continue
        p = first(run.get('pas'))
        if not 1 <= p <= 20:
            continue
        n = max(p, 2, number(run.get('field_size')) or 11)
        d = number(run.get('dist')) or distance
        change = max(-900, min(900, distance - d)) / 400
        same = run.get('place') == course
        frac = (p - 1) / (n - 1)
        draw = ((number(run.get('gate_no')) or (n+1)/2) - 1) / (n - 1)
        rank = number(run.get('rank'))
        pop = number(run.get('pop'))
        # 距離延長で前進しやすい馬を拾う。今回の人気や着順は参照しない。
        tempo, early, finish = splits(run, d)
        runs.append(dict(tempo=tempo, early=early, finish=finish, pos=p, frac=frac, adj=frac - .13 * change,
                         dist=change, course=same, draw=draw, size=n,
                         ride=bool(rider and rider == run.get('jockey')),
                         lead=p == 1, sit=2 <= p <= 3, front=p <= 5,
                         late=frac >= .7, failed=rank > 3, good=1 <= rank <= 3,
                         rank=(rank - 1)/(n - 1) if rank else .5,
                         pop=(pop - 1)/(n - 1) if pop else .5))
    if not runs:
        return None
    weights = [.77**i * (1 + .25*r['course']) / (1 + .32*abs(r['dist']))
               for i, r in enumerate(runs)]
    mass = sum(weights)

    def avg(key):
        return sum(w*r[key] for w, r in zip(weights, runs)) / mass

    f = {key: avg(key) for key in runs[0]}
    f.update({'last_'+key: value for key, value in runs[0].items()})
    lead_good = sum(r['lead'] and r['good'] for r in runs)
    other_good = sum(not r['lead'] and r['good'] for r in runs)
    nonlead = sum(not r['lead'] for r in runs)
    sit = sum(r['sit'] for r in runs)
    same_ride = [r for r in runs if r['ride']]
    rider_lead, rider_front = horse.get('early_rider_rates', (0, 0))
    f.update(n=len(runs), size_today=size, distance=distance, gate=gate,
             rail=gate == 1, draw_today=(gate-1) / max(1, size-1),
             urawa=course == '浦和', oi=course == '大井', kawasaki=course == '川崎',
             best=min(r['frac'] for r in runs), worst=max(r['frac'] for r in runs),
             recent=sum(r['adj'] for r in runs[:2])/min(2, len(runs)),
             lead_good=lead_good, other_good=other_good,
             need=bool(lead_good and nonlead >= 2 and not other_good
                       and sum(not r['lead'] and r['failed'] for r in runs) >= 2),
             stalk=sit >= 2 and nonlead == len(runs),
             sit_good=sum(r['sit'] and r['good'] for r in runs),
             pair_stalk=len(same_ride) >= 2 and all(r['sit'] for r in same_ride),
             pair_lead=sum(r['lead'] for r in same_ride),
             rider_lead=rider_lead, rider_front=rider_front,
             lead_rider=rider_lead*f['lead'], front_rider=rider_front*f['front'])
    f['fastest'] = max(r['early'] for r in runs)
    f['pace_best'] = max(r['tempo'] for r in runs)
    f['proven'] = max(r['tempo']-r['frac'] for r in runs)
    f['speed'] = .45*f['early'] + .25*f['tempo'] - f['adj']
    f['draw_change'] = f['draw_today'] - f['draw']
    f['move'] = f['last_frac'] - f['frac']
    f['press'] = (.62*f['lead'] + .23*f['sit'] + .15*(1-f['adj']) + rider_lead)
    return f


def features(horses, distance, course):
    """全頭の事前情報だけで相手関係を構築。取消後の出走馬順で両隣を選ぶ。"""
    gates = sorted((u for u in horses if not horses[u].get("scratched")), key=int)
    size = max(map(int, gates), default=0)
    rows = {u: profile(horses[u], int(u), size, distance, course)
            for u in gates}
    valid = {u: f for u, f in rows.items() if f}
    for i, u in enumerate(gates):
        f = rows[u]
        if not f:
            continue
        inner = [rows[v] for v in gates[:i] if rows[v]]
        outer = [rows[v] for v in gates[i+1:] if rows[v]]
        others = inner + outer
        if not others:
            continue
        for key in ('adj', 'press', 'recent', 'pop', 'front', 'lead', 'tempo', 'early', 'speed', 'fastest', 'proven'):
            values = [x[key] for x in others]
            f[key+'_margin'] = f[key] - sum(values)/len(values)
            f[key+'_order'] = sum(v > f[key] for v in values)
            f[key+'_gap'] = f[key] - (min(values) if key in ('adj', 'recent', 'pop') else max(values))
        for label, j in (('inside', i-1), ('outside', i+1), ('two_in', i-2)):
            adj = rows[gates[j]] if 0 <= j < len(gates) else None
            f[label+'_press'] = adj['press'] if adj else -1
            f[label+'_late'] = adj['late'] if adj else -1
        f['inner_max'] = max((r['press'] for r in inner), default=0)
        f['outer_max'] = max((r['press'] for r in outer), default=0)
        f['pressure'] = sum(r['press'] for r in others if r['press'] >= .32)
        f['duel'] = f['pressure'] * f['lead']
        f['flex'] = f['pressure'] * bool(f['other_good']) * f['sit']
        f['insist'] = f['pressure'] * f['need']
        f['follow'] = max(0, f['inside_press'], .7*f['two_in_press']) * f['front']
        f['closed'] = max(0, f['outside_press']) * (1-f['front'])
        f['space'] = max(0, f['inside_late'], f['outside_late']) * f['front']
    return valid


def raw_score(values, trees):
    score = 0.
    for splits, leaves in trees:
        index = 0
        for i, (k, cut) in enumerate(splits):
            if values[k] > cut:
                index |= 1 << i
        score += leaves[index]
    return score


@lru_cache(maxsize=1)
def load_model():
    return json.loads(MODEL_PATH.read_text(encoding='utf8'))


def _start_issue(text):
    if re.search('出遅れ(癖|がち|が多|ることが多)|出負け(がち|が多)|ゲート(が|の出が)(遅い|遅く|課題|苦手)|スタートが(遅い|遅く|苦手)', text):
        return 'habit'
    if re.search('(?:前走|前回)[^。]{0,32}(?:出遅れ|出負け)(?:た|て|が響|が痛|が影響)|ゲートで(?:アオ|あお)(?:った|り気味だった)', text):
        return 'once'
    return ''


def project(horses, comments, patterns, distance, course, prior=None):
    """先頭を一頭選び、残り四枠は前5頭の見込みで確保。その中で番手を選ぶ。"""
    horses = {u: h for u, h in horses.items() if not h.get('scratched')}
    if course not in ('川崎', '浦和', '大井') or len(horses) < 6 or not MODEL_PATH.exists():
        return {}
    texts = {u: ((comments or {}).get(str(u)) or (comments or {}).get(u) or '') for u in horses}
    starts = {u: _start_issue(t) for u, t in texts.items()}
    field = features(horses, distance, course)
    if len(field) < max(5, len(horses)*.6):
        return {}
    model = load_model()
    scores = {}
    for u, f in field.items():
        values = [f[k] for k in model['features']]
        lead, five, sit = [raw_score(values, model['models'][name])
                           for name in ('lead', 'five', 'sit')]
        memo = (patterns or {}).get(horses[u].get('uma_id')) or {}
        comment = texts[u]
        plan = intent(comment)
        if not plan and re.search('逃げが理想|逃げてこそ|ハナが理想', comment):
            plan = 1
        if not plan and re.search('控える競馬を教|砂を被る競馬を教|番手で折り合|今回は番手から', comment):
            plan = -1
        wait = (memo.get('番手') == '◯' and memo.get('逃げ') == '✕')
        likely_sit = plan < 0 or (not plan and (wait or f['stalk'] or f['pair_stalk']))
        # 明言された戦術と登録メモは過去の結果から推定できないため、限定的に反映。
        lead += 1.05*plan - .55*(wait and not plan)
        five += .35*(plan > 0) - .38*bool(re.search('差す競馬|溜めて|後方から', comment))
        sit += .35*(wait and plan <= 0)
        # 7〜9月の比較で選んだ僅差時の補正。従来のテン速度・同枠実績を残す。
        lead += .20 * (u == prior)
        notes = []
        recovery = False
        if starts[u] == 'habit':
            lead -= .45
            five -= .30
            notes.append('談話で発馬に課題')
        elif starts[u] == 'once' and f['last_pos'] >= 5 and f['lead'] > 0:
            # 近走で実際に先手を取れた馬の一度の出遅れと、慢性的な遅れを区別。
            lead += .4
            five += .2
            recovery = plan >= 0 and not wait and f['lead_good'] >= 2
            notes.append('前走の発馬に課題。今回はスタートが決まれば前進も')
        if f['rail'] and f['lead']:
            notes.append('最内から先手を取った場合は内を確保できる')
        if plan:
            notes.append('談話で先手を希望' if plan > 0 else '談話では控える余地あり')
        if f['need']:
            notes.append('近走の3着内は逃げた時のみ。先手を取りたい型')
        elif f['pair_stalk']:
            notes.append('今回の騎手との近走はすべて2〜3番手')
        elif f['stalk']:
            notes.append('近走は逃げずに2〜3番手が複数回')
        elif f['sit_good'] and f['lead_good'] and f['pressure'] >= .6:
            notes.append('逃げと番手の両方で好走。競れば控える余地あり')
        scores[u] = dict(lead=lead, five=five, sit=sit, stalk=likely_sit, notes=notes, recovery=recovery)
    gates = sorted(horses, key=int)

    def lead_key(u):
        return scores[u]['lead'], scores[u]['five'], -int(u)

    for i, u in enumerate(gates):
        if u not in scores:
            continue
        for v in gates[max(0, i-1):i+2]:
            if u != v and starts[v] == 'habit':
                scores[u]['lead'] += .1 * field[u]['front']
                scores[u]['five'] += .12 * field[u]['front']
                scores[u]['notes'].append(f'隣の{v}番に発馬の課題。先に動ける余地あり')
                break
    leader = max(scores, key=lead_key)
    for u, row in scores.items():
        i = gates.index(u)
        if 0 < i-gates.index(leader) <= 2 and field[u]['front'] >= .4:
            row['notes'].append(f'内の{leader}番が先手を取れば、その外で追走しやすい並び')
        for j in (i-1, i+1):
            if 0 <= j < len(gates):
                v = gates[j]
                if not starts[v] and v in field and field[v]['n'] >= 3 and field[v]['late'] > .65:
                    row['notes'].append(f'隣の{v}番は序盤後方が多く、前に出る余地あり')
                    break
    rest = sorted((u for u in scores if u != leader),
                  key=lambda u: (-scores[u]['five'], -scores[u]['sit'], int(u)))
    front = sorted(rest[:4], key=lambda u: -(scores[u]['sit'] + .5*scores[u]['five']))
    return {u: scores[u] for u in [leader] + front + rest[4:]}


def attach_past_times(horses, day, history=None):
    """既存のNARデータから馬名・日付・競馬場・距離の一致した過去走だけを補う。"""
    if history is None:
        import nar_history
        history = nar_history.get_history()
    for horse in horses.values():
        past = history.horse_runs(horse.get('name', ''), before=day)
        by_date = {(x.day.year % 100, x.day.month, x.day.day, x.place, x.dist): x for x in past}
        for run in (horse.get('hist') or [])[:5]:
            if not isinstance(run, dict):
                continue
            parts = str(run.get('date', '')).split('.')
            if len(parts) != 3 or not all(p.isdecimal() for p in parts):
                continue
            y, m, d = map(int, parts)
            row = by_date.get((y % 100, m, d, run.get('place'), number(run.get('dist'))))
            if row and row.race_key in history.races:
                run.update(opening=history.races[row.race_key].opening,
                           total_time=row.time_sec, last600=row.agari)
