"""大井の通常戦。近走で好走した時の位置と今回の隊列を照合する。"""
import os

from pace_intent import first


def enabled():
    return os.getenv('NANKAN_OI_REFINEMENT', '1').lower() not in ('0', 'false')


def number(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def outside(gate, size):
    return 0 < gate <= size and (gate - .5) / size >= 2/3


def dependence(history):
    """直近5走で好走が特定の形に限られ、それ以外で複数回凡走した馬。"""
    runs = []
    for h in history or []:
        if len(runs) == 5:
            break
        if not isinstance(h, dict):
            return
        if any(word in str(h.get('text') or '') for word in ('能試','調試','取消','除外','取止')):
            continue
        rank, pos = number(h.get('rank')), first(h.get('pas'))
        gate, n = number(h.get('gate_no')), number(h.get('field_size'))
        if not (0 < rank <= n and 0 < pos <= n and 0 < gate <= n):
            return
        runs.append((rank <= 3, pos == 1, outside(gate, n) and pos <= 3))
    good = [r for r in runs if r[0]]
    if not good:
        return
    for label, keys in [('逃げ', (1,)), ('外枠先行', (2,)), ('逃げか外枠先行', (1, 2))]:
        def matches(row):
            return any(row[k] for k in keys)
        if all(map(matches, good)) and sum(not matches(r) for r in runs) >= 2:
            return label, keys, len(good), sum(map(matches, runs)), len(runs)


def adjust(horses, projection, patterns=None):
    """同点・僅差は保留。既存の逃げ実績加点と別に、再現性の高い条件だけ加減。"""
    if len(projection) < 5:
        return {}
    size = max(map(int, horses))
    order = list(projection)
    lead = projection[order[0]]['lead']
    second = max(projection[u]['lead'] for u in order[1:])
    out = {}
    for i, u in enumerate(order, 1):
        memo = (patterns or {}).get(horses[u].get('uma_id')) or {}
        if any(memo.get(k) in ('◯', '✕') for k in ('逃げ','番手','内枠','中枠','外枠')):
            continue
        condition = dependence(horses[u].get('hist'))
        if not condition:
            continue
        label, keys, wins, tries, n = condition
        outer = outside(int(u), size)
        signals = []
        if 1 in keys:
            gap = projection[u]['lead'] - (second if i == 1 else lead)
            signals.append(1 if gap >= .4 else -1 if gap <= -1 else 0)
        if 2 in keys:
            signals.append(-1 if not outer or i > 5 else 1 if i <= 3 else 0)
        # 先行圏に残れる時は、逃げ切れない・外枠でないだけで減点しない。
        # 条件に合わない場合も近走好走馬の過度な降格を防ぐ。
        direction = max(signals)
        delta = 2 if direction > 0 else -2 if direction < 0 and i > 3 else 0
        note = ('再現見込み' if delta > 0 else '再現困難' if delta < 0 else '判断保留')
        context = []
        if 2 in keys:
            context.append('今回も外枠' if outer else '今回は内〜中枠')
        if 1 in keys:
            if signals[0] == 0:
                context.append('先手争いが接近')
            else:
                context.append(f'{order[0]}番が先手優勢')
        context.extend([f'想定{i}番手', note])
        out[u] = (delta, f'近{n}走の3着内は{label}のみ（該当{wins}/{tries}、他0/{n-tries}）。' + '・'.join(context))
    return out


def weak(total, power, sc):
    runs = (sc.get('e_recent_starts') or [])[:3]
    return (power is not None and 0 <= power <= 5 and 0 <= total <= 20
            and number(sc.get('common_speed_rank')) >= 6
            and number(sc.get('score_pace')) <= 0 and sc.get('has_no_relative') is False
            and len(runs) == 3 and all(rank >= 6 and pos >= 4 for rank, pos in runs))
