"""南関の中央・地方混合戦用。馬番・オッズ・当日の結果は採点に使わない。"""
import re
import unicodedata
from datetime import date, datetime


def is_central(horse):
    # 出馬表の現所属を優先。騎手所属・過去所属・調教場所は使わない。
    horse = horse or {}
    stable = unicodedata.normalize("NFKC", str(horse.get("trainer_affiliation") or "")).strip(" ()")
    if stable in {"JRA", "中央", "栗東", "美浦"}:
        return True
    if stable in {"北海道", "岩手", "船橋", "浦和", "川崎", "大井", "愛知", "金沢",
                  "笠松", "兵庫", "高知", "佐賀", "門別", "名古屋", "園田"}:
        return False
    return bool(re.match(r'^\s*\[\s*J\s*\]', unicodedata.normalize("NFKC", str(horse.get("name") or ""))))


def field(horses):
    active = {u: h for u, h in (horses or {}).items() if h and
              h.get("name") not in (None, "", "不明") and not h.get("scratched")}
    central = {u for u, h in active.items() if is_central(h)}
    return central, set(active) - central


def mixed(horses):
    central, local = field(horses)
    return bool(central and local)


# 1Fの特に速い時計・速い時計、全体の裏付けに使う3F。秒、暫定基準。
# 12/15までの保存時計の速い側を参照。門別は本数が少ないため別途検証。
LIMITS = {
    "栗坂": (12.0, 12.2, 39.5), "美坂": (12.1, 12.2, 39.5),
    "栗CW": (11.4, 11.6, 38.5), "美W": (11.3, 11.6, 38.5),
    "門別坂": (11.8, 12.1, 36.5), "門別内": (11.7, 12.0, 37.0),
}
COURSE = re.compile(r"(栗(?:東)?(?:坂路?|CW)|美(?:浦)?(?:坂路?|W)|門別(?:坂路?|内))(?=\s|$)")


def course_key(text):
    match = COURSE.fullmatch(unicodedata.normalize("NFKC", text))
    return match[1].replace("東", "").replace("浦", "").replace("坂路", "坂") if match else ""


def workout(text, as_of=None):
    """直近14日・今走分の一番良い1本。時計のない併せコメントを除外。"""
    day = as_of.date() if isinstance(as_of, datetime) else as_of
    best = {}
    best_key = (0, date.min)
    for raw in (text or "").splitlines():
        line = unicodedata.normalize("NFKC", raw).split(" / ", 1)[0].strip()
        m = re.match(r"今走調教:\s*(\d{1,2})/(\d{1,2})\s+", line)
        if not m:
            continue
        course = COURSE.match(line, m.end())
        if not course:
            continue
        month, dom = map(int, m.groups())
        try:
            when = date(day.year - (month > day.month) if day else 2000, month, dom)
        except ValueError:
            continue
        if day and not 0 < (day - when).days <= 14:
            continue
        key = course_key(course[1])
        # 坂路の末尾は3F,2F,1F。ウッドは3F,1F。相手馬の時計は拾わない。
        times = [float(x) for x in re.findall(r"(?<![\d.])(\d{2}\.\d)(?![\d.])", line[course.end():])]
        if not times or not 10 <= times[-1] <= 14:
            continue
        last = times[-1]
        two = times[-2] if len(times) >= 2 and 20 <= times[-2] <= 30 else None
        three = next((v for v in reversed(times[:-1]) if 32 <= v <= 45), None)
        fast, good, whole = LIMITS[key]
        adjusted = round(last + (0.2 if "一杯" in line else 0.1 if "強め" in line else 0), 1)
        points = 4 if adjusted <= fast else 2 if adjusted <= good else 0
        if not points:
            continue
        accel = two is not None and round(two - 2 * last, 1) >= 0.2
        points += int(accel) + int(three is not None and three <= whole)
        if (points, when) > best_key:
            best_key = (points, when)
            label = f"{month}/{dom} {key} 終い{last:.1f}秒" + (" 加速" if accel else "")
            best = dict(points=points, label=label)
    return best


def dirt_form(history, day, parse_date):
    """直近3走のダートの着順を頭数で補正。少数実績は中立1走分でならす。"""
    if isinstance(day, datetime):
        day = day.date()
    values = []
    for run in history or []:
        if run.get("from_csv") or run.get("surface") not in ("ダ", "ダート"):
            continue
        when = parse_date(str(run.get("date") or "")).date()
        if when == date.min or (day and when >= day):
            continue
        rank, size = run.get("rank"), run.get("field_size")
        if not str(rank).isdigit() or not str(size).isdigit():
            continue
        rank, size = int(rank), int(size)
        if size > 1 and 1 <= rank <= size:
            values.append((when, (size - rank) / (size - 1)))
    runs = sorted(values, reverse=True)[:3]
    return (0.5 + sum(v for _, v in runs)) / (1 + len(runs))


def ability(sc):
    # 共通指数には既に所属補正が入る。欠測は各枠の中間点。
    index = sc.get("common_speed_index")
    speed = 20 if index is None else max(0, min(40, float(index) - 65))
    relative = 5 if sc.get("has_no_relative") else min(10, max(0, sc.get("score_5", 0) / 5))
    parts = {"共通速度": speed, "ダ近走": 15 * sc["exchange_form"], "相対": relative}
    sc["score_ability"] = round(sum(parts.values()))
    sc["ability_parts"] = {k: round(v, 1) for k, v in parts.items()}


def extra(sc):
    # 同じ調教時計の順位・自己ベスト加点とは重ねない。
    return max(0, sc.get("exchange_workout", {}).get("points", 0)
               - int(sc.get("score_chokyo_top") or 0) - int(sc.get("score_chokyo_best") or 0))
