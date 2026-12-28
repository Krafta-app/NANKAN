const assert = require("node:assert/strict");
const { withScoreLeader } = require("./api/_scoreLeader");
const grades = "【総合評価】  A[2][3][14]\n注目理由：";
const details = "【出走馬分析】\n②ピュアクローム　A\n騎:甲\n【結論:計59点】\n③エルキーオ　A\n騎:乙\n【結論:計63点】\n⑭アクシュラ　A\n騎:丙\n【結論:計54点】";
const summary = withScoreLeader(grades, details);
assert.equal(summary.split("\n")[1], "最高点 [3]エルキーオ 63点（次点と4点差）");
assert.equal(withScoreLeader(summary, details), summary);
assert.equal(withScoreLeader(grades, details.replace("59点", "63点")).split("\n")[1], "最高点（同点） [2][3] 63点");
assert.equal(withScoreLeader(grades, details.split("⑭")[0]), grades);

const { axisPicks } = require("./api/_scoreLeader");
const ranks = Object.freeze({"ピュアクローム":"A","エルキーオ":"A","アクシュラ":"B"});
const pick = (a,b,source=details) => axisPicks(ranks,
  "[2]ピュアクローム 騎:甲\n話:"+a+"\n[3]エルキーオ 騎:乙\n話:"+b+"\n[14]アクシュラ 騎:丙\n話:◎\n"+source);
assert.deepEqual(pick("◎","△"), [{n:2,name:"ピュアクローム",score:59,adjustment:3,axisScore:62}]);
assert.equal(pick("○","△")[0].axisScore,60);
assert.equal(pick("◎","○")[0].n,3);
assert.equal(pick("◉","なし")[0].axisScore,63);
assert.equal(pick("○本文◎","弱気△")[0].axisScore,63);
assert.equal(pick("◎","○",details.replace("59点","60点")).length,2);
assert.equal(pick("◎","△",details.replace("54点","80点"))[0].n,2);
assert.deepEqual(pick("◎","△",details.split("③")[0]),[]);
assert.deepEqual(axisPicks(ranks,details)[0].adjustment,0);

// 混戦でB以下しか残らないときは、コメントが強くても軸馬を出さない。
assert.deepEqual(axisPicks({"ピュアクローム":"B","エルキーオ":"B","アクシュラ":"C"},details),[]);
