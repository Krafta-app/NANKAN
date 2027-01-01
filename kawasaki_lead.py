"""川崎の通常戦で、想定前3頭に限って先頭を見直す。"""

import re

from rider_rates import MIN_RIDES


def _recent(horse):
    positions = []
    for run in horse.get("hist") or ():
        if not isinstance(run, dict):
            return []
        if re.search("取消|除外|取止|能試|調試", str(run.get("text") or "")):
            continue
        value = str(run.get("pas") or "").split("-")[0].strip()
        if not value.isdecimal() or not 1 <= int(value) <= 18:
            return []
        positions.append(int(value))
        if len(positions) == 3:
            break
    return positions


def _rider(horse):
    """比較には条件該当時の補正済み平均との差だけを使う。率そのものは足さない。"""
    rates = horse.get("rider_rates") or {}
    if not rates.get("lead") or not rates.get("front"):
        return None
    return sum(metric.get("delta") or 0. for metric in (rates["lead"], rates["front"])
               if metric.get("active") and (metric.get("n") or 0) >= MIN_RIDES)


def adjust(order, horses, model, estimates):
    """従来の逃げ対抗選定と同じ2モデルの合成値、騎手傾向の両方で優位な馬のみ。"""
    if len(order) < 3:
        return order
    leader = order[0]
    recent = _recent(horses.get(leader) or {})
    if len(recent) < 2 or recent.count(1) >= 2:
        return order
    old, new = (item.get("h", {}) for item in (model or {}, estimates or {}))
    scores = {}
    for u in order[:3]:
        horse = horses.get(u) or {}
        if horse.get("scratched") or not old.get(u) or not new.get(u):
            continue
        delta = _rider(horse)
        if delta is not None:
            scores[u] = (.7 * new[u][0] + .3 * old[u][0], delta)
    if leader not in scores:
        return order
    base, rider = scores[leader]
    challengers = [u for u, (value, trend) in scores.items()
                   if value > base and trend > rider]
    if not challengers:
        return order
    best = max(challengers, key=lambda u: scores[u][0])
    return [best] + [u for u in order if u != best]
