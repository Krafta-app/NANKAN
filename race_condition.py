import re
def signals(comment,days,training,improvement):
    """談話の印・仕上がりと調教を別々に判定。相手強化は状態不安に含めない。"""
    t = (comment or '').strip()
    long = days is not None and days >= 60
    strong = t.startswith('◎')
    cautious = t.startswith('△')
    ready = bool(re.search(r'仕上がり[^。、]{0,4}(上々|良好|万全|いい|良い)|乗り込み.{0,4}(十分|足りている)|初戦から(楽しみ|動け|期待)|態勢.{0,3}整|ここ(を|が)?目標|絶好調|万全の(態勢|仕上がり)',t))
    needs_run = bool(re.search(r'(一度|１度|1度|ひとつ|一回|１回).{0,3}使ってから|叩いてから|叩いてこそ|使いつつになりそう|一叩き(して|が必要)',t))
    concern = bool(re.search(r'仕上がり.{0,3}(途上|案外|ひと息)|重め残り|まだ.{0,4}(重い|重そう|完調ではない|本調子にない)|良化途上|本調子.{0,4}(ひと息|遠い|ない)|太め残り',t))
    good = training >= 15 or improvement >= 2
    return long, strong, cautious, ready, needs_run, concern, good


def adjustment(features, improvement, second, recovery, policy):
    """従来の盛返・叩２（計５点上限）からの変更幅を返す。"""
    plus, minus, use_rest, use_words, second_rule = policy
    long, strong, cautious, ready, needs_run, concern, good = features
    points = plus * strong - minus * cautious
    notes = []
    if strong and plus:
        notes.append('談話◎')
    if cautious and minus:
        notes.append('談話△')
    if use_rest and long:
        if cautious:
            points -= 2
            notes.append('休明け慎重')
        elif good and (strong or ready) and not (needs_run or concern):
            points += 3 if strong else 1
            notes.append('休明け調教良好')
    if use_words:
        if needs_run or concern:
            points -= 4 if needs_run else 3
            notes.append('叩き良化待ち' if needs_run else '仕上がり不安')
        elif ready:
            points += 2
            notes.append('仕上がり良好')
    if second and second_rule:
        supported = improvement > 0 and (ready or strong) and not (needs_run or concern)
        credit = 2 if second_rule == 1 else (3 if supported else 0)
        points += min(5, recovery + credit) - 5
        notes.append(f'叩２を+{credit}で再評価')
    return max(-5, min(5, points)), '／'.join(notes)


# ◎単体、△、休養と調教の組合せ、談話本文、叩２方式（1＝２点）
POLICY = (0, 5, 1, 1, 1)


def apply_condition(scores, horses, comments, target, parse_date):
    for u, score in scores.items():
        horse = horses.get(u) or horses.get(str(u)) or {}
        dates = []
        for past in horse.get('hist') or []:
            if not isinstance(past, dict) or re.search('能試|調試|取消|除外|取止', str(past.get('text') or '')):
                continue
            value = past.get('date')
            run = parse_date(value) if isinstance(value, str) else value
            if hasattr(run, 'date') and run.year > 1900 and run.date() < target.date():
                dates.append(run.date())
        days = (target.date() - max(dates)).days if dates else None
        improvement = score.get('score_chokyo_prev') or 0
        features = signals(comments.get(str(u), comments.get(u, '')), days,
                            score.get('score_4') or 0, improvement)
        points, note = adjustment(features, improvement, score.get('tataki_second'),
                                  score.get('recovery_only', 0), POLICY)
        score['score_condition'] = points
        score['condition_note'] = note
        score['days_since_start'] = days
