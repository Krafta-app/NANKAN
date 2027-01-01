const assert = require("node:assert/strict");
const source = require("node:fs").readFileSync(__dirname + "/public/app.js", "utf8");
const {riderTendency: parse, riderPosition: position, riderDifference, addRiderGuide, addRiderComparison} = require("node:vm").runInNewContext(
  source.slice(source.indexOf("function riderTendency("),source.indexOf("function renderRiderTendencies(")) +
  "\n({riderTendency,riderPosition,riderDifference,addRiderGuide,addRiderComparison})"
);
const note = "先行傾向　笹川翼｜前寄り｜3番手以内71.6%（131/183走）｜平均61.4%｜先頭36.6%｜前走1〜2番手｜2026.07.06〜2027.01.01";
const actual = parse(note);
assert.equal(actual.group,"前走1〜2番手");
assert.equal(actual.name,"笹川翼");
assert.equal(actual.average,"61.4%");
assert.equal(actual.pct,"71.6%");
assert.equal(actual.n,183);
assert.equal(actual.front,131);
assert.equal(actual.lead,"先頭36.6%");
assert.equal(actual.period,"2026.07.06〜2027.01.01");
for (const label of ["平均並み","前寄り","控え寄り","参考"]) {
  assert.equal(parse(note.replace("前寄り",label)).label,label);
}
const missing = parse("先行傾向　Ａ騎手｜保留｜前走の位置不明");
assert.equal(missing.reason,"前走の位置不明");
assert.equal(missing.pct,undefined);
assert.equal(parse("先行傾向　Ａ｜平均並み｜不明"),null);
assert.equal(parse(note.replace("131/", "185/")),null);
assert.equal(parse(note.replace("71.6%", "171.6%")),null);
assert.equal(parse(note.replace("61.4%", "1..6%")),null);
assert.equal(parse("◎【厩舎】先行できそう。"),null);
const old = "　直近の通過順がある5走の最初の位置は1・1・1・1・2番手／逃げと番手の両方で好走。競れば控える余地あり／笹川翼騎手（南関・前走2番手以内の馬で183走中、先頭67回、4番手以下52回）／1番手から1着の実績。";
const prior = parse(old);
assert.equal(prior.name,"笹川翼");
assert.equal(prior.pct,"71.6%");
assert.equal(prior.lead,"先頭36.6%");
assert.equal(prior.average,undefined);
assert.equal(prior.label,undefined);
assert.equal(parse(old.replace("52回", "153回")),null);
assert.equal(parse(old.replace("183走", "0走")),null);
const horses = {12:{name:"アタゴテンジン"}, 3:{name:"プレストヴィーナス"}};
assert.equal(position("が先頭候補。",horses),"先頭候補");
assert.equal(position("は⑫アタゴテンジンの内で並走する候補。",horses),"⑫の内で並走");
assert.equal(position("は外枠側から③プレストヴィーナスの外に並びかける候補。",horses),"③の外に並ぶ");
assert.equal(position("は③プレストヴィーナスの外から、一歩控えて追走する想定。",horses),"③の外で控える");
assert.equal(position("は③プレストヴィーナスの内で控えて追走する想定。",horses),"③の内で控える");
assert.equal(position("序盤の通過順がなく、位置取りは保留。",horses),"位置取り保留");

// 同じ騎手でも、逃げ好走馬と前走先行馬で母集団を共有しない。
const conditioned = "先行傾向　笹川翼｜逃げ 40.0%（8/20走） 平均35.0% 該当｜先行 60.0%（60/100走） 平均55.0% 対象外｜2026.07.06〜2027.01.01";
const pair = parse(conditioned);
assert.equal(pair.name,"笹川翼");
assert.equal(pair.period,"2026.07.06〜2027.01.01");
assert.deepEqual(JSON.parse(JSON.stringify(pair.conditions)),[
  {type:"逃げ",rate:"40.0%",count:20,successes:8,average:"35.0%",applies:"該当"},
  {type:"先行",rate:"60.0%",count:100,successes:60,average:"55.0%",applies:"対象外"}
]);
assert.equal(parse(conditioned.replace("対象外","該当")).conditions[1].applies,"該当");
const noRecord=parse(conditioned.replace("40.0%（8/20走） 平均35.0% 該当","—（0/0走） 平均— 不明"));
assert.equal(noRecord.conditions[0].count,0);
assert.equal(noRecord.conditions[0].applies,"不明");
assert.equal(noRecord.conditions[0].rate,"—");
assert.equal(noRecord.conditions[1].count,100);
assert.equal(parse(conditioned.replace("40.0%（8/20走）","0.0%（0/20走）")).conditions[0].rate,"0.0%");
assert.equal(parse(conditioned.replace("40.0%（8/20走）","100.0%（3/3走）")).conditions[0].rate,"100.0%");
for (const bad of ["0.0%（0/0走）","—（0/10走）","40.0%（11/20走）","100.0%（11/10走）"]) {
  assert.equal(parse(conditioned.replace("40.0%（8/20走）",bad)),null);
}
assert.equal(parse(conditioned.replace("｜先行 ", "｜逃げ ")),null);
assert.equal(parse(conditioned.replace("55.0%", "105.0%")),null);

// 表示値どうしの差。該当する条件かつ12走以上でのみ出す。
const compared = parse("先行傾向　野畑凌｜逃げ 53.0%（80/151走） 平均37.2% 該当｜先行 68.8%（225/327走） 平均53.8% 該当｜2026.07.06〜2027.01.01");
assert.equal(riderDifference(compared.conditions[0]),"+15.8pt");
assert.equal(riderDifference(compared.conditions[1]),"+15.0pt");
for (const [rate,count,applies,average,diff] of [
  ["34.2%",120,"該当","37.2%","−3.0pt"],
  ["12.5%",16,"該当","12.5%","±0.0pt"],
  ["50.0%",12,"該当","10.2%","+39.8pt"],
  ["50.0%",12,"該当","—",""],
  ["100.0%",11,"該当","37.2%",""],
  ["—",0,"該当","37.2%",""],
  ["53.0%",151,"対象外","37.2%",""],
  ["34.2%",120,"不明","37.2%",""]
]) assert.equal(riderDifference({rate,count,applies,average}),diff);

// 最初の数字で統一。過去に初角で集計した保存分だけは元の定義で表示する。
const atCorner = parse(conditioned.replace("｜先行 ", "｜初角先行 "));
assert.equal(atCorner.conditions[1].type,"初角先行");
assert.equal(atCorner.conditions[1].rate,"60.0%");
assert.equal(atCorner.conditions[1].applies,"対象外");
assert.deepEqual(atCorner.conditions[0],pair.conditions[0]);
assert.equal(parse(conditioned.replace("｜先行 ", "｜初角 ")),null);
assert.equal(parse(conditioned.replace("｜逃げ ", "｜初角先行 ")),null);
function guideText(rider) {
  const lines = [];
  addRiderGuide({},rider,(_parent,_tag,_cls,text)=>{ if(text)lines.push(text); return {}; });
  return lines.join(" ");
}
assert.doesNotMatch(guideText(pair),/3角|最初のコーナー/);
assert.match(guideText(pair),/通過順の最初の数字　1＝逃げ、1〜3＝先行/);
assert.match(guideText(pair),/6→3→6」.*6番手/);
assert.match(guideText(atCorner),/前走の最初のコーナーで3番手以内.+次走も最初のコーナーで3番手以内/);
assert.match(guideText(atCorner),/向正面で逃げ.+3角で先行/);
assert.match(guideText(atCorner),/馬の序盤.+最初の通過順位/);
assert.match(guideText(pair),/緑の太字.+灰色は参考/);

// 率は両方とも常時表示し、判定条件、母数、平均との差は詳細に残す。
function renderComparison(rider) {
  function node(cls="", value="") {
    return { cls, children:[], dataset:{}, setAttribute(k,v){ this[k]=v; },
      get textContent(){return value+this.children.map(c=>c.textContent).join("");} };
  }
  const summary=node(), details=node();
  addRiderComparison(summary, details, rider, ["","6・1・3"], (parent,_tag,cls,text)=>{
    const child=node(cls,text);
    parent.children.push(child);
    return child;
  });
  return { summary, details };
}
const compact=renderComparison(pair);
assert.match(compact.summary.textContent,/逃げ40.0%先行60.0%/);
assert.doesNotMatch(compact.summary.textContent,/pt|南関平均|走中/);
assert.match(compact.summary["aria-label"],/逃げ率 40.0% 該当.+先行率 60.0% 対象外/);
assert.match(compact.details.textContent,/馬の序盤 6・1・3番手.*逃げ好走馬の逃げ率該当8\/20走南関平均 35.0%\+5.0pt/);
assert.match(compact.details.textContent,/前走先行馬の先行率対象外60\/100走南関平均 55.0%集計期間/);
assert.match(renderComparison(noRecord).details.textContent,/不明騎乗なし/);
assert.match(renderComparison(parse(conditioned.replace("8/20","4/10"))).details.textContent,/参考4\/10走/);
