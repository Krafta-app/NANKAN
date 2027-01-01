"""通常戦の騎手補正。総合点は各馬のランクを判定する材料に使う。"""
from statistics import mean


def apply(horses, scores, total=None, enabled=True):
    """調教順位反映後の再採点でも、⑨を重複させず基礎Pから算出する。

    total は従来の再計算スクリプトとの呼び出し互換用。合計点は参照しない。
    """
    for sc in scores.values():
        for key in ("score_field", "field_jockey_mean", "partner_points"):
            sc.pop(key, None)
    active = [str(u) for u, h in horses.items() if not h.get("scratched")]
    if not enabled or len(active) < 3 or any(
        not scores.get(u) or scores[u].get("is_newcomer") or "exchange_form" in scores[u]
        or not scores[u].get("jockey_p_enabled", True) or scores[u].get("jockey_p_base") is None
        or scores[u].get("score_ability") is None for u in active
    ):
        return
    avg = mean(scores[u]["jockey_p_base"] for u in active)
    for u in active:
        sc = scores[u]
        # 乗り替わり差・相性ボーナスは再加算しない。
        sc["score_field"] = max(-5, min(5, round(.8 * (sc["jockey_p_base"] - avg))))
        sc["field_jockey_mean"] = avg
