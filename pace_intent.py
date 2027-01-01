"""序盤の役割推定。過去走の位置は最初に記録されたコーナーを使う。"""
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
import json
from pathlib import Path
import re
from statistics import median


def first(pas):
    s = str(pas or '').split('-')[0].strip()
    return int(s) if s.isdecimal() else 0


class _RiderTable(dict):
    """通常の騎手別集計に、実際の集計期間を添える。"""

    def __init__(self, values, start, end):
        super().__init__(values)
        self.period = f'{start:%Y.%m.%d}〜{end:%Y.%m.%d}'


def profiles(day):
    import nar_history as n
    return _profiles(n.get_history(), day)


@lru_cache(maxsize=3)
def _profiles(history, day):
    import nar_history as n
    model = n.ConnectionModel(history, day, window_days=180)
    table = {}
    start = end = None
    for run in model.rows:
        pos = first(run.pas)
        if not pos or not run.jockey:
            continue
        prev = model.history.horse_runs(run.horse, before=run.day, limit=1)
        last = first(prev[0].pas) if prev else 0
        if not last:
            continue
        start = min(start or run.day, run.day)
        end = max(end or run.day, run.day)
        counts = table.setdefault(run.jockey, [[0, 0, 0], [0, 0, 0]])[int(last <= 2)]
        counts[0] += 1
        counts[1] += pos == 1
        counts[2] += pos >= 4
    snapshot = Path(__file__).with_name('pace_riders.json')
    if snapshot.exists() and sum(c[0] for v in table.values() for c in v) < 3000:
        saved = json.loads(snapshot.read_text(encoding='utf8'))
        as_of = date.fromisoformat(saved['as_of'])
        if 0 <= (day - as_of).days <= 60:
            table = saved['table']
            # 保存版も作成日の前日まで。開催日からの180日と誤認させない。
            start, end = as_of - timedelta(days=180), as_of - timedelta(days=1)
    totals = [[sum(v[i][j] for v in table.values()) for j in range(3)] for i in range(2)]
    return _RiderTable(table, start or model.season_from, end or day - timedelta(days=1)), totals


def rider_label(rides, front_delta):
    """実測率はそのまま表示し、判定だけは同条件平均35走分で平滑化する。"""
    if rides < 12:
        return '保留'
    if rides < 30:
        return '参考'
    return '前寄り' if front_delta >= .05 else '控え寄り' if front_delta <= -.05 else '平均並み'


def apply_rider_profiles(horses, day):
    import nar_history as n
    table, totals = profiles(day)
    period = getattr(table, 'period', f'{day-timedelta(days=180):%Y.%m.%d}〜{day-timedelta(days=1):%Y.%m.%d}')
    pool = Counter({k: v[0][0] + v[1][0] for k, v in table.items()})
    for h in horses.values():
        h.pop('early_rider', None)
        h.pop('early_rider_rates', None)
        previous = (h.get('hist') or [None])[0]
        last = first(previous.get('pas')) if isinstance(previous, dict) else 0
        name = h.get('jockey') or ''
        title = f"先行傾向　{name or '騎手未定'}｜"
        key = n._resolve_short_name(name, pool)
        if not last or key not in table:
            h['rider_trend'] = title + ('保留｜前走の位置不明' if not last else '保留｜記録なし')
            continue
        i = int(last <= 2)
        kind = '前走1〜2番手' if i else '前走3番手以下'
        rides, leads, held = table[key][i]
        total, base, back = totals[i]
        if rides < 12 or not total:
            h['rider_trend'] = title + f'保留｜{kind}で{rides}走のみ'
            continue
        lead_delta = (leads - rides * base / total) / (rides + 35)
        front_delta = (rides * back / total - held) / (rides + 35)
        h['early_rider_rates'] = lead_delta, front_delta
        # 先行＝最初の記録地点で3番手以内。率の分母は今回と同じ前走位置区分の全騎乗。
        front = rides - held
        note = (f'{title}{rider_label(rides, front_delta)}｜3番手以内{front/rides:.1%}（{front}/{rides}走）'
                f'｜平均{(total-back)/total:.1%}｜先頭{leads/rides:.1%}｜{kind}｜{period}')
        h['rider_trend'] = note
        delta = ((leads - rides * base / total) - .35 * (held - rides * back / total)) / (rides + 35)
        h['early_rider'] = max(-.65, min(.65, delta * 5)), note


def intent(comment):
    for part in reversed(re.split('[。！？]', comment or '')):
        if re.search('逃げなくても|ハナに行かなくても|他馬を行かせて|逃げない(?!と)|逃げる必要はない|ハナ.{0,6}(こだわら|拘ら|必要は|切ら)ない(?!と)|無理.{0,5}(行かない|行かず|しない|せず)|控え(る|て|たい)|控える競馬|溜め(る|て)|番手.{0,5}(いい|良い|理想|希望)|好位から|差す競馬', part):
            return -1
        if re.search('逃げ(たい|てこそ|るしか|が条件|ないとダメ)|ハナ.{0,4}(切りたい|主張する|譲ら|条件|立ちたい|行きたい)|何が何でも.{0,5}(ハナ|逃げ|先手)|先手を取りたい|逃げないと(ダメ|駄目|厳しい)|ハナを切らないと', part):
            return 1
    return 0


def urawa_lead_switch(leader_positions, follower_positions):
    """直近順の有効な序盤位置で判定。後方にいたという根拠が2走分必要。"""
    return (len(leader_positions) >= 2 and min(leader_positions[:2]) >= 3
            and 1 in follower_positions[:2])


def _recent_positions(runner):
    positions = [first(row.get('pas')) for row in runner.get('hist', [])[:5]
                 if isinstance(row, dict)]
    return [pos for pos in positions if pos > 0][:2]


def order_front(runners, horses, comments, patterns, distance, *, course=""):
    speeds = [p['raw_speed_avg'] for p in runners if p.get('raw_speed_avg',0)>0]
    typical = median(speeds) if speeds else 0
    for p in runners:
        num = p['umaban']
        horse = horses[num]
        pattern = (patterns or {}).get(horse.get('uma_id')) or {}
        plan = intent(comments.get(str(num), comments.get(num,'')))
        p.pop("solo_column", None)
        p.pop("urawa_lead_note", None)
        p["lead_plan"] = plan
        p["prefers_second"] = plan == 0 and pattern.get("番手") == "◯" and pattern.get("逃げ") == "✕"
        runs = [(first(x.get('pas')), first(x.get('rank'))) for x in p['hist'][:5] if isinstance(x,dict)]
        runs = [(pos,r) for pos,r in runs if pos]
        weight = [1/(1+.35*j) for j in range(len(runs))]
        def rate(test):
            return sum(w for w,(pos,_) in zip(weight,runs) if test(pos))/(sum(weight)+.45)
        lead = rate(lambda x:x==1)
        sit = rate(lambda x:2<=x<=3)
        wins = sum(pos==1 and 1<=r<=3 for pos,r in runs)
        places = sum(2<=pos<=3 and 1<=r<=3 for pos,r in runs)
        fails = sum(pos>1 and r>3 for pos,r in runs)
        dependent = wins and fails and not any(pos>1 and 1<=r<=3 for pos,r in runs)
        stalk = places > wins or (pattern.get('番手')=='◯' and pattern.get('逃げ')=='✕')
        rider, note = horse.get('early_rider',(0,''))
        speed = p.get('raw_speed_avg') or typical
        ten = max(-1.4,min(1.4,(speed-typical)*.45))
        draw = p.get('first_corner_profile') or {}
        side = .45*bool(draw.get('exact_side_leads'))+.35*(draw.get('front2_rate') or 0)
        change = max(-.8,min(.8,(distance-(p.get('last_dist') or distance))/400))
        base = ten + side + change + rider - .50*min(p['est_pos'],9)
        # 先頭で好走した裏付けを優先。近走の逃げ回数だけで決めない。
        proof = .45*min(wins,2) - .45*(not wins and lead>.45)
        score = base + proof + lead*4 + sit*.85 + .65*bool(dependent) - .85*stalk + 2.4*plan
        p['front_score'] = score
        p['second_score'] = base + lead*2.2 + sit*2.0 + .25*stalk + .15*plan
        p['press'] = plan>0 or (plan==0 and (lead>=.42 or dependent and lead>=.22) and not stalk)
        p['stalk'] = plan<0 or (plan==0 and stalk)
        facts = [f"先頭{sum(pos==1 for pos,_ in runs)}/{len(runs)}走", f"3着内は先頭から{wins}回・2〜3番手から{places}回"]
        if dependent:
            facts.append(f"先頭以外で{fails}回が4着以下")
        if plan:
            facts.append('談話は先手を希望' if plan>0 else '談話は控える余地あり')
        if p.get('raw_speed_avg'):
            facts.append(f"推定テン代表値{speed:.1f}km/h")
        p['front_reason'] = '／'.join(facts)
        p['rider_note'] = note
    lead = max(runners,key=lambda p:p['front_score'])
    runners.remove(lead)
    rival = max(runners,key=lambda p:p['front_score'],default=None)
    if runners:
        second = max(runners,key=lambda p:p['second_score'])
        runners.remove(second)
        runners.insert(0,second)
    runners.insert(0,lead)
    lead['solo_column'] = True
    contenders = [p for p in runners if p['press'] and lead['front_score']-p['front_score'] <= 3.2]
    if len(contenders)>=2:
        pace = 'ハイペース'
        why = '・'.join(chr(0x245f+int(p['umaban'])) for p in contenders)+'が先手を主張し、序盤から競る想定。'
    elif not contenders and sum(p['est_pos']<=3.5 for p in runners)<=2:
        pace,why = 'スローペース','先手を強く主張する馬が少なく、序盤は落ち着く想定。'
    elif contenders and any(p is not lead and not p['stalk'] and lead['front_score']-p['front_score']<1.5 for p in runners):
        pace,why = 'やや速いペース','先手を取れる馬が接近。並びかければ序盤が速まる想定。'
    else:
        pace,why = 'ミドルペース','主張が重なりにくく、早めに隊列が決まる想定。'
    if (course == "浦和" and len(runners) >= 2 and lead["lead_plan"] <= 0
            and second["lead_plan"] >= 0 and not second["prefers_second"]
            and urawa_lead_switch(_recent_positions(lead), _recent_positions(second))):
        runners[:2] = [second, lead]
        lead.pop("solo_column", None)
        second["solo_column"] = True
        second["urawa_lead_note"] = "浦和補正：通過順のある直近2走で先頭経験のある馬を、2走とも序盤3番手以下だった馬より優先。"
        rival = lead
    return pace,why,rival
