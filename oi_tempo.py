"""大井通常戦の前半600m。過去の通過位置と時計、距離変更、頭数とクラスを併用。"""
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from corner_model import profile

MODEL = Path(__file__).with_name('oi_tempo.json')
DISTANCES = (1200,1400,1600,1800,2000)


def features(horses, distance, title):
    active = {u:h for u,h in horses.items() if not h.get('scratched')}
    if distance not in DISTANCES or len(active)<6:
        return {}
    size = max(map(int,active))
    # 学習データにない騎手別の集計値は推論時も含めない。
    rows = [profile(dict(h, early_rider_rates=(0, 0)),int(u),size,distance,'大井') for u,h in active.items()]
    rows = [f for f in rows if f]
    if len(rows)<max(5,.6*len(active)):
        return {}
    title = unicodedata.normalize('NFKC',title or '').upper()
    cls = re.search(r'([ABC][123]|[23]歳(?!以上))',title)
    label = cls[1] if cls else '他'
    x = {'頭数':len(active),'履歴比':len(rows)/len(active)}
    for key in ['A1','A2','B1','B2','B3','C1','C2','C3','2歳','3歳']:
        x[key] = int(key==label)
    for d in DISTANCES:
        x[str(d)] = int(d==distance)
    for key in ('lead','sit','press','dist','early','tempo','speed','finish','fastest','n','adj','last_lead','last_early'):
        values = sorted((f[key] for f in rows),reverse=True)
        x[key+'_field'] = sum(values)/len(rows)
        x[key+'_front'] = sum(values[:3])/3
    for key in ('lead','speed','press'):
        values = sorted((f[key] for f in rows),reverse=True)
        x[key+'_gap'] = values[0]-values[1]
    x['短縮'] = sum(f['last_dist']<0 for f in rows)/len(rows)
    x['延長'] = sum(f['last_dist']>0 for f in rows)/len(rows)
    x['逃げ経験'] = sum(f['lead']>0 for f in rows)
    return x


@lru_cache(maxsize=1)
def model():
    return json.loads(MODEL.read_text(encoding='utf-8'))


def estimate(x):
    m = model()
    return m['intercept']+sum(x[k]*w for k,w in m['weights'].items())


def predict(horses, distance, title):
    x = features(horses, distance, title)
    if not x or not MODEL.is_file():
        return None
    value = estimate(x)
    if value > .30:
        return 'ハイペース', '近走の序盤時計・先行力とクラスから、同距離の標準より速い前半を想定。'
    if value < -.30:
        return 'スローペース', '近走の序盤時計・先行力とクラスから、同距離の標準より遅い前半を想定。'
    return 'ミドルペース', '近走の序盤時計・先行力とクラスから、同距離の標準に近い前半を想定。'
