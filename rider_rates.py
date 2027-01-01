"""南関の騎手別に、条件を満たした馬の次走での先頭率と先行率を集計する。"""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
import re

import nar_history as nar


WINDOW = 180
LOOKBACK = 180
PRIOR = 35
MIN_RIDES = 12


def _number(value):
    text = str(value or '').strip()
    return int(text) if text.isdecimal() and len(text) <= 2 else 0


def _position(pas, size):
    # 距離や地点名を問わず保存通過順の先頭を使う。欠測時は後の順位で補わない。
    pos = _number(str(pas or '').split('-')[0])
    return pos if 1 <= pos <= (size or 18) and pos <= 18 else None


def _day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    match = re.fullmatch(r'(\d{2}|\d{4})[./-](\d{1,2})[./-](\d{1,2})', str(value or ''))
    if match:
        year, month, day = map(int, match.groups())
        try:
            return date(2000 + year if year < 100 else year, month, day)
        except ValueError:
            pass
    return None


def _good_escape(pos, rank, pop):
    if pos is None or pos == 1 and (not rank or rank == 2 and not pop):
        return None
    return pos == 1 and (rank == 1 or rank == 2 and pop > 2)


def conditions(rows, day):
    """近3走の逃げ好走と前走の先行を独立に判定。欠測はNoneで保持する。"""
    previous = day = _day(day)
    outcomes = []
    front = None
    for row in rows or ():
        if isinstance(row, dict):
            if re.search('取消|除外|取止|能試|調試|初出走時勝率', str(row.get('text') or '')):
                continue
            when = _day(row.get('date') or row.get('day'))
            pas, size = row.get('pas'), _number(row.get('field_size'))
            rank, pop = _number(row.get('rank')), _number(row.get('pop'))
        elif hasattr(row, 'day'):
            when, pas, size = row.day, row.pas, row.field_size
            rank, pop = row.rank, row.pop
        else:
            outcomes.append(None)
            if len(outcomes) == 3:
                break
            continue
        if when is None or when >= previous:
            # 日付が特定できない、または当日以降の行を過去走にしない。
            outcomes.append(None)
            break
        if (day - when).days > LOOKBACK:
            # 判定窓より古い競走は対象外。窓内の出走自体がなければ不明。
            break
        previous = when
        pos = _position(pas, size)
        if not outcomes:
            front = None if pos is None else pos <= 3
        if pop and not 1 <= pop <= (size or 18):
            pop = None
        outcomes.append(_good_escape(pos, rank, pop))
        if len(outcomes) == 3:
            break
    lead = True if True in outcomes else None if not outcomes or None in outcomes else False
    return lead, front


@lru_cache(maxsize=2)
def _events(history):
    """条件は対象走より前の履歴のみ。各馬の同日の成績は履歴に入れない。"""
    events = []
    for runs in history.by_horse.values():
        for index, row in enumerate(runs):
            if row.place not in nar.NANKAN_PLACES or not row.rank or not row.jockey:
                continue
            pos = _position(row.pas, row.field_size)
            if pos is None:
                continue
            prior = []
            for k in range(index+1, len(runs)):
                previous = runs[k]
                if previous.day >= row.day:
                    continue
                if row.birth and previous.birth and row.birth != previous.birth:
                    break
                if not previous.rank and not previous.pas:
                    continue
                prior.append(previous)
                if len(prior) == 3:
                    break
            lead, front = conditions(prior, row.day)
            if lead or front:
                events.append((row.day, row.jockey, bool(lead), bool(front), pos))
    events.sort()
    return [e[0] for e in events], events


@lru_cache(maxsize=40)
def _summary(history, day):
    days, events = _events(history)
    start = bisect_left(days, day - timedelta(days=WINDOW))
    stop = bisect_left(days, day)
    data = defaultdict(lambda: [0, 0, 0, 0])
    for _, jockey, lead, front, pos in events[start:stop]:
        v = data[jockey]
        if lead:
            v[0] += 1
            v[1] += pos == 1
        if front:
            v[2] += 1
            v[3] += pos <= 3
    totals = [sum(row[i] for row in data.values()) for i in range(4)]
    pool = Counter({k: row[0]+row[2] for k, row in data.items()})
    period = f'{days[start]:%Y.%m.%d}〜{days[stop-1]:%Y.%m.%d}' if start < stop else '記録なし'
    return dict(data), pool, totals, period


def _metric(hit, n, hits, total, active):
    mean = hits/total if total else None
    rate = hit/n if n else None
    delta = (hit - n*mean)/(n+PRIOR) if active and n >= MIN_RIDES and total else 0.
    return dict(hit=hit, n=n, rate=rate, mean=mean, active=active, delta=delta)


def for_horse(horse, day, history=None):
    """rate・mean・deltaは0〜1単位。該当しない馬のdeltaは0。"""
    day = _day(day)
    if history is None:
        history = nar.get_history()
    data, pool, total, period = _summary(history, day)
    key = nar._resolve_short_name(horse.get('jockey') or '', pool)
    counts = data.get(key, (0, 0, 0, 0))
    lead, front = conditions(horse.get('hist'), day)
    return dict(lead=_metric(counts[1], counts[0], total[1], total[0], lead),
                front=_metric(counts[3], counts[2], total[3], total[2], front),
                period=period)


def text(name, rates):
    def pct(value):
        return f'{value:.1%}' if value is not None else '—'

    def line(label, item):
        state = {True: '該当', False: '対象外', None: '不明'}[item['active']]
        return (f"{label} {pct(item['rate'])}（{item['hit']}/{item['n']}走） "
                f"平均{pct(item['mean'])} {state}")

    return '｜'.join([f"先行傾向　{name or '騎手未定'}", line('逃げ', rates['lead']),
                     line('先行', rates['front']), rates['period']])


def attach(horses, day, history=None):
    if history is None:
        history = nar.get_history()
    for horse in horses.values():
        rates = for_horse(horse, day, history)
        horse['rider_rates'] = rates
        horse['rider_trend'] = text(horse.get('jockey'), rates)
