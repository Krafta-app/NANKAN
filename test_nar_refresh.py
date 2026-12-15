import io
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import keiba_bot as kb
import nar_history as nh
import nar_refresh as sync


def archive(period, days):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        prefix = "競馬場,競走年月日,レース番号,"
        z.writestr(period + "_racelist.csv", prefix + "距離\n" +
                   "".join(f"川崎,{d},1,1400\n" for d, rank in days))
        z.writestr(period + "_horselist.csv", prefix + "馬番,馬名,着順,タイム\n" +
                   "".join(f"川崎,{d},1,1,テスト,{rank},1250\n" for d, rank in days))
    return stream.getvalue()


class RefreshTest(unittest.TestCase):
    def test_daily_merge(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "daily").mkdir()
            (root / "202612_race.zip").write_bytes(archive("202612", [(20261201, 2), (20261202, "")]))
            for day in (20261202, 20261203):
                (root / "daily" / f"{day}_race.zip").write_bytes(archive(str(day), [(day, 1)]))
            with patch.object(nh, "_candidate_sources", return_value=[root]):
                hist = nh._build(nh._collect_sources())
            self.assertEqual([r.rank for r in hist.horse_runs("テスト")], [1, 1, 2])

    @patch("nar_refresh.time.sleep")
    def test_sync_and_failure(self, sleep):
        now = datetime(2026, 12, 15, tzinfo=sync.JST)
        def response(req, **kwargs):
            return io.BytesIO(archive("202612", [(20261201, 1)]))
        with TemporaryDirectory() as tmp, patch.object(nh, "_candidate_sources", return_value=[Path(tmp)]):
            with patch("urllib.request.urlopen", side_effect=response) as fetch:
                sync.refresh(Path(tmp), now)
                self.assertEqual(fetch.call_count, 14)
                # テスト用ZIPの更新日を、固定した開催日にそろえる。
                import os
                for archive_path in Path(tmp).rglob("*.zip"):
                    os.utime(archive_path, (now.timestamp(), now.timestamp()))
                sync.refresh(Path(tmp), now)
                self.assertEqual(fetch.call_count, 14)
            with patch("urllib.request.urlopen", return_value=io.BytesIO(b"invalid")), patch.object(sync, "_due", return_value=True):
                msg = sync.refresh(Path(tmp), now)
                self.assertIn("取得失敗", msg)
                self.assertIn("2026-12-01", msg)
            with patch("urllib.request.urlopen") as fetch:
                sync.refresh(Path(tmp), now)
                fetch.assert_not_called()
        nh._scan(force=True)
