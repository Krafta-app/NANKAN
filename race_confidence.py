"""上位評価で3着までをカバーできるかの相対指標。確率ではない。"""
from __future__ import annotations
from dataclasses import dataclass
from math import floor


@dataclass(frozen=True)
class Coverage:
    score: int
    upper: int
    total: int
    gap: int | None
    riders: int
    rest_upper: int
    rest_lower: int

    @property
    def level(self):
        return "高" if self.score >= 55 else "中" if self.score >= 35 else "低"

    def line(self):
        detail = [f"B以上{self.upper}/{self.total}頭"]
        if self.upper < 3:
            detail.append(f"上位3着にC以下が最低{3-self.upper}頭必要")
        if self.riders:
            detail.append(f"C以下に騎手P10以上{self.riders}頭")
        if self.rest_lower > self.rest_upper:
            detail.append(f"60日以上の間隔はC以下{self.rest_lower}頭・B以上{self.rest_upper}頭")
        return f"上位評価の信頼度 {self.level}（{self.score}点）　" + "／".join(detail)


def coverage(rows):
    """各馬の最終評価、合計点、表示騎手P、前走間隔日。欠測は加減点しない。"""
    rows = list(rows)
    if len(rows) < 3 or any(g not in ('S','A','B','C','D','E') for g, *_ in rows):
        return None
    high = sorted((s for g,s,_,_ in rows if g in 'SAB'), reverse=True)
    low = [s for g,s,_,_ in rows if g in 'CDE']
    riders = sum(g in 'CDE' and (p or 0) >= 10 for g,_,p,_ in rows)
    rest = [sum(g in group and (days or 0) >= 60 for g,_,_,days in rows)
            for group in ('SAB','CDE')]
    gap = high[2] - max(low) if len(high) >= 3 and low else None
    raw = 100 * len(high) / len(rows) + max(-10, min(20, gap or 0)) / 2 - 5 * riders
    score = 0 if len(high) < 3 else max(0, min(100, floor(raw + .5)))
    return Coverage(score, len(high), len(rows), gap, riders, *rest)


def race_cautions(place, confidence, gap, leader_grade):
    """発走前の全頭で判断する。軸を固定できるかと相手を絞れるかは別。"""
    if place not in ("浦和", "大井") or confidence is None:
        return []
    notes = []
    if gap > 0 and leader_grade in ("B", "C", "D", "E"):
        notes.append("軸再考（最高点馬がB以下）")
    elif gap <= 4:
        reason = "首位同点" if gap == 0 else f"次点と{gap}点差"
        notes.append(f"1着固定注意（{reason}）")
    elif confidence.level == "高":
        notes.append("1着固定注意（B以上の層が厚い）")
    if confidence.total >= 12 and confidence.level == "低":
        label = "三連複見送り候補" if place == "大井" else "相手難"
        notes.append(f"{label}（12頭以上・B以上のカバー度低）")
    return notes
