const assert = require("node:assert/strict");
const source = require("node:fs").readFileSync(__dirname + "/public/app.js", "utf8");
const {riderTendency: parse, riderPosition: position} = require("node:vm").runInNewContext(
  source.slice(source.indexOf("function riderTendency("),source.indexOf("function renderRiderTendencies(")) +
  "\n({riderTendency,riderPosition})"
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
assert.equal(position("は外枠側から③プレストヴィーナスの外に並びかける候補。",horses),"③の外に並びかける");
assert.equal(position("は③プレストヴィーナスの外から、一歩控えて追走する想定。",horses),"③の外で控える");
assert.equal(position("序盤の通過順がなく、位置取りは保留。",horses),"位置取り保留");
