const assert = require("node:assert/strict");
const { withScoreLeader } = require("./api/_scoreLeader");
const grades = "【総合評価】  A[2][3][14]\n注目理由：";
const details = "【出走馬分析】\n②ピュアクローム　A\n騎:甲\n【結論:計59点】\n③エルキーオ　A\n騎:乙\n【結論:計63点】\n⑭アクシュラ　A\n騎:丙\n【結論:計54点】";
const summary = withScoreLeader(grades, details);
assert.equal(summary.split("\n")[1], "最高点 [3]エルキーオ 63点（次点と4点差）");
assert.equal(withScoreLeader(summary, details), summary);
assert.equal(withScoreLeader(grades, details.replace("59点", "63点")).split("\n")[1], "最高点（同点） [2][3] 63点");
assert.equal(withScoreLeader(grades, details.split("⑭")[0]), grades);
