"""通常戦のAとBの境界、前が競る場合のDを見直す。S・B以上の顔ぶれ・Eは維持。"""
import math

import grade_policy
import kawasaki_sab
import nankan_form
import rider_rates


def _rider_delta(horse):
    # 条件に合う母集団が十分ある場合のみ、縮小済みの平均との差を使う。
    data = horse.get("rider_rates") or {}
    shift = 0.
    for key in ("lead", "front"):
        row = data.get(key) or {}
        if row.get("active") is True and (row.get("n") or 0) >= rider_rates.MIN_RIDES:
            shift += row.get("delta") or 0.
    return shift


def _decision(grade, horse, sc, size):
    if (grade not in ("A", "B", "D") or sc.get("grade_kind") != grade_policy.ORDINARY
            or sc.get("kawasaki_note") or sc.get("sab_note")
            or "2連敗" in (sc.get("boundary_note") or "")
            or {"直接対決", "前走騎手が他馬に騎乗"}.intersection(sc.get("grade_reasons") or ())):
        return
    profile = horse.get("duel_profile")
    review = horse.get("review_d")
    if not profile or not review or len(review) < 4 or not review[1]:
        return
    rank = horse.get("tactic_rank")
    days, rider = sc.get("days_since_start"), sc.get("jockey_p_base")
    if not (isinstance(rank, int) and 1 <= rank <= size
            and isinstance(days, (int, float)) and 1 <= days <= 95
            and isinstance(rider, (int, float)) and 0 <= rider <= 30):
        return
    solo, joint, tie = (profile.get(k) for k in ("solo", "joint", "tie"))
    x, q, t = horse.get("form_estimate"), review[3], horse.get("tactic_place")
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and 0 < v <= 1
               for v in (solo, joint, tie, x, q, t)):
        return
    past = nankan_form._recent(horse)
    if len(past) < 2:
        return
    placed = any(r[2] <= 3 for r in past)
    combined = .7 * x + .3 * (.65 * q + .35 * t)
    if rank <= 3:
        if grade == "A" and combined < .45 and joint >= 1.5 * solo and _rider_delta(horse) < 0:
            return "B", "同列先頭の見込みが単騎を上回り、騎手の条件別成績と近走評価が低め"
        if grade == "B" and combined >= .60 and rider >= 5 and placed and solo + joint < .40:
            return "A", f"序盤は{rank}番手候補。逃げられない場合も考慮し、近走の3着内実績と相手比較を評価"
    elif grade == "D" and combined >= .10 and tie >= .60 and placed:
        return "C", "先頭が並ぶ見込みが高く、近走に3着内があるため差し込みを警戒"


def apply(grades, horses, scores, names, totals, locks, place):
    active = {u:h for u, h in horses.items() if not h.get("scratched") and names[u] in grades}
    size = len(active)
    if place not in grade_policy.COURSES or size < 5 or not any(h.get("duel_profile") for h in active.values()):
        return grades
    known = sum(nankan_form._context(h, scores[u], totals[u]) is not None for u, h in active.items())
    if known < max(4, .55 * size):
        return grades
    result = grades.copy()
    notes = {}
    for u, h in active.items():
        name = names[u]
        # 川崎のA/Bには既存の場別ルールがある。
        if place == "川崎" and grades[name] != "D":
            continue
        change = _decision(grades[name], h, scores[u], size)
        if change:
            result[name], notes[u] = change
    kawasaki_sab._protect(result, grades, locks)
    for u, reason in notes.items():
        name = names[u]
        if result[name] == grades[name]:
            continue
        sc = scores[u]
        sc["boundary_note"] = reason
        sc["sab_note"] = f"展開判定 {grades[name]}→{result[name]}　{reason}"
        sc.setdefault("grade_reasons", []).append(reason)
    return result
