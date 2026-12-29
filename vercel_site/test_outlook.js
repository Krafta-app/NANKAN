const assert = require("node:assert/strict");
const js = require("node:fs").readFileSync(__dirname + "/public/app.js","utf8");
const {paceConfidence,paceSummary,paceGuide} = require("node:vm").runInNewContext(
  js.slice(js.indexOf("function paceConfidence("),js.indexOf("function confidenceScore("))+
  "\n({paceConfidence,paceSummary,paceGuide})"
);
assert.equal(paceConfidence({eval_list_text:"上位評価の信頼度 高（90点）"}), null);
assert.equal(paceSummary(null), "");
for (const [band,level,lead,pct] of [["H","高","混戦",74.9],["M","中","優勢",56.5],["S","低","保留",42.9]]) {
  const r = paceConfidence({eval_list_text:"【総合評価】 S[1]\n展開信頼度　ペース "+band+"・"+level+"　逃げ "+lead+"\n"});
  assert.equal(r.level,level);
  assert.ok(paceSummary(r).includes(lead));
  assert.ok(paceGuide(r).includes(pct+"%"));
}
// The new heading must never be paired with the previous race's guide.
let guide = "old";
const state = {raceDetail:{race:{}}, parsed:{}, races:[]};
const loadRace = require("node:vm").runInNewContext(
  js.slice(js.indexOf("async function loadRace("),js.indexOf("async function ensureFullRaceForActiveTab("))+"\nloadRace",
  {state, els:{},renderHeavyPanelsLoading(){guide = "";},showRaceView(){},
    renderRaceBoard(){},renderRaceNav(){},setStatus(){},renderLoading(){},apiGet:()=>new Promise(()=>{})}
);
loadRace("next");
assert.equal(guide,"");
assert.equal(state.parsed,null);
assert.equal(state.raceDetail,null);
