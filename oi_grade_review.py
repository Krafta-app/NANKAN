"""大井通常戦のA判定と速度首位の再評価。得点とS・D・Eの判定は維持する。"""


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
