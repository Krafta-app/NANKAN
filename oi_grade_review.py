"""大井通常戦の評価補正。点数とS・Eは維持する。"""


def workout(sc):
    return sum(int(sc.get(k) or 0) for k in ('score_4', 'score_chokyo_top', 'score_chokyo_best'))


def review(grades, horses, scores, names, totals, *, screening='narrow', speed_review=True):
    active = [u for u, h in horses.items() if not h.get('scratched') and names[u] in grades]
    if len(active) < 2:
        return dict(grades)
    result = dict(grades)
    net = {u: totals[u] - workout(scores[u]) for u in active}
    top = max(net.values())
    changed = False
    for u in active:
        name, sc = names[u], scores[u]
        grade = grades[name]
        speed = int(sc.get('common_speed_rank') or 0)
        reason = ''
        if grade == 'A' and screening:
            if screening == 'work':
                if workout(sc) > 0 and 4 * workout(sc) >= totals[u] and net[u] < top and not 1 <= speed <= 2:
                    reason = '調教が総合点の25%以上、調教を除くと首位外で速度上位の裏付けなし'
            elif screening == 'narrow':
                if speed != 1 and not (1 <= speed <= 5 and net[u] == top):
                    reason = ('速度順位を確認できないためAを見送り' if speed == 0 else
                              f'速度{speed}位、調教を除くと首位から{top - net[u]}点差でAを見送り')
            elif screening in ('strict', 'moderate'):
                margin = 0 if screening == 'strict' else 5
                if speed > 5:
                    reason = f'速度{speed}位でAを見送り'
                elif not 1 <= speed <= 2 and top - net[u] > margin:
                    reason = f'調教を除くと首位から{top - net[u]}点差、速度2位以内の裏付けなし'
            else:
                raise ValueError(screening)
        elif grade == 'C' and speed_review and speed == 1:
            if not {'直接対決', '前走騎手が他馬に騎乗'}.intersection(sc.get('grade_reasons') or []):
                reason = '速度指数1位のためCからBに再評価'
        if reason:
            result[name] = 'B'
            sc['boundary_note'] = reason
            sc.setdefault('grade_reasons', []).append(reason)
            changed = True
    if changed and not any(result[names[u]] in ('S', 'A') for u in active):
        for u in active:
            scores[u].setdefault('no_anchor', '調教を除いた得点と速度順位からAを見送り')
    return result


def review_positions(grades, before_losses, horses, scores, names, totals):
    """大井の通常戦のみ。直接対戦や連敗で降格した馬は再昇格させない。"""
    active = [u for u,h in horses.items() if not h.get('scratched') and names[u] in grades]
    if len(active) < 2:
        return grades
    best = max(totals[u] for u in active)
    result = dict(grades)
    for u in active:
        name, sc = names[u], scores[u]
        old = grades[name]
        if old not in ('A','C','D') or before_losses[name] != old:
            continue
        rank = int(horses[u].get('oi_front_rank') or 0)
        speed = int(sc.get('common_speed_rank') or 0)
        p = int(sc['jockey_p_base']) if sc.get('jockey_p_base') not in (None, '') else None
        points = totals[u]
        if old == 'A' and best - points >= 5 and (rank > 3 or (p is not None and p <= 6)):
            new = 'B'
            reason = f'首位と{best-points}点差、' + (f'想定{rank}番手' if rank>3 else f'騎手P{p}')
        elif {'直接対決','前走騎手が他馬に騎乗'}.intersection(sc.get('grade_reasons') or ()):
            continue
        elif old == 'C' and 1 <= rank <= 3 and 1 <= speed <= 3:
            new, reason = 'B', f'想定{rank}番手・速度{speed}位'
        elif old == 'D' and points >= 35 and ((p or 0) >= 6 or int(sc.get('score_5') or 0) >= 40):
            new, reason = 'C', '総合35点以上、騎手P6以上または相対40点以上'
        elif old == 'D' and points >= 30 and 1 <= speed <= 5:
            new, reason = 'C', f'総合30点以上・速度{speed}位'
        else:
            continue
        result[name] = new
        sc['boundary_note'] = f'{old}→{new}　{reason}'
        sc.setdefault('grade_reasons', []).append(reason)
    if any(grades[names[u]]=='A' for u in active) and not any(result[names[u]] in ('S','A') for u in active):
        for u in active:
            scores[u]['no_anchor'] = '首位との点差と先行見込み・騎手評価からAを見送り'
    return result
