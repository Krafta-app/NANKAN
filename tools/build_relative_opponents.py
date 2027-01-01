"""南関4場の対戦補正の初期状態をローカルのNAR月次ZIPから作成する。

python tools/build_relative_opponents.py --archive-dir DIR [--last-month 202612_race.zip]
DIR は 202301_race.zip から 202612_race.zip の各月の確定ファイルを含む。
12月の確定分が別の場所にある場合だけ --last-month で指定する。
過去に合計何走あったか、対戦後の強さ、直近365日最大8走の明細を保存。
"""
import argparse
import gzip
import json
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import relative_opponents as model


def months(directory, last_month):
    for year in range(2023, model.END.year + 1):
        for month in range(1, 13):
            start = date(year, month, 1)
            if start > model.END:
                break
            stop = (start + timedelta(days=32)).replace(day=1)
            key = start.strftime('%Y%m')
            path = directory / (key + '_race.zip')
            if last_month and stop > model.END:
                path = last_month
            sources = {}
            with zipfile.ZipFile(path) as archive:
                for kind in ('racelist', 'horselist'):
                    member, = [m for m in archive.namelist() if m.lower().endswith('_' + kind + '.csv')]
                    sources[kind] = (path, member)
            races = list(model._cards(start, stop, {key: sources}))
            if not races:
                raise ValueError(f'{key} に南関の確定成績がありません')
            yield from races


def encode(state):
    index = {k: i for i, k in enumerate(state.skill)}
    data = []
    for k, (value, day) in state.skill.items():
        recent = []
        for r in state.records[k]:
            if model.END.toordinal() - r.day < 365:
                recent.append((*r[:7], [index[t] for t in r.rivals], [index[t] for t in r.beaten],
                               r.category, r.prize))
        data.append((k, value, day, state.starts[k], recent))
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return gzip.compress(raw, compresslevel=5, mtime=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive-dir', type=Path, required=True)
    parser.add_argument('--last-month', type=Path)
    parser.add_argument('--out', type=Path, default=model.SNAPSHOT)
    args = parser.parse_args()
    state = model.Rolling()
    for day, race in months(args.archive_dir, args.last_month):
        state.add(day, race)
    if max(d for _, d in state.skill.values()) != model.END.toordinal():
        raise ValueError('最終月に大晦日までの確定データが必要です')
    args.out.write_bytes(encode(state))
    print(f'{len(state.skill):,}頭・延べ{sum(state.starts.values()):,}走を保存しました')


if __name__ == '__main__':
    main()
