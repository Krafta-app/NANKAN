"""南関4場の選別案。学習器の推論は標準ライブラリのみ。着順・時計は前日まで。"""
import nankan_review
import gzip
import json
import os
import re
import statistics
import struct
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

def enabled():
    return os.getenv('NANKAN_TACTICS','1').lower() not in ('0','false')

@lru_cache(maxsize=1)
def weights():
    with gzip.open(Path(__file__).with_name('nankan_tactics.json.gz'),'rt',encoding='utf-8') as fp:
        return json.load(fp)

def infer(kind, values, models=None):
    (scale,bias),trees=(models or weights())[kind]
    # CatBoost uses single-precision features and double-precision leaf values.
    fmt=f'{len(values)}f'
    row=struct.unpack(fmt,struct.pack(fmt,*values))
    sums=[0.]*len(bias)
    for tests,leaves in trees:
        leaf=sum((row[col]>border)<<level for level,(col,border) in enumerate(tests))
        offset=leaf*len(sums)
        for j in range(len(sums)):
            sums[j]+=leaves[offset+j]
    return [scale*t+b for t,b in zip(sums,bias)]

def estimate(x):
    if x['cat']=='新馬':return None
    f,a=features(x)
    if not f:return None
    pace,duel=infer('race',f)
    return dict(pace=pace,duel=duel,h={u:infer('horse',v) for u,v in a.items()})

@lru_cache(maxsize=1)
def series(history):
    index=defaultdict(list)
    for event in history.races.values():
        if event.first_three and event.corner_positions:
            index[event.place,event.dist].append((event.day,event.rno,event.first_three))
    for rows in index.values():rows.sort()
    return index

@lru_cache(maxsize=12000)
def early_z(history,key):
    event=history.races[key]
    if not event.first_three:return 0.
    rows=series(history)[event.place,event.dist]
    times=[sec for day,r,sec in rows if day<event.day][-120:]
    if len(times)<18:return 0.
    return round((statistics.median(times)-event.first_three)/max(.4,statistics.stdev(times)),2)

def card(history,day,course,dist,title,horses,order,pace,comments,mixed):
    import nar_history
    h={}
    for u,m in horses.items():
        if m.get('scratched'):continue
        name=re.sub(r'^\[.*?\]','',m.get('name','')).strip()
        prior=[]
        runs=history.horse_runs(name,before=day,places=nar_history.NANKAN_PLACES)
        for e in runs:
            if e.day>=day:continue
            event=history.races.get(e.race_key)
            if not event or not event.first_three:continue
            entry=event.corner_positions.get(e.umaban)
            if not entry:continue
            prior.append([e.day.toordinal(),entry[0],event.field_size or e.field_size or 1,
                          e.rank or 99,e.dist,e.umaban,early_z(history,e.race_key),e.jockey])
            if len(prior)>=5:break
        h[u]=dict(name=name,jockey=m.get('jockey') or '',comment=comments.get(str(u)) or comments.get(u) or '',prior=prior)
    return dict(day=day.strftime('%Y%m%d'),course=course,cat='交流' if mixed else '通常',dist=dist,
                title=title or '',h=h,order=order,localpace=pace)

def features(x):
    field={u:h for u,h in x['h'].items() if not h.get('scratched')}
    d=x['dist']
    size=len(field)
    title=unicodedata.normalize('NFKC',x['title'])
    cls=re.search(r'[ABC][1-3]|[23]歳(?!以上)',title)
    common=[size,d,int(x['day']>='20260401')]+[int(x['course']==p) for p in ['大井','川崎','船橋','浦和']]+[int(bool(cls and cls[0]==p)) for p in 'A1 A2 B1 B2 B3 C1 C2 C3 2歳 3歳'.split()]
    a={}
    for u,h in field.items():
        hist=h['prior']
        if not hist:continue
        weights=[.77**j/(1+abs(d-r[4])/1200) for j,r in enumerate(hist)]
        values=[]
        for _,p,n,rank,dist,g,z,j in hist:
            pos=1-(p-1)/max(1,n-1)
            values.append([float(p==1),float(p<=3),pos,z,z+2*pos,1-(min(n,rank)-1)/max(1,n-1),float(rank<=3),float(rank==1),(d-dist)/400])
        avg=[sum(w*v for w,v in zip(weights,col))/sum(weights) for col in zip(*values)]
        a[u]=avg+values[0]+[len(hist),max(v[4] for v in values),max(v[2] for v in values)]
    if len(a)<max(.55*size,4):return None,None
    f=common+[len(a)/size]
    for col in zip(*a.values()):
        c=sorted(col,reverse=True)
        f.extend([sum(c)/len(c),sum(c[:3])/3,c[0]-c[1]])
    return f,{u:common+v+[v[j]-f[len(common)+1+3*j] for j in range(9)] for u,v in a.items()}

def instruction(text):
    for part in reversed(re.split('[。！？、]',text or '')):
        if re.search('逃げなくても|ハナにこだわら|無理に.{0,6}(しない|行かず|行かない)|行く馬がいれば|行く馬を行かせ|好位から|脚をため|脚を溜め|差す競馬|控え(て|る|たい)|番手.{0,5}(いい|良い|理想|希望)|ハナにはこだわら|前には行かず',part):
            return -1
        if re.search('逃げ(たい|てこそ|るしか|が条件|ないと|が理想)|ハナ.{0,5}(切りたい|主張|譲ら|条件|立ちたい|行きたい|理想)|何が何でも|先手を(取|と)りたい|行き切っ|行ききっ|行くだけ|積極的に(行|い)きたい|自分の形で逃げ',part):
            return 1
    return 0

def signals(x):
    """各項目につき、馬ごとの先頭・前付け・好走補正とレースのペース補正。"""
    h=x['h'];order=x['order']
    moves=[{} for _ in range(6)]
    if len(order)<2:return moves
    top=order[:4]
    def add(i,u,lead,front,merit,pace):
        moves[i-1][u]=(lead,front,merit,pace)
    def hist(u):return h[u]['prior']
    def runs(u):return [e[1] for e in hist(u)]
    def leader(u):return runs(u).count(1)
    def flexibility(u):return any(e[1]>1 and e[3]<=3 for e in hist(u))
    # 不在の馬や取消、今回結果の通過順を使わない。
    for u in order:
        m=h[u];p=runs(u)
        lead=leader(u)
        near=u in top
        rivals=[v for v in top if v!=u and leader(v)]
        flex=flexibility(u)
        if len(p)>=3 and lead:
            need=not flex and any(e[1]==1 and e[3]<=3 for e in hist(u)) and len(p)-lead>=2
            if need:
                add(3,u,.55,.3,1 if u==top[0] and not rivals else -2,.12 if near and rivals else 0)
            elif flex and near and rivals:
                add(3,u,-.25,.25,1,-.05)
        q=instruction(m['comment'])
        if q:
            add(5,u,q*.75,q*.45,1 if (q==1 and not rivals) or (q==-1 and flex) else -1,q*.18 if near else 0)
        if len(p)<3:continue
        size=max(map(int,h))
        gate=(int(u)-.5)/size
        outer=gate>=2/3
        history=hist(u)
        outside=[e for e in history if (e[5]-.5)/e[2]>=2/3 and e[1]<=3]
        good=sum(e[3]<=3 for e in outside)
        failures=sum(e[3]>3 for e in history if e not in outside)
        need_wide=good and failures>=2 and not any(e[3]<=3 for e in history if e not in outside)
        inside=sum(int(v)<int(u) for v in rivals)
        if need_wide:
            ok=outer and inside<=1 and near
            add(6,u,.25 if ok else -.25,.8 if ok else -.55,2 if ok else -2,.05 if ok else 0)
        elif near and outer and inside>=2:
            add(6,u,-.5,-.45,-1,.1)
        elif near and gate<=.25 and lead:
            add(6,u,.35,.2,1,.05)
        elif near and outer and inside==1 and good:
            add(6,u,-.15,.4,1,-.06)
    return moves

def pace_value(pace, moves, model):
    z0={'H':.5,'M~H':.32,'M':0,'S':-.5}[pace]
    return .88*model['pace']+.12*z0+.5*sum(row[3] for row in moves[4].values())

def front(x,moves,model):
    """7〜9月で選択。位置、ペース、好走の各効果を区別する。"""
    order=list(x['order'])
    pace=x['localpace']
    pred=model['h']
    if order[0] in pred:
        for i in (1,2):
            if order[i] in pred and pred[order[i]][0]-pred[order[0]][0]>.15*i:
                order.insert(0,order.pop(i))
                break
    z=pace_value(pace,moves,model)
    pace='H' if z>.4 else 'S' if z<-.4 else 'M'
    return order,pace

def decision(current,base,points,speed,rank,merit,place,locked):
    if current=='A' and speed!=1 and points<65:
        return 'B','総合65点未満で速度指数1位の裏付けなし'
    if not locked and current=='C' and base=='C' and rank<=3 and points>=35:
        if merit>0 or 1<=speed<=3:
            return 'B',f'想定{rank}番手、' + ('先行条件が合う' if merit>0 else f'速度{speed}位')
    if not locked and current=='D':
        if rank<=4 and points>=23:
            return 'C',f'想定{rank}番手・総合23点以上'
        if place is not None and place>=.16:
            return 'C','近走と相手関係から3着内の可能性を再評価'
    return current,''

def forecast(history,day,course,distance,title,horses,order,pace,comments,mixed):
    if not history or len(order)<3 or pace not in ('H','M~H','M','S'):
        return None
    # 通過順が少ない通常戦でも、不足した材料だけでDを確定させない。
    if not mixed and day.strftime("%Y%m%d") >= "20260701":
        for h in horses.values():
            if not h.get("scratched"):
                h["class_form"] = None
    x=card(history,day,course,distance,title,horses,order,pace,comments,mixed)
    model=estimate(x)
    if not model:return None
    moves=signals(x)
    new,band=front(x,moves,model)
    data=nankan_review.index(history)
    estimates=nankan_review.predict(data,x,features(x),infer)
    z=pace_value(pace,moves,model)
    import nankan_form
    form={} if mixed else nankan_form.predict(history, day, course, distance, horses)
    import class_form
    class_values = {} if mixed else class_form.predict(history, day, course, distance, horses)
    if course == "川崎" and not mixed:
        import kawasaki_lead
        chosen = kawasaki_lead.adjust(new, horses, model, estimates)
        if chosen != new:
            horses[chosen[0]]["rider_lead_note"] = "馬の序盤予測と、今回の馬に当てはまる騎手の実績を比べて先頭候補を変更。"
            new = chosen
    if not mixed and os.getenv('NANKAN_SEQUENCE', '1').lower() not in ('0','false'):
        import sequence_model
        new=sequence_model.apply(history,day,course,distance,horses,new,model,estimates)
    challenger=nankan_review.lead_pair(new,model,estimates)[1]
    confidence=nankan_review.confidence(new,band,z,estimates)
    if course!='大井':
        alt,leaders=nankan_review.parallel(data,x,new,z,model,estimates)
        print(f'[展開比較] {day} {course} {title} 現行={band}{new[:5]} 試行={alt}{leaders}')
    for u,h in horses.items():
        if h.get('scratched'):continue
        h['race_outlook']=confidence
        h['tactic_challenger']=challenger
        if not mixed:
            h['form_estimate']=form.get(u)
            if class_values:
                h['class_form'] = class_values.get(str(u))
            h['review_d']=(distance,x['h'][u]['prior'],estimates['placed'][u],
                           estimates['h'].get(u,[0]*4)[3])
        h['tactic_rank']=new.index(u)+1 if u in new else 99
        h['tactic_place']=model['h'][u][3] if u in model['h'] else None
        h['tactic_merit']=sum(moves[i-1][u][2] for i in (3,6) if u in moves[i-1])
    return new,band

def review(base,local,horses,scores,names,totals):
    active=[u for u,h in horses.items() if not h.get('scratched') and names[u] in local]
    if not active or not all('tactic_rank' in horses[u] for u in active):
        return local
    result=dict(local)
    for u in active:
        name=names[u]
        before=local[name]
        sc=scores[u]
        h=horses[u]
        rank=h['tactic_rank']
        speed=int(sc.get('common_speed_rank') or 0)
        locked=bool({'直接対決','前走騎手が他馬に騎乗'}.intersection(sc.get('grade_reasons') or ())) or '2連敗' in (sc.get('boundary_note') or '')
        after,reason=decision(before,base[name],totals[u],speed,rank,h['tactic_merit'],h['tactic_place'],locked)
        # 判定後のDだけが対象。対戦相手への連敗があっても同距離実績等で再評価。
        if after=='D':
            reason=nankan_review.rescue(h,totals[u])
            if reason:
                after='C'
        if after!=before:
            result[name]=after
            sc['boundary_note']=f'{before}→{after}　{reason}'
            sc.setdefault('grade_reasons',[]).append(reason)
    if any(local[names[u]]=='A' for u in active) and not any(result[names[u]] in 'SA' for u in active):
        for u in active:scores[u]['no_anchor']='総合点と速度順位からAを見送り'
    return result
