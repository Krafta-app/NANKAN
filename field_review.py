"""通常戦の騎手補正と、最高点馬に添える3着内候補の選定。"""
from statistics import mean


def _number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _support(horse):
    # 今回の人気は使わない。近5走欄の着順がある3走で、頭数の違いをならす。
    runs = [r for r in (horse.get("hist") or [])[:5]
            if isinstance(r, dict) and 1 <= _number(r.get("rank")) <= 18]
    values = []
    for r in runs[:3]:
        n, p = _number(r.get("field_size")), _number(r.get("pop"))
        if 1 <= p <= n and n > 1:
            values.append((n - p) / (n - 1))
    return mean(values) if values else None


def _place_estimate(horse):
    # 過去の南関走がない馬に入る代用値の0を、3着内見込みゼロと扱わない。
    review = horse.get("review_d")
    if not review or horse.get("tactic_place") is None:
        return None
    return max(0, min(1, review[3]))


def _center(values):
    valid = [v for v in values.values() if v is not None]
    avg = mean(valid) if valid else 0
    return {u: v - avg if v is not None else 0 for u, v in values.items()}


def _limit(value, cap):
    return max(-cap, min(cap, round(value)))


def apply(horses, scores, total, enabled=True):
    """調教順位の確定時にも素点から再計算。相手用の比較点は合計や印に足さない。"""
    for sc in scores.values():
        for key in ("score_field", "field_jockey_mean", "partner_points"):
            sc.pop(key, None)
    active = {str(u): h for u, h in horses.items() if not h.get("scratched")}
    if not enabled or len(active) < 3 or any(
        not scores.get(u) or scores[u].get("is_newcomer") or "exchange_form" in scores[u]
        or not scores[u].get("jockey_p_enabled", True) or scores[u].get("jockey_p_base") is None
        or scores[u].get("score_ability") is None for u in active
    ):
        return
    original = {u: total(scores[u]) for u in active}
    riders = {u: scores[u]["jockey_p_base"] for u in active}
    avg = mean(riders.values())
    estimates = {u: _place_estimate(h) for u, h in active.items()}
    use_model = sum(v is not None for v in estimates.values()) >= 3
    placed = _center(estimates)
    support = _center({u: _support(h) for u, h in active.items()})
    points = _center(original)
    for u in active:
        sc = scores[u]
        # 基礎Pを比較。乗り替わり差・相性ボーナスは再加算しない。
        rider = .8 * (riders[u] - avg)
        sc["score_field"] = _limit(rider, 5)
        sc["field_jockey_mean"] = avg
        # 元の総合点に含まれる情報の重複を抑える。欠損馬は素点のまま。
        change = 0
        if use_model and estimates[u] is not None:
            change = _limit(30 * placed[u] + 16 * support[u] + rider - .4 * points[u], 8)
        sc["partner_points"] = original[u] + change if use_model else total(sc)


def use_partners(course):
    # 総合点順よりも後半期間の捕捉数が伸びた2場に限定する。
    return course in ("浦和", "船橋")


def shortlist(horses, scores, total, course):
    """最高点馬＋相手2頭。最高点と比較点の同点は馬番順。"""
    active = [str(u) for u, h in horses.items() if not h.get("scratched")]
    if len(active) < 3 or any("partner_points" not in scores.get(u, {}) for u in active):
        return []
    ranked = sorted(active, key=lambda u: (-total(scores[u]), int(u)))
    if not use_partners(course):
        return ranked[:3]
    first = ranked[0]
    others = sorted((u for u in active if u != first),
                    key=lambda u: (-scores[u]["partner_points"], int(u)))
    return [first, *others[:2]]
