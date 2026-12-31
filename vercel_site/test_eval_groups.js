const assert = require("node:assert/strict");
const js = require("node:fs").readFileSync(__dirname + "/public/app.js","utf8");
const group = require("node:vm").runInNewContext(
  js.slice(js.indexOf("function evaluationGroups("),js.indexOf("function renderEval(")) + "\nevaluationGroups"
);
const pick = {n:8,name:"[J]テスト",axisScore:81,adjustment:3};
const example = group([
  "最高点 [8][J]テスト 78点（次点と2点差）", "判定区分　JRA交流戦",
  "[8] 点数判定A→最終S（共通根拠）", "S判定根拠　[8] 共通根拠",
  "E判定根拠　[2] 同条件", "E判定根拠　[4] 同条件", "E判定根拠　[4] 同条件",
  "E判定根拠　[10] 別条件", "D判定根拠　[1] 同条件",
  "B以上のカバー度 低（32点）　B以上6/15頭", "予想判断　1着固定注意（次点と2点差）",
  "前回🕰️： [7]", "🕰️： [9]", "🕰️： [[R]][4][[SMALL]](大井36.3 1位/35頭)[[/SMALL]][[/R]] [11](3位/35頭) [6](4位/35頭)",
  "調教相手候補 [7] 好時計", "叩2： [2]", "注目理由： [6] 好走", "旧形式の注記",
  "⚡速度： [6](87.3)", "注目理由： [6]テスト　速度指数1位・近5走で大井1600m 3着"
], [pick]);
assert.equal(example.main.join("").split("テスト").length,2);
assert.match(example.main[1],/最高点 78点.*軸補正 ◎＋3/);
assert.match(example.main.join(""),/旧形式の注記/);
assert.match(example.main.join(""),/予想判断　1着固定注意/);
assert.doesNotMatch(example.main.join(""),/判定根拠|判定区分|中央|B以上6/);
assert.equal(example.reasons.join("").split("共通根拠").length,2);
assert.ok(example.reasons.includes("E判定根拠　[2][4] 同条件"));
assert.ok(example.reasons.includes("E判定根拠　[10] 別条件"));
assert.ok(example.reasons.includes("D判定根拠　[1] 同条件"));
assert.deepEqual(Array.from(example.training, row => [...row]), [
  ["[9]"], ["[[R]][4][[SMALL]](大井36.3 1位/35頭)[[/SMALL]][[/R]]", "[11](3位/35頭)"], ["調教相手候補 [7] 好時計"]
]);
assert.ok(example.main.includes("叩2： [2]"));
assert.ok(example.main.includes("注目理由： [6] 好走"));
assert.doesNotMatch(JSON.stringify(example), /⚡速度|速度指数|87\.3|前回🕰/);
const speedOnly = group(["⚡速度： [6]", "速度指数： [6]", "【速度指数】指数:87.3"], []);
assert.equal(speedOnly.training.length + speedOnly.main.length + speedOnly.reasons.length, 0);
const skip=group(["予想判断　軸再考（最高点馬がB以下）／三連複見送り候補（混戦）","軸候補なし　S・A評価なし"],[]);
assert.equal(skip.main.join(""),"軸候補なし　三連複見送り候補");
assert.match(skip.reasons.join(""),/最高点馬がB以下/);
assert.equal(group(["最高点 [9]別馬 82点"],[pick]).main[1],"最高点 [9]別馬 82点");
assert.match(group(["最高点（同点） [1][8] 78点"],[pick,{...pick,n:1}]).main[0],/同点/);
