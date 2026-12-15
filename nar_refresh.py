"""予想の前にNAR公式の馬別成績を同期する。日付はすべて日本時間。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import threading
import time
from urllib.error import HTTPError

import nar_history
from tools import update_nar_speed_reference as source

JST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent / "cache" / "nar_speed_csv"
_LOCK = threading.Lock()


def _due(path, now, period):
    if not source._zip_has_race_files(path):
        return True
    saved = datetime.fromtimestamp(path.stat().st_mtime, JST)
    if len(period) == 8:
        return saved.date() != now.date()
    # 月末に取得した途中版は翌月に一度確定版で置き換える。
    if period < now.strftime("%Y%m"):
        return saved.strftime("%Y%m") <= period
    return saved.date() != now.date()


def refresh(root=ROOT, now=None):
    now = now or datetime.now(JST)
    today = now.date()
    months = list(source.iter_months(source.rolling_window_start(today, 1), today))
    jobs = [("daily", today.strftime("%Y%m%d"), source.daily_url())]
    jobs.extend(("monthly", f"{y:04}{m:02}", source.monthly_url(y, m))
                for y, m in reversed(months))
    changed, errors = 0, []
    with _LOCK:
        root.mkdir(parents=True, exist_ok=True)
        cooldown = root / ".retry-after"
        if cooldown.exists() and now.timestamp() < float(cooldown.read_text() or 0):
            jobs = []
            errors.append("前回の取得失敗により再試行を保留中")
        attempted = False
        for folder, period, url in jobs:
            path = root / folder / (period + "_race.zip")
            if not _due(path, now, period):
                continue
            try:
                if attempted:
                    time.sleep(2)
                attempted = True
                source.download_archive(url, path, refresh=True)
                changed += 1
            except Exception as exc:
                errors.append(f"{period}: {exc}")
                blocked = isinstance(exc, HTTPError) and exc.code in (401, 403, 429)
                delay = 3600
                if blocked:
                    retry = (exc.headers or {}).get("Retry-After", "")
                    delay = max(86400, int(retry) if retry.isdigit() else 0)
                cooldown.write_text(str(now.timestamp() + delay))
                if blocked or len(errors) >= 2:
                    break
        hist = nar_history.get_history(force=bool(changed))
        latest = max((r.day for r in hist.runs if r.rank), default=None)
        status = f"NAR成績CSV {changed}件更新 / 最終着順データ {latest or 'なし'}"
        if errors:
            status += " ⚠ 取得失敗・保存済みデータを使用 " + "、".join(errors)
        if not latest or (today - latest).days > 5:
            status += " ⚠ 南関の直近成績が不足しています"
        return status


if __name__ == "__main__":
    print(refresh())
