"""利用可能な調教記録だけを馬IDと開催で照合。外部通信は行わない。"""
import csv
import io
import exchange_race
import re
from datetime import datetime

VENUES = {"大井":"10", "川崎":"11", "船橋":"12", "浦和":"13"}
HEADER = "開催日,競馬場,R,馬ID,馬名,調教日,コース,追い方,3F,1F,単走併せ"
HORSE_NAME = re.compile(r"(?:[\[［][\w]{1,3}[\]］])?[\wー・ ]+")
COURSES = ("川崎", "大井", "船橋", "浦和", "小林坂", "小林", "園田", "CW", *exchange_race.LIMITS)


def parse_csv(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp932")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames != HEADER.split(","):
        raise ValueError("列名・列順をテンプレートと合わせてください")
    result = {}
    for n, row in enumerate(reader, 2):
        try:
            race, venue, num, uid, name, day, course, load, three, one, partner = (
                row[k].strip() for k in reader.fieldnames)
            if not any((day, course, load, three, one, partner)):
                continue
            race = datetime.strptime(race, "%Y%m%d").date()
            day = datetime.strptime(day, "%Y%m%d").date()
            if not (0 <= (race-day).days <= 180 and 1 <= int(num) <= 12
                    and re.fullmatch(r"[0-9]+", uid) and HORSE_NAME.fullmatch(name)):
                raise ValueError("日付、R、馬ID、馬名を確認してください")
            course = exchange_race.course_key(course) or course
            if course not in COURSES and course not in [c+"本馬場" for c in list(VENUES)]:
                raise ValueError("コース名を確認してください")
            if load not in ("馬なり", "強め", "一杯", ""):
                raise ValueError("追い方は馬なり・強め・一杯・空欄")
            if partner not in ("単走", "併せ", "併せ先着", "併せ同入", "併せ遅れ", ""):
                raise ValueError("単走・併せ・併せ先着・併せ同入・併せ遅れ・空欄")
            clocks = []
            for raw, lo, hi in ((three,33,41),(one,9.5,13.9)):
                if raw:
                    if not re.fullmatch(r"\d+(?:\.\d)?", raw) or not lo <= float(raw) <= hi:
                        raise ValueError(f"対応する時計は{lo}〜{hi}秒、小数1桁まで")
                    clocks.append(f"{float(raw):.1f}")
            if not clocks:
                raise ValueError("時計が必要です")
            key = f"{race:%Y%m%d}_{VENUES[venue]}_{int(num)}"
            line = f"今走調教：{day:%m/%d} {course} {load} {' '.join(clocks)}（{day.year}年）"
            if partner != "単走":
                line += " / " + (partner or "不明")
            item = dict(uma_id=uid, horse_name=name, race_key=key, line_text=line,
                        train_date=day.strftime("%m/%d"), course=course.replace("本馬場",""),
                        is_main=course.endswith("本馬場"), load_type=load, awase=partner.startswith("併せ"),
                        time_3f=float(three) if three else None, time_1f=float(one) if one else None)
            if (uid, line) in result and result[uid, line]["race_key"] != key:
                raise ValueError("同一の調教が異なるレースに指定されています")
            result[uid, line] = item
        except (ValueError, KeyError, AttributeError) as exc:
            raise ValueError(f"{n}行目の入力エラー {exc}") from exc
    if not result:
        raise ValueError("データ行がありません")
    return list(result.values())


def for_race(horses, key, histories, training_day):
    current = {}
    for number, horse in horses.items():
        groups = {}
        for row in histories.get(horse.get("uma_id"), []):
            if row.get("horse_name") and horse.get("name") and row["horse_name"] != horse["name"]:
                continue
            other = row.get("race_key") or ""
            if other != key and other[:8] >= key[:8]:
                continue
            try:
                race, day = training_day(row)
                if (race-day).days > 180 or not row["line_text"].startswith("今走調教："):
                    continue
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            groups.setdefault(other, []).append((day, row["line_text"]))
        if key not in groups:
            continue
        lines = []
        previous = max((k for k in groups if k != key), default=None)
        # 前走が判明する場合だけ「前走」とする。履歴の抜けを取り違えない。
        last = (horse.get("hist") or [{}])[0]
        match = re.search(r"/(?:result|syousai)/(\d{8})", last.get("url") or "")
        if previous and match and previous[:8] == match.group(1):
            lines.extend(s.replace("今走調教：","前走調教：",1) for _,s in sorted(groups[previous]))
        lines.extend(s for _,s in sorted(groups[key]))
        current[number] = "\n".join(lines)
    return current


def template(races):
    import json
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(HEADER.split(","))
    for race in races:
        horses = json.loads(race.get("uma_ids_json") or "{}") or {}
        for name, uid in horses.items():
            if uid and HORSE_NAME.fullmatch(name):
                writer.writerow([race["date"], race["place_name"], race["race_num"],
                                 uid, name] + [""]*6)
    return buf.getvalue().encode("utf-8-sig")
