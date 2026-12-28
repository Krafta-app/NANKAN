"""南関の最終評価。レース種別で異なるS・Eの境界を、発走前の材料だけで判定する。"""
import re
import unicodedata

import exchange_race

COURSES = ('浦和', '船橋', '大井', '川崎')
DEBUT = '新馬戦'
EXCHANGE = 'JRA交流戦'
ORDINARY = '通常戦'


def debut_rates(history):
    """出馬表の初出走時勝率（%）。欠損はゼロ勝と区別する。"""
    for r in history or ():
        if not isinstance(r, dict):
            continue
        text = unicodedata.normalize('NFKC', str(r.get('text') or ''))
        match = re.search(r'初出走時勝率\s*騎手\s*(\d+(?:\.\d+)?)\s*%?\s*調教師\s*(\d+(?:\.\d+)?)', text)
        if match:
            rates = tuple(map(float, match.groups()))
            if max(rates) <= 100:
                return rates
    return None


def number(x):
    try:
        return int(x or 0)
    except (ValueError, TypeError):
        return 0


def recent_ranks(horse):
    history = []
    for r in horse.get('hist') or ():
        if not isinstance(r, dict) or re.search('能試|調試|取消|除外|取止', str(r.get('text') or '')):
            continue
        # 欠測や中止を古い好走で置き換えない。
        history.append(number(r.get('rank')))
        if len(history) == 5:
            break
    return history


def new_horse(grade, horse, sc, gap, size, deficit, bottom):
    rates = debut_rates(horse.get('hist'))
    extra = number(sc.get('score_chokyo_top')) + number(sc.get('score_chokyo_best'))
    training = number(sc.get('score_4')) + extra
    if grade == 'S':
        # 多頭数では基本の調教点に加え、調教順位か自己ベストの裏付けも求める。
        if (size >= 5 and gap >= 5 and rates and min(rates) >= 20 and training >= 7
                and (size < 8 or extra >= 2) and number(sc.get('score_condition')) >= 0):
            return 'S', f'初出走勝率 騎手{rates[0]:g}%／調教師{rates[1]:g}%、調教計{training}点、次点と{gap}点差'
        return 'A', '新馬・初出走実績、調教、点差のS基準に届かず'
    if (grade == 'D' and size >= 8 and bottom and deficit >= 15 and rates
            and 0 < min(rates) and max(rates) <= 5 and 0 < training <= 3):
        return 'E', '初出走勝率が双方5%以下、調教低位、総合最下位'
    return grade, ''


def ordinary(grade, sc, gap, size):
    # Eは速度・逃げ型の救済と近3走を使う既存の通常戦基準を引き継ぐ。
    if grade == 'E':
        if sc.get('oi_extended_e'):
            return 'E', '南関近3走とも6着以下・序盤4番手以下、総合20点以下'
        return 'E', '低得点・低騎手P。速度、騎手点、逃げ型の救済に該当せず'
    if grade != 'S':
        return grade, ''
    speed = number(sc.get('common_speed_rank'))
    jockey = number(sc.get('jockey_p_base'))
    last = number(sc.get('ability_last_rank'))
    limits = [(size >= 8, '8頭以上'), (gap >= 10, '次点と10点差以上'),
              (1 <= speed <= 2, '速度2位以内'), (jockey >= 8, '現騎手P8以上'),
              (1 <= last <= 3, '南関前走3着以内')]
    missing = [label for passed, label in limits if not passed]
    if missing:
        return 'A', 'S条件未達　' + '・'.join(missing)
    return 'S', f'速度{speed}位、現騎手P{jockey}、南関前走{last}着、次点と{gap}点差'


def exchange(grade, horse, sc, size, central, count, graded):
    ranks = recent_ranks(horse)
    speed = number(sc.get('common_speed_rank'))
    strong = (len(ranks) == 5 and min(ranks) > 0 and max(ranks[:3]) <= 3
              and 1 in ranks[:3] and sum(x <= 3 for x in ranks) >= 4)
    if (grade in ('S', 'A') and central and size >= 8 and strong
            and number(sc.get('score_condition')) >= 0
            and (1 <= speed <= 2 or number(sc.get('score_4')) >= 15)):
        return 'S', '中央所属、近5走中4回以上3着内、近3走で勝利、速度または調教上位'
    if (not central and graded and size >= 10 and count >= 4 and grade in ('C', 'D')
            and len(ranks) >= 3 and min(ranks[:3]) >= 4 and max(ranks[:3]) >= 6
            and speed >= 4 and number(sc.get('score_pace')) <= 0):
        return 'E', '交流重賞・JRA4頭以上、地方所属、近3走とも4着以下、速度4位以下'
    if grade == 'S':
        return 'A', '交流・近5走の安定性と速度または調教のS基準に届かず'
    return grade, ''


def apply(grades, horses, scores, names, totals, title, debut, *, adaptive=False):
    active = {u: h for u, h in horses.items() if not h.get('scratched')}
    central, local = exchange_race.field(active)
    mixed = bool(central and local)
    kind = EXCHANGE if mixed else DEBUT if debut else ORDINARY
    normalized = unicodedata.normalize('NFKC', title or '').upper()
    graded = bool(re.search(r'JPN|\bG(?:I{1,3}|[123])\b', normalized))
    points = [totals[u] for u in active]
    result = dict(grades)
    if not points:
        return result
    decisions = {}
    for u, h in active.items():
        name = names[u]
        if name not in grades:
            continue
        g = grades[name]
        sc = scores[u]
        gap = totals[u] - max((totals[v] for v in active if v != u), default=totals[u])
        if mixed:
            decisions[u] = exchange(g, h, sc, len(active), u in central, len(central), graded)
        elif debut:
            decisions[u] = new_horse(g, h, sc, gap, len(active),
                                     max(points) - totals[u], totals[u] == min(points))
        else:
            decisions[u] = ordinary(g, sc, gap, len(active))
    candidates = sum(g == 'S' for g, _ in decisions.values())
    for u, (new, why) in decisions.items():
        if mixed and new == 'S' and candidates > 1:
            new, why = 'A', '交流・S候補が複数のためAまで'
        name = names[u]
        result[name] = new
        sc = scores[u]
        sc['grade_kind'] = kind
        sc['boundary_note'] = why
        if new != grades[name]:
            sc.setdefault('grade_reasons', []).append(why)
    if adaptive:
        return rebalance(result, active, scores, names, totals, kind, central)
    return result


def low_candidate(sc, points, size, power):
    """DからEを検討できる条件。既存の速度・騎手・脚質の救済を別途適用する。"""
    starts = (sc.get('e_recent_starts') or [])[:3]
    return (size >= 10 and 0 <= points <= 20 and power is not None and 0 <= power <= 3
            and sc.get('jockey_p_base') is not None and 0 <= number(sc['jockey_p_base']) <= 5
            and number(sc.get('common_speed_rank')) >= 6 and number(sc.get('score_pace')) <= 0
            and len(starts) == 3 and all(rank >= 4 and pos >= 1 for rank, pos in starts))


def adjust_ordinary(grade, sc, points, size, rank, gap):
    """上位は優位の裏付け、下位は巻き返し材料で境界を決める。"""
    speed = number(sc.get('common_speed_rank'))
    rider = number(sc.get('jockey_p_base'))
    last = number(sc.get('ability_last_rank'))
    days = number(sc.get('days_since_start'))
    pace = number(sc.get('score_pace'))
    starts = (sc.get('e_recent_starts') or [])[:3]
    placed = sum(1 <= finish <= 3 for finish, _ in starts)
    front = sum(1 <= pos <= 3 for _, pos in starts)
    if grade in ('S', 'A'):
        # 直接対決等ですでに下がった馬の再昇格は行わない。
        extra = (grade == 'A' and not sc.get('grade_reasons') and size >= 8
                 and points >= 60 and gap >= 10 and speed == 1 and rider >= 8
                 and 1 <= last <= 3 and 1 <= days < 90 and number(sc.get('score_condition')) >= 0)
        if grade == 'S' or extra:
            if days >= 90 and number(sc.get('score_4')) == 0:
                return 'A', '90日以上の休み明けで調教本点の裏付けなし'
            if (len(starts) == 3 and sum(pos == 1 for _, pos in starts) >= 2
                    and placed < 3 and pace >= 4):
                return 'A', '近3走で先頭通過が複数、圏外歴もあり先行加点を割り引き'
            if extra:
                return 'S', f'速度1位、現騎手P{rider}、南関前走{last}着、次点と{gap}点差'
        return grade, ''
    if grade not in ('D', 'E'):
        return grade, ''
    support = []
    if number(sc.get('score_5')) >= 40:
        support.append('相対40点以上')
    if placed or last == 4:
        support.append('近3走に3着内または前走4着')
    if front >= 2:
        support.append('近3走で先行2回以上')
    if grade == 'E' and not support:
        return grade, ''
    # Dに残すかの判定。順位と速度など複数の材料が重なるほどCで再検討する。
    # 欠測した速度・前走を低評価の根拠にしない。同点は同順位。
    signals = [
        (2 * (rank <= 7) + (rank <= 5), '総合上位'),
        ((points > 30) + (points > 40), '総合点'),
        ((speed <= 5) + (1 <= speed <= 3), '速度上位' if speed else '速度未確認'),
        (pace > 0, '展開加点'), (placed > 0, '近走3着内'),
        (last <= 4, '前走4着以内' if last else '前走未確認'),
        ((rider >= 6) + (rider >= 9), '現騎手P'),
    ]
    if sum(value for value, _ in signals) >= 3:
        return 'C', 'C再評価・' + '、'.join(label for value, label in signals if value)
    if grade == 'E':
        return 'D', 'E対象外・' + '、'.join(support)
    return grade, ''


def rebalance(result, active, scores, names, totals, kind, central):
    """混戦時には上位を強制しない。総合点とレース内順位は変更しない。"""
    points = sorted((totals[u] for u in active), reverse=True)
    for u in active:
        name, sc = names[u], scores[u]
        grade = result.get(name)
        if not grade:
            continue
        rank = 1 + sum(v > totals[u] for v in points)
        gap = totals[u] - (points[1] if rank == 1 and len(points) > 1 else points[0])
        new, why = grade, ''
        if kind == ORDINARY:
            new, why = adjust_ordinary(grade, sc, totals[u], len(active), rank, gap)
            if new == 'E' and sc.get('expanded_e'):
                why = '総合20点以下、表示P3以下、速度6位以下、南関近3走すべて4着以下'
        elif kind == EXCHANGE and grade == 'D':
            if u in central or rank <= 7 or any(1 <= r <= 3 for r, _ in sc.get('e_recent_starts') or []):
                new, why = 'C', '交流・中央所属、総合上位または近走好走でD対象外'
        if new != grade or why:
            result[name] = new
            sc['boundary_note'] = why
            if new != grade:
                sc.setdefault('grade_reasons', []).append(why)
    if 'S' in result.values():
        return result
    reason = ''
    if len(points) >= 3 and points[0] - points[2] <= 5:
        reason = '混戦・上位3頭が5点差以内'
    elif kind == ORDINARY and points[0] < 55:
        reason = '最上位が55点未満'
    for u in active:
        name, sc = names[u], scores[u]
        if reason and result.get(name) == 'A':
            result[name] = 'B'
            sc['boundary_note'] = reason
            sc.setdefault('grade_reasons', []).append(reason)
    if 'A' not in result.values():
        for u in active:
            scores[u]['no_anchor'] = reason or '対戦・騎手補正後に上位候補なし'
    return result
