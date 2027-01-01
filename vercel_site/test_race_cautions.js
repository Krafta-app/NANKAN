const assert = require("node:assert/strict");
const fs = require("node:fs");
const js = fs.readFileSync(__dirname + "/public/app.js", "utf8");
const { raceCautions, evaluationWithCautions } = require("node:vm").runInNewContext(
  js.slice(js.indexOf("function raceConfidence("), js.indexOf("function scheduleNeraiLoad(")) +
  js.slice(js.indexOf("function evalGradesByUma("), js.indexOf("function setRankElement(")) +
  "\n({raceCautions, evaluationWithCautions})"
);

const saved = {
  place_name: "大井",
  eval_list_text: "【総合評価】 A[1] B[2] D[3][4][5][6][7][8][9][10][11][12]\n" +
    "最高点 [1]テスト 64点（次点と4点差）\n上位評価の信頼度 低（0点）　B以上2/12頭",
};
const change = (from, to) => ({...saved, eval_list_text: saved.eval_list_text.replace(from, to)});
const notes = raceCautions(saved);
assert.equal(notes.length, 1);
assert.match(notes[0], /三連複見送り候補/);
assert.match(raceCautions({...saved, place_name: "浦和"})[0], /^相手難/);
assert.equal(raceCautions({...saved, place_name: "川崎"}).length, 0);
assert.equal(raceCautions(change("[12]", "")).length, 0);
for (const replacement of ["最高点 [2]別馬 68点（次点と9点差）","最高点（同点） [1][2] 64点",""]) {
  const r = change(/^最高点.*$/m, replacement);
  assert.deepEqual([...raceCautions(r)], [...notes]);
  assert.doesNotMatch(evaluationWithCautions(r), /最高点|次点|首位|点差/);
}
const high = change("低（0点）", "高（60点）");
assert.match(raceCautions(high)[0], /B以上の層が厚い/);
const generated = {...saved, eval_list_text: saved.eval_list_text + "\n予想判断　軸再考（最高点馬がB以下）／" + notes.join("／")};
assert.equal(evaluationWithCautions(generated), evaluationWithCautions(saved));
assert.equal(evaluationWithCautions(saved).split("予想判断").length, 2);
assert.match(evaluationWithCautions(saved), /B以上のカバー度 低/);
