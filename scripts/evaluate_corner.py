"""NAR_CSV_DIRS に南関の月次・日次競走成績 ZIP を置いて実行。学習のみ CatBoost が必要。"""
from collections import Counter, defaultdict, deque
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import keiba_bot as kb
import pace_intent as pi
import nar_history as nh

START = date(2023, 7, 1)
TEST = date(2026, 7, 1)
RECENT = date(2026, 12, 14)
COURSES = ('川崎', '浦和', '大井')


def opening_laps(history):
    return {k: (r.opening, d + 200 if d < 150 else d)
            for k, r in history.races.items() if r.opening
            for d in [r.dist % 200 or 200]}


def races():
    """日ごとに騎手集計を確定し、当日の着順・人気・通過順は特徴量から隔離。"""
    history = nh.get_history(since=date(2023, 1, 1))
    by_day = defaultdict(list)
    for key in history.races:
        by_day[key[1]].append(key)
    rides = deque()
    table = defaultdict(lambda: [[0, 0, 0], [0, 0, 0]])
    totals = [[0, 0, 0], [0, 0, 0]]

    def count(record, sign):
        _, name, cat, pos = record
        for v in (table[name][cat], totals[cat]):
            v[0] += sign
            v[1] += sign * (pos == 1)
            v[2] += sign * (pos >= 4)

    for day in sorted(by_day):
        while rides and rides[0][0] < day - timedelta(days=180):
            count(rides.popleft(), -1)
        today = []
        for key in sorted(by_day[day]):
            race = history.races[key]
            horses, actual = {}, {}
            for row in history.race_entries(*key):
                pos = pi.first(row.pas)
                past = history.horse_runs(row.horse, before=day)
                last = pi.first(past[0].pas) if past else 0
                if last and pos and row.jockey:
                    today.append((day, row.jockey, int(last <= 2), pos))
                if day < START or (not pos and not row.rank):
                    continue
                num = str(row.umaban)
                if pos:
                    actual[num] = pos
                runs = [dict(url=x.race_key, place=x.place, dist=x.dist, rank=x.rank,
                             pop=x.pop, weight=x.carried, field_size=x.field_size,
                             gate_no=x.umaban, pas=x.pas, jockey=x.jockey,
                             total_time=x.time_sec, last600=x.agari,
                             opening=history.races[x.race_key].opening)
                        for x in [r for r in past if r.rank is not None][:5]]
                horses[num] = dict(name=row.horse, hist=runs, jockey=row.jockey, weight=row.carried)
            if (len(actual) < 6 or len(actual) != len(horses) or 1 not in actual.values()
                    or kb.is_debut_race(race.race_name + race.condition)):
                continue
            with patch.object(pi, 'profiles', lambda _: (table, totals)):
                pi.apply_rider_profiles(horses, day)
            yield key, race.dist, horses, actual
        for record in today:
            rides.append(record)
            count(record, 1)


def targets(actual):
    counts = Counter(actual.values())
    return {u: (int(p == 1), max(0, min(1, (6 - p) / counts[p]))) for u, p in actual.items()}


def train(samples, path):
    import tempfile
    import numpy as np
    from catboost import CatBoostClassifier
    from corner_model import features
    x, y, keys, count = [], [], None, 0
    for (course, day, _), distance, horses, actual in samples:
        if day >= TEST:
            break
        field = features(horses, distance, course)
        if len(field) < 5:
            continue
        count += 1
        scores = targets(actual)
        for u, row in field.items():
            keys = keys or list(row)
            x.append([row[k] for k in keys])
            y.append((*scores[u], int(2 <= actual[u] <= 3)))
    x = np.asarray(x, dtype='float32')
    print(count, len(x), flush=True)
    output = dict(start=START.isoformat(), before=TEST.isoformat(), races=count, runners=len(x),
                  features=keys, models={})
    for i, name in enumerate(('lead', 'five', 'sit')):
        model = CatBoostClassifier(loss_function='CrossEntropy', depth=5, iterations=210,
                                   learning_rate=.09, l2_leaf_reg=5, random_seed=125,
                                   verbose=False, allow_writing_files=False, thread_count=5)
        model.fit(x, np.asarray(y)[:, i])
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'model.json'
            model.save_model(str(file), format='json')
            data = json.loads(file.read_text())
        trees = []
        for tree in data['oblivious_trees']:
            splits = [[s['float_feature_index'], s['border']] for s in tree['splits']]
            trees.append([splits, [round(v, 8) for v in tree['leaf_values']]])
        assert data['scale_and_bias'] == [1, [0]]
        output['models'][name] = trees
        from corner_model import raw_score
        np.testing.assert_allclose([raw_score(row, trees) for row in x[:200]],
                                   model.predict(x[:200], prediction_type='RawFormulaVal'), atol=2e-6)
        print(name, sorted(zip(model.feature_importances_, keys), reverse=True)[:10], flush=True)
    path.write_text(json.dumps(output, separators=(',', ':')) + '\n', encoding='utf8')


def compare(samples, opening):
    import corner_model
    stats = defaultdict(Counter)
    capture = []
    previous = kb._corner_order_from_history
    original = corner_model.project

    def baseline(*args):
        order = previous(*args)
        capture.extend(p['umaban'] for p in order)
        return order

    def predict(*args, **kwargs):
        proposed.update(original(*args, **kwargs))
        return proposed

    with patch.object(kb, 'fetch_past_race_1f_times', lambda url, **_: opening.get(url)), \
            patch.object(kb, '_corner_order_from_history', baseline), \
            patch.object(corner_model, 'project', predict):
        for key, dist, horses, actual in samples:
            course, day, _ = key
            if day < TEST or day >= RECENT or course not in COURSES:
                continue
            capture.clear()
            proposed = {}
            text, _, _ = kb.predict_pace_python(horses, {}, f'{course}{dist}m')
            if '◆前5頭' not in text:
                continue
            y = targets(actual)
            for period in ['7/1〜12/13', '7〜9' if day.month < 10 else '10〜12/13']:
                for track in ['合計', course]:
                    row = stats[period, track]
                    row['n'] += 1
                    solo = list(actual.values()).count(1) == 1
                    row['solo'] += solo
                    for label, order in [('old', capture), ('new', list(proposed))]:
                        row[label] += y[order[0]][0]
                        row[label+'_solo'] += solo * y[order[0]][0]
                        row[label+'_5'] += sum(y[u][1] for u in order[:5])
    for key, row in sorted(stats.items()):
        print(*key, row['n'], row['old'], row['new'], row['solo'], row['old_solo'],
              row['new_solo'], *(round(row[k]/row['n'], 4) for k in ('old_5', 'new_5')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--train', type=Path, help='学習したJSONの出力先')
    args = parser.parse_args()
    if args.train:
        train(races(), args.train)
    else:
        compare(races(), opening_laps(nh.get_history(since=date(2023, 1, 1))))
