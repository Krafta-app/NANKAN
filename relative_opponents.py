"""南関の対戦相手・クラス補正。前日までの完走記録で相対の各組の頭数を維持して再配置。
2023年から集計。2024〜25年の6,322レースで学習した17係数を固定。
同梱状態より後は nar_history と同じローカル月次・日次ファイルのみ利用する。
"""
import csv
import gzip
import io
import json
import math
import re
import zlib
from collections import defaultdict, deque
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from unicodedata import normalize

import nar_history

END = date(2026, 12, 31)
SNAPSHOT = Path(__file__).with_name('relative_opponents_20261231.json.gz')
TIERS = {'S': 50, 'A': 40, 'B': 25, 'C': 15}
COEFFICIENTS = (
    0.25683440601652835,  # last
    0.5840778054128004,  # fraction
    -0.4488417093776742,  # margin
    0.06777512178453914,  # top3
    0.19179945324115494,  # best
    0.3065622959647292,  # trend
    -0.12700949470102046,  # layoff
    -0.008717905842899437,  # total_starts
    -0.12316955595058271,  # starts
    2.100849394822341,  # specialist
    0.4716116230524897,  # matchcourse
    0.4999262614498667,  # rating
    0.10284518755497958,  # strength
    1.3464220873672683,  # next_strength
    -0.1426786387790921,  # beaten
    0.04271576173709935,  # prior_class
    0.4703852019281777,  # currency
)


def level(title):
    codes = set(re.findall('[ABC][123]', normalize('NFKC', title)))
    return next(iter(codes)) if len(codes) == 1 else ''


class Form(NamedTuple):
    day: int
    course: str
    distance: int
    fraction: float
    margin: float
    podium: float
    strength: float
    rivals: tuple
    beaten: tuple
    category: float
    prize: float


def context(name, prize):
    grade = level(name)
    value = {'A1':6,'A2':5,'B1':4,'B2':3,'B3':2,'C1':1,'C2':0,'C3':-1}.get(grade)
    return (float(value or 0), math.log(max(400000, min(10000000, int(prize or 0))) / 1000000))


def mean(values):
    return sum(values)/len(values) if values else 0.


class Rolling:
    def __init__(self):
        self.records = defaultdict(lambda: deque(maxlen=8))
        self.skill = {}
        self.starts = defaultdict(int)

    def rating(self, ident, day):
        value, then = self.skill.get(ident,(0.,day-1))
        assert day > then
        return value * .5 ** ((day-then)/365)

    def profile(self, ident, day, course, distance):
        runs = [r for r in self.records.get(ident, ()) if day-r.day <= 365]
        if not runs:
            return None
        assert all(r.day < day for r in runs)
        age = day - runs[-1].day
        decay = [.5 ** ((day-r.day)/90) for r in runs]
        w = [d*(1.5 if r.course==course else 1.) / (1+abs(distance-r.distance)/300)
             for d,r in zip(decay,runs)]
        def avg(items,weights=w):
            return sum(i*f for i,f in zip(items,weights))/sum(weights)
        def field(others):
            return mean([self.rating(i,day) for i in others])
        fractions = [r.fraction for r in runs]
        short = mean(fractions[-2:])
        reference = avg(fractions,decay)
        same = [r.fraction for r in runs if r.course==course and abs(distance-r.distance)<=200]
        return [fractions[-1],reference,avg([r.margin for r in runs],decay),
                avg([r.podium for r in runs],decay),max(fractions),short-reference,
                math.log(1+age), self.starts[ident], math.log(len(runs)),avg(fractions)-reference,
                (mean(same)-reference)*len(same)/(len(same)+2),
                self.rating(ident,day),avg([r.strength for r in runs]),
                avg([field(r.rivals) for r in runs]),
                avg([field(r.beaten) if r.beaten else r.strength for r in runs]),
                avg([r.category for r in runs]),avg([r.prize for r in runs])]

    def add(self, day, race):
        key, c, distance, (category,prize), h = race
        if len(h)<2:
            return
        best_time = min(t[2] for t in h.values())
        initial = {i:self.rating(i,day) for i,_,_ in h.values()}
        for ident,pos,t in h.values():
            others = tuple(j for j in initial if j!=ident)
            beaten = tuple(j for j,p,_ in h.values() if j!=ident and p>pos)
            tie = sum(j!=ident and p==pos for j,p,_ in h.values())
            fraction = (len(beaten)+.5*tie)/len(others)
            # 全対戦を1走にまとめて更新。頭数の多いレースを過大評価しない。
            expected = mean([1/(1+math.exp(initial[j]-initial[ident])) for j in others])
            self.starts[ident] += 1
            self.skill[ident] = (initial[ident]+1.15*(fraction-expected),day)
            m = min(4., (t-best_time)*1400/distance)
            self.records[ident].append(Form(day,c,distance,fraction,m,float(pos<=3),
                mean([initial[j] for j in others]),others,beaten,category,prize))


def _load():
    model = Rolling()
    with gzip.open(SNAPSHOT, 'rt', encoding='utf-8') as f:
        data = json.load(f)
    ids = [tuple(row[0]) for row in data]
    for ident, (_, value, last, total, records) in zip(ids, data):
        model.skill[ident] = value, last
        model.starts[ident] = total
        for record in records:
            for i in (7, 8):
                record[i] = tuple(ids[j] for j in record[i])
            model.records[ident].append(Form(*record))
    return model


def _rows(location):
    raw = nar_history._load_bytes(location)
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp932')
    reader = csv.reader(io.StringIO(text))
    next(reader, None)
    for row in reader:
        if row and row[0] in nar_history.NANKAN_PLACES:
            yield row


def _cards(start, stop, sources=None):
    """月次の確定分を優先し日次で不足レースを補う。stop 当日以降は含めない。"""
    lo, hi = start.strftime('%Y%m%d'), stop.strftime('%Y%m%d')
    races = {}
    if sources is None:
        sources = nar_history._collect_sources()
    for month, blob in sorted(sources.items()):
        if not month.startswith('daily:') and not lo[:6] <= month <= hi[:6]:
            continue
        local = {}
        for r in _rows(blob.get('racelist')):
            if lo <= r[1] < hi and r[23].isdigit() and int(r[23]):
                k = tuple(r[:3])
                local[k] = (k, r[0], int(r[23]), context(r[5], r[28]), {})
        if not local:
            continue
        for h in _rows(blob.get('horselist')):
            race = local.get(tuple(h[:3]))
            if not race or not h[31].isdigit() or not h[32].isdigit():
                continue
            t, pos = int(h[32]), int(h[31])
            if t and pos:
                race[-1][int(h[5])] = ((h[6].strip(), h[10]), pos, (t//1000)*60+(t%1000)/10)
        for k, race in local.items():
            if len(race[-1]) >= 2:
                races.setdefault(k, race)
    for k in sorted(races, key=lambda key: key[1]):
        d = k[1]
        yield date(int(d[:4]), int(d[4:6]), int(d[6:])).toordinal(), races[k]


@lru_cache(maxsize=1)
def _history(target, fingerprint):
    # 予想日以前の全月が揃う場合に限定。GitHub Actions の取得範囲を超えたら
    # tools/build_relative_opponents.py で次の年末までの状態に更新する。
    if target > END:
        model = _load()
        start = date.fromordinal(END.toordinal()+1)
    else:
        model = Rolling()
        start = date(2023, 1, 1)
    if target > start:
        missing = set(range(start.year * 12 + start.month, target.year * 12 + target.month))
        for day, race in _cards(start, target):
            d = date.fromordinal(day)
            missing.discard(d.year * 12 + d.month)
            model.add(day, race)
        if missing:
            return None, {}
    if not model.skill or target.toordinal() - max(d for _, d in model.skill.values()) > 7:
        return None, {}
    latest = {}
    for ident, (_, d) in model.skill.items():
        if ident[0] not in latest or d > model.skill[latest[ident[0]]][1]:
            latest[ident[0]] = ident
    return model, latest


def _assign(tiers, raw, starts):
    # 比較可能な馬だけで同点平均順位。履歴なしは元の点を使い、相対不明は固定。
    if len(raw) < 2:
        return dict(tiers), {}
    scores = {u: TIERS[g] for u,g in tiers.items() if g in TIERS}
    for u, val in raw.items():
        lower = sum(x < val for x in raw.values())
        ties = sum(x == val for x in raw.values())
        scores[u] = 15. + 35. * (lower + (ties-1)/2) / (len(raw)-1)
    order = sorted(scores, key=lambda u: (-scores[u], -TIERS[tiers[u]], int(u)))
    slots = sorted((tiers[u] for u in order), key=TIERS.get, reverse=True)
    new = dict(tiers)
    info = {}
    for rank, (u, slot) in enumerate(zip(order, slots), 1):
        new[u] = slot
        info[u] = dict(old=tiers[u], new=slot, rank=rank,
                       starts=starts.get(u, 0), score=float(scores[u]))
    return new, info


def rerank(horses_data, tiers, target_date, course, distance):
    """元のティア・入力を変更しない。データ不足・ファイル不良なら従来評価を返す。"""
    try:
        if (course not in nar_history.NANKAN_PLACES or int(distance) <= 0
                or target_date < date(2026, 1, 1)):
            return dict(tiers), {}
        model, latest = _history(target_date, nar_history._scan())
        if not model:
            return dict(tiers), {}
        day = target_date.toordinal()
        raw, starts = {}, {}
        for u, tier in tiers.items():
            if tier not in TIERS:
                continue
            horse = horses_data.get(u) or horses_data.get(int(u)) or {}
            ident = latest.get((horse.get('name') or '').strip())
            if ident:
                x = model.profile(ident, day, course, int(distance))
                if x:
                    raw[u] = sum(a*b for a,b in zip(COEFFICIENTS, x))
                    starts[u] = round(math.exp(x[8]))
        return _assign(tiers, raw, starts)
    except (OSError, EOFError, zlib.error, ValueError, KeyError, IndexError, TypeError, ArithmeticError,
            csv.Error, AttributeError, AssertionError):
        return dict(tiers), {}
