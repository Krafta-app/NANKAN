"""大井通常戦の同距離再対戦。対戦の着差は相手ごとに0.1秒単位で保持する。"""
from itertools import combinations


def collect(history, day, distance, race_no, names):
    """当日は馬の識別情報のみ参照。過去90日の直近2対戦を勝敗で絞る前に選ぶ。"""
    if not history or not day or not distance:
        return {}
    entries = history.race_entries("大井", day, race_no) if race_no else []
    births = {r.horse: r.birth for r in entries if r.birth}
    runs = {}
    for u, name in names.items():
        past = [r for r in history.horse_runs(name, before=day, places=("大井",))
                if 0 < (day-r.day).days <= 90 and r.dist == distance and r.rank and r.time_sec]
        # 翌日の出馬表がCSVにまだない場合も、同名の別馬を混ぜない。
        birth = births.get(name)
        if not birth and len({r.birth for r in past if r.birth}) > 1:
            continue
        runs[u] = {r.race_key: r for r in past if not birth or not r.birth or r.birth == birth}

    losses = {}
    for u, v in combinations(runs, 2):
        keys = sorted(runs[u].keys() & runs[v].keys())[-2:]
        if len(keys) < 2:
            continue
        for a,b in ((u,v),(v,u)):
            if all(runs[a][k].rank > runs[b][k].rank for k in keys):
                margins = [round(10*runs[a][k].time_sec)-round(10*runs[b][k].time_sec) for k in keys]
                if min(margins) >= 3:
                    losses.setdefault(a, []).append((b, *margins))
    return losses


def protected(projection, adjustments):
    """単騎優勢または逃げ・外枠先行の再現加点。一般的な前残り加点とは区別する。"""
    keep = {u for u, (delta, _) in adjustments.items() if delta > 0}
    if len(projection) > 1:
        first, second = sorted(projection, key=lambda u: projection[u]['lead'], reverse=True)[:2]
        if projection[first]['lead'] - projection[second]['lead'] >= .4:
            keep.add(first)
    return keep


def review(grades, horses, scores, names, totals):
    """元の確定評価を参照し、C→DかD→Eの一段のみ。総合点は変えない。"""
    result = dict(grades)
    for u, h in horses.items():
        old = grades.get(names[u])
        if old not in ('C','D') or h.get('scratched') or h.get('oi_h2h_protected'):
            continue
        sc = scores[u]
        for other, older, recent in sc.get('oi_losses', ()):
            if other not in horses or horses[other].get('scratched'):
                continue
            opponent = grades.get(names[other])
            if old == 'C' and min(older, recent) >= 3 and (recent >= 8 or totals[u] <= 35):
                new = 'D'
            elif old == 'D' and min(older, recent) >= 8 and opponent in ('S','A','B'):
                new = 'E'
            else:
                continue
            reason = (f"大井同距離で{other}番{names[other]}（{opponent}）に90日以内に2連敗"
                      f"（{older/10:.1f}秒差→{recent/10:.1f}秒差、総合{totals[u]}点）")
            result[names[u]] = new
            sc['boundary_note'] = reason
            sc.setdefault('grade_reasons', []).append(reason)
            break
    return result
