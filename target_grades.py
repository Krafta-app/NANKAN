"""通常戦の最後にランクを見直す。着順や払戻は推論に渡さない。"""
import math

import grade_policy
import kawasaki_sab
import nankan_form


def _valid(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _logit(value):
    p = min(.985, max(.005, value))
    return math.log(p / (1 - p))


def _relative(rank, size):
    return (size - rank) / (size - 1) if _valid(rank) and 1 <= rank <= size else .5


def _form(horse):
    past = nankan_form._recent(horse)
    if not past:
        return .25, 0
    mix = sum(pop - .85 * finish for pop, finish, _ in past) / len(past)
    return mix + .35 * past[0][0], len(past)


def _estimate(h, sc, size, form, margin, rel, past):
    # 2026年7〜11月の南関通常戦の複勝払戻を目的変数にしたL2正則化ロジスティック回帰。
    # 既存の単独予測値は確率として表示せず、ランク間の境界だけに使う。
    base = 3 / size if size >= 8 else 2 / size
    y, w = h["class_form"]
    review = h.get("review_d") or ()
    q = review[3] if len(review) >= 4 else None
    t = h.get("tactic_place")
    z = (.3081012809 + .5323559921 * _logit(base)
         + .0241057025 * _logit(h["form_estimate"]) + .4875798507 * _logit(y)
         + .1378586648 * _logit(w) + .0307553133 * _logit(q if _valid(q) else base)
         + .0010911246 * _logit(t if _valid(t) else base)
         + .0139100964 * margin + .5482858402 * form
         + .3035609988 * _relative(sc.get("common_speed_rank"), size)
         - .1126024780 * _relative(h.get("tactic_rank"), size)
         + .0101912074 * rel + .0208747897 * (sc.get("score_6") or 0)
         - .0008896355 * min(120, sc.get("days_since_start") or 0)
         - .0185613716 * past)
    return 1 / (1 + math.exp(-z))


def _review(horse, score, size, context, means):
    review = horse.get("review_d")
    if not context or not review or len(review) < 4 or not review[1]:
        return None
    x, q, t = horse.get("form_estimate"), review[3], horse.get("tactic_place")
    if not all(_valid(v) and 0 < v < 1 for v in (x, q, t)):
        return None
    starts = review[1][:3]
    if not all(len(r) > 6 and _valid(r[6]) for r in starts):
        return None
    # 既存の時計比較。各過去走より前の同場・同距離の序盤ラップを基準とする。
    early = sum(r[6] for r in starts) / len(starts)
    form, points, _ = context
    gap = points - means[1]
    speed = nankan_form._num(score.get("common_speed_rank"))
    estimate = nankan_form._screen(size, speed, .65*q + .35*t, gap, form - means[0])
    if (estimate + x) / 2 < .65:
        return "近走実績と相手比較を合わせた予測がAの基準未満"
    if gap < 25:
        return "比較できた出走馬の平均に対する得点差が25点未満"
    if early > .5:
        return f"近{len(starts)}走の前半ペースが同場・同距離の基準より速く、A評価を保留"
    return None


def _extra_e(h, sc, size, context, means):
    if not context:
        return False
    rel, ability, meet = (sc.get(k) for k in ("score_5", "score_ability", "score_6"))
    if not (all(_valid(v) for v in (rel, ability, meet)) and
            0 <= rel <= 25 and 0 <= ability <= 24 and 0 <= meet <= 3):
        return False
    x, t = h.get("form_estimate"), h.get("tactic_place")
    review = h.get("review_d") or ()
    q = review[3] if len(review) >= 4 else None
    if not all(_valid(v) for v in (x, q, t)) or not 0 <= x <= 1:
        return False
    form, points, _ = context
    speed = nankan_form._num(sc.get("common_speed_rank"))
    risk = nankan_form._screen(size, speed, .65*q + .35*t, points - means[1], form - means[0])
    return (x + risk) / 2 <= .04


def _usable(h):
    values = h.get("class_form") or ()
    return (len(values) == 2 and all(_valid(v) and 0 < v < 1
                                    for v in (*values, h.get("form_estimate"))))


def _choice(before, h, sc, size, context, means, estimate):
    if before == "A":
        if estimate is not None and estimate >= .85 and h["class_form"][1] >= .50:
            return "S", "相手関係と補正時計から、勝ち切る見込みと複勝圏の安定度がともに高い"
        if estimate is None or estimate < .76:
            why = _review(h, sc, size, context, means)
            if why:
                return "B", why
    if before == "B" and estimate is not None and estimate < .25:
        return "C", "近走の時計と今回の相手を考慮すると複勝圏の裏付けが弱い"
    if before == "C" and estimate is not None and estimate >= .35:
        return "B", "補正時計と近走の相手関係を加味すると複勝圏を狙える"
    if before == "D" and _extra_e(h, sc, size, context, means):
        return "E", "能力・相手比較・対戦成績が低く、近走と展開の両面で複勝圏が遠い"
    # Cのうち、過去時計と対戦レベルを取り入れた予測が低い馬をD候補に加える。
    # E選別後に残る旧Dには巻き返しが多く、騎手の条件も満たすときだけDを維持。
    if before == "C" and estimate is not None and h["class_form"][0] <= .07:
        return "D", "近走の時計を馬場差と相手の強さで補正しても複勝圏の見込みが低い"
    if before == "D":
        rider = sc.get("jockey_p_base")
        if estimate is not None and h["class_form"][0] <= .05 and _valid(rider) and 0 <= rider <= 3:
            return "D", "補正時計や相手関係を含む予測が低く、騎手基礎Pも3以下"
        return "C", "複勝圏外と判断する材料がそろわず、D評価を見送り"
    return before, ""


def _expand(grade, h, sc, size, context, means, estimate):
    """Sと既存A・Eを固定する。新しい判定からの再昇降は行わない。"""
    if grade not in ("B", "C", "D") or estimate is None or not context:
        return grade, ""
    speed = sc.get("common_speed_rank")
    ability = sc.get("score_ability")
    meet = sc.get("score_6")
    pace, tactic = h.get("tactic_rank"), h.get("tactic_place")
    review = h.get("review_d") or ()
    y, win = h["class_form"]
    if grade == "B" and estimate >= .65:
        # 最初の通過順を使う先頭予想。過去の前半タイムは同場同距離で標準化済み。
        starts = review[1][:3] if len(review) >= 2 and review[1] else []
        if pace == 1 and starts and all(len(r) > 6 and _valid(r[6]) for r in starts):
            if sum(r[6] for r in starts) / len(starts) <= 1:
                return "A", "先頭候補で複勝圏の見込みが高く、近走の前半ペースにも無理がない"
        if win >= .30 and len(review) >= 4 and _valid(review[3]) and _valid(tactic):
            form, points, _ = context
            risk = nankan_form._screen(size, nankan_form._num(speed), .65 * review[3] + .35 * tactic,
                                        points - means[1], form - means[0])
            if risk >= .75:
                return "A", "近走の時計と相手比較がともに強く、勝ち切る力にも裏付けがある"
    if grade == "C" and estimate <= .12 and _valid(speed) and 8 <= speed <= size:
        if _valid(tactic) and tactic <= .05:
            return "D", "速度指数が8位以下で、展開を加味した複勝圏の見込みも低い"
        if _valid(ability) and 0 <= ability <= 15 and _valid(pace) and 8 <= pace <= size:
            return "D", "能力15点以下で、速度指数と想定位置がともに8番手以下"
    if grade == "D":
        # 上位の可能性を先に点検し、E拡大より優先する。
        if _valid(ability) and ability >= 30 and _valid(pace) and 1 <= pace <= 5:
            return "C", "能力30点以上で序盤5番手以内を見込み、前残りに注意"
        if _valid(meet) and meet >= 5 and _valid(speed) and 1 <= speed <= 5:
            return "C", "対戦評価5点以上で速度指数も5位以内、巻き返しに注意"
        if estimate <= .05 and _valid(ability) and 0 <= ability <= 27:
            recent = context[2][:3]
            if len(recent) == 3 and sum(row[1] for row in recent) / 3 <= .15:
                return "E", "近3走は頭数を考慮しても後方で、能力評価と複勝圏の見込みも低い"
            if (ability <= 24 and _valid(speed) and 8 <= speed <= size
                    and _valid(meet) and 0 <= meet <= 3 and y <= .03):
                return "E", "補正時計と対戦実績の両面で厳しく、速度指数も8位以下"
    return grade, ""


def apply(grades, horses, scores, names, totals, locks):
    active = {u: h for u, h in horses.items() if not h.get("scratched") and names[u] in grades}
    size = len(active)
    if size < 5 or any(scores[u].get("grade_kind") != grade_policy.ORDINARY for u in active):
        return grades
    ready = {u for u, h in active.items() if _usable(h)}
    if not any("class_form" in h for h in active.values()):
        return grades
    contexts = {u: nankan_form._context(h, scores[u], totals[u]) for u, h in active.items()}
    valid = [v for v in contexts.values() if v]
    # データが薄い場合はDを確定せず、他の既存判定を残す。
    sparse = min(len(valid), len(ready)) < max(4, .55 * size)
    means = [sum(v[i] for v in valid) / len(valid) for i in (0, 1)] if not sparse else None
    form = {u: _form(h) for u, h in active.items()}
    rel = {u: (scores[u].get("score_5") or 0) for u in active}
    avg_form = sum(v[0] for v in form.values()) / size
    avg_rel = sum(rel.values()) / size
    avg_points = sum(totals[u] for u in active) / size
    result = grades.copy()
    reasons, estimates = {}, {}
    for u, h in active.items():
        name = names[u]
        if sparse:
            if grades[name] == "D":
                result[name] = "C"
                reasons[u] = "比較できる南関の履歴が少なく、D評価を見送り"
            continue
        estimate = None
        if u in ready:
            estimate = _estimate(h, scores[u], size, form[u][0] - avg_form, totals[u] - avg_points,
                                 rel[u] - avg_rel, form[u][1])
        estimates[u] = estimate
        result[name], reasons[u] = _choice(grades[name], h, scores[u], size, contexts[u], means, estimate)
    kawasaki_sab._protect(result, grades, locks)
    # 直接対戦の保護を反映した従来の最終ランクから、対象馬を一度だけ見直す。
    current = result.copy()
    expanded = {}
    for u, estimate in estimates.items():
        name = names[u]
        result[name], expanded[u] = _expand(current[name], active[u], scores[u], size,
                                            contexts[u], means, estimate)
    kawasaki_sab._protect(result, current, locks)
    for u, reason in reasons.items():
        name = names[u]
        before, after = grades[name], result[name]
        if after != current[name]:
            before, reason = current[name], expanded[u]
        if before == after:
            continue
        sc = scores[u]
        for key in ("kawasaki_note", "sab_note", "form_note", "oi_extended_e", "expanded_e"):
            sc.pop(key, None)
        sc["boundary_note"] = reason
        if after in ("S", "A", "B", "C"):
            sc["sab_note"] = f"複勝判定 {before}→{after}　{reason}"
        sc.setdefault("grade_reasons", []).append(reason)
    return result
