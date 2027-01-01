"""川崎通常戦のB・C境界。元の点とS・A・D・Eを保ち、発走前の情報のみ参照する。"""
import re


def _number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _runs(horse):
    for run in (horse.get("hist") or [])[:5]:
        if not isinstance(run, dict) or not 1 <= _number(run.get("rank")) <= 18:
            continue
        if not re.search("能試|調試|取消|除外|取止", str(run.get("text") or "")):
            yield run


def _front(run):
    for position in str(run.get("pas") or "").split("-"):
        if 1 <= _number(position) <= 18:
            return int(position) <= 3
    return False


def reasons(u, horse, sc, grade, size, points):
    """1400mの位置取りと頭数に応じた3着内予測を、同じ元ランクに対して調べる。"""
    if grade not in ("B", "C") or size < 3 or horse.get("scratched"):
        return []
    if {"直接対決", "前走騎手が他馬に騎乗"}.intersection(sc.get("grade_reasons") or ()):
        return []
    why = []
    speed = _number(sc.get("common_speed_rank"))
    fast = 1 <= speed <= 3
    pos = horse.get("tactic_rank")
    if sc.get("race_distance") == 1400 and pos and 1 <= pos <= size:
        runs = list(_runs(horse))
        if grade == "C" and int(u) <= (size + 1) // 2 and pos <= 4:
            if any(1400 <= _number(r.get("dist")) <= 1600 and _front(r) for r in runs):
                why.append(f"1400m内寄り・想定{pos}番手・近距離で先行歴")
        if grade == "B" and int(u) > .67 * size and pos >= 7 and not fast:
            if not any(r.get("place") == "川崎" and 1300 <= _number(r.get("dist")) <= 1500
                       and _number(r["rank"]) <= 3 for r in runs):
                why.append(f"1400m外寄り・想定{pos}番手・当地近距離で好走歴なし")
    # 対象走の欠損時に入る代用値の0を判定に使わない。
    review = horse.get("review_d")
    if review and horse.get("tactic_place") is not None:
        estimate = review[3]
        if grade == "C" and points >= 30 and estimate >= 3 / size + .12:
            why.append(f"{size}頭立てで3着内予測が基準を上回る")
        if grade == "B" and not fast and estimate <= 3 / size - .08:
            why.append(f"{size}頭立てで3着内予測が低く速度上位の裏付けなし")
    return why


def apply(grades, horses, scores, names, totals, locks):
    active = [u for u, h in horses.items() if not h.get("scratched") and names[u] in grades]
    result = dict(grades)
    changes = {}
    for u in active:
        name = names[u]
        old = grades[name]
        why = reasons(u, horses[u], scores[u], old, len(active), totals[u])
        if why:
            changes[name] = (u, why)
            result[name] = "B" if old == "C" else "C"
    # 直接対戦の制約がある組で、今回の変更により敗者が優位になるのを防ぐ。
    order = "SABCDE"
    for lock in locks or ():
        winner, loser = lock.get("winner"), lock.get("loser")
        if winner not in result or loser not in result:
            continue
        margin = 1 if lock.get("strength") == "strong" else 0
        if order.index(result[loser]) < order.index(result[winner]) + margin:
            if grades[loser] == "C":
                result[loser] = grades[loser]
            if grades[winner] == "B":
                result[winner] = grades[winner]
    for name, (u, why) in changes.items():
        if result[name] == grades[name]:
            continue
        note = f"川崎判定 {grades[name]}→{result[name]}　" + "、".join(why)
        scores[u]["kawasaki_note"] = note
        scores[u].setdefault("grade_reasons", []).append(note)
    return result
