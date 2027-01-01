"""川崎通常戦でS・A・Bの境界を再確認する。先着関係を保ち、素点は変えない。"""
import math

import grade_policy
import nankan_form


def _logit(value):
    value = max(.015, min(.985, value))
    return math.log(value / (1 - value))


def _check_b(horse, score, context, size, means):
    """南関の他3場・2026年7〜11月の3,643頭で推定した補助判定。"""
    form, points, past = context
    speed = grade_policy.number(score.get("common_speed_rank"))
    if len(past) < 2 or not 4 <= speed <= size or not 1 <= score["jockey_p_base"] < 6:
        return False
    position = horse.get("tactic_rank") or 99
    z = (.001302430483 - .446478941138 * math.log((size - 3) / 3)
         + .324731355151 * _logit(horse["form_estimate"])
         + .263874184494 * _logit(horse["review_d"][3])
         + .078624276388 * _logit(horse["tactic_place"])
         + .576458460342 * (form - means[0]) + .026925148518 * (points - means[1])
         + .435141835453 * (size - speed) / (size - 1)
         - .063802340962 * ((size - position) / (size - 1) if 1 <= position <= size else .5)
         - .013262099997 * score["jockey_p_base"]
         - .000838157743 * score["days_since_start"]
         - .156184505328 * past[0][0] - .050249672309 * past[0][1])
    return z < _logit(.30)


def _decision(grade, horse, sc, context, size, means):
    if (grade not in ("A", "B") or sc.get("grade_kind") != grade_policy.ORDINARY
            or sc.get("kawasaki_note") or "2連敗" in (sc.get("boundary_note") or "")
            or {"直接対決", "前走騎手が他馬に騎乗"}.intersection(sc.get("grade_reasons") or ())):
        return
    x, q, t = horse.get("form_estimate"), horse["review_d"][3], horse["tactic_place"]
    if not all(isinstance(v, (float, int)) and 0 < v < 1 for v in (x, q, t)):
        return
    days, rider = sc.get("days_since_start"), sc.get("jockey_p_base")
    ranks = grade_policy.recent_ranks(horse)
    if not (ranks and isinstance(days, (int, float)) and 0 < days < 100
            and isinstance(rider, (int, float)) and rider > 0):
        return
    combined = .7 * x + .3 * (.65 * q + .35 * t)
    if grade == "A":
        if (rider >= 5 and any(1 <= v <= 3 for v in ranks)
                and q >= .50 and combined >= .70 and x >= .75):
            if combined >= .74 and q >= .70 and t >= .60:
                return "S", "近走・相手関係と展開の3予測がそろい、過去に3着内実績"
            if rider >= 8 and ranks[:4].count(1) >= 3 and days <= 60:
                return "S", f"近{min(4, len(ranks))}走で3勝以上、前走から{days}日で相手比較も高評価"
        if combined < .40 and q < .45 and t < .45:
            return "B", "近走と対戦相手、展開を合わせた3着内予測がAの基準を下回る"
    elif combined < .35 and _check_b(horse, sc, context, size, means):
        return "C", "速度4位以下・騎手基礎P6未満で相手比較と補助予測も低め"


def _protect(result, original, locks):
    """複数の対戦関係が連鎖する場合も、既存の先着差を必要な範囲で保つ。"""
    order = "SABCDE"
    while True:
        revert = set()
        for link in locks or ():
            a, b = link.get("winner"), link.get("loser")
            if a not in original or b not in original:
                continue
            gap = order.index(original[b]) - order.index(original[a])
            required = min(gap, int(link.get("strength") == "strong"))
            if order.index(result[b]) - order.index(result[a]) < required:
                revert.update(n for n in (a, b) if original[n] != result[n])
        if not revert:
            return
        for name in revert:
            result[name] = original[name]


def apply(grades, horses, scores, names, totals, locks):
    active = {u:h for u,h in horses.items() if not h.get("scratched") and names[u] in grades}
    size = len(active)
    if size < 5:
        return grades
    rows = {u:nankan_form._context(h, scores[u], totals[u]) for u,h in active.items()}
    rows = {u:row for u,row in rows.items() if row}
    if len(rows) < max(4, .55 * size):
        return grades
    means = [sum(row[i] for row in rows.values()) / len(rows) for i in (0, 1)]
    result = grades.copy()
    notes = {}
    for u, context in rows.items():
        name = names[u]
        move = _decision(grades[name], horses[u], scores[u], context, size, means)
        if move:
            result[name], notes[u] = move
    _protect(result, grades, locks)
    for u, why in notes.items():
        name = names[u]
        if result[name] == grades[name]:
            continue
        sc = scores[u]
        sc["boundary_note"] = why
        sc["sab_note"] = f"川崎判定 {grades[name]}→{result[name]}　{why}"
        sc.setdefault("grade_reasons", []).append(why)
    return result
