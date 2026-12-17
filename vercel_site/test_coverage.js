const assert = require("node:assert/strict");
const { withCoverage } = require("./api/_coverage");
const fs = require("node:fs");
const js = fs.readFileSync(__dirname + "/public/app.js", "utf8");
const {confidenceScore, tierCounts} = require("node:vm").runInNewContext(
  js.slice(js.indexOf("function raceConfidence("), js.indexOf("function scheduleNeraiLoad(")) +
  "\n({confidenceScore, tierCounts})"
);
const ev = "【総合評価】 A[1] B[2][3] C[4]";
const text = [..."①②③④"].map((num,i) =>
  num + "馬　" + "ABBC"[i] + "\n騎:甲　P:10\n【結論:計" + (70-i*10) + "点】"
).join("\n");
const full = withCoverage(ev,text);
assert.equal(confidenceScore({eval_list_text:full}),75);
assert.equal(withCoverage(full,text),full);
assert.equal(withCoverage(ev,text.slice(0,-5)),ev);
assert.equal(tierCounts({eval_list_text:ev+"\nA[1]"}).A,1);
assert.equal(confidenceScore({eval_list_text:ev}),-1);
assert.equal(confidenceScore({eval_list_text:withCoverage(ev.replace("B","D"),text)}),0);
