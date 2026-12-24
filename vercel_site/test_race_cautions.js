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
assert.equal(notes.length, 2);
assert.match(notes[0], /1着固定注意/);
assert.match(notes[1], /三連複見送り候補/);
assert.match(raceCautions({...saved, place_name: "浦和"})[1], /^相手難/);
assert.equal(raceCautions({...saved, place_name: "船橋"}).length, 0);
assert.equal(raceCautions(change("[12]", "")).length, 1);
assert.match(raceCautions(change("最高点 [1]", "最高点 [2]"))[0], /軸再考/);
assert.match(raceCautions(change(/^最高点.*$/m, "最高点（同点） [1][2] 64点"))[0], /首位同点/);
assert.equal(raceCautions(change("4点差", "5点差")).length, 1);
assert.equal(raceCautions(change(/^最高点.*$/m, "")).length, 0);
const high = change("低（0点）", "高（60点）");
high.eval_list_text = high.eval_list_text.replace("4点差", "7点差");
assert.match(raceCautions(high)[0], /B以上の層が厚い/);
const generated = {...saved, eval_list_text: saved.eval_list_text + "\n予想判断　" + notes.join("／")};
assert.equal(evaluationWithCautions(generated), evaluationWithCautions(saved));
assert.equal(evaluationWithCautions(saved).split("予想判断").length, 2);
assert.match(evaluationWithCautions(saved), /B以上のカバー度 低/);
