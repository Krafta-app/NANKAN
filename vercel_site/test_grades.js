const assert = require("node:assert/strict");
const { axisPicks, rankSummary, rankPage } = require("./api/_grades");
const { compactRace } = require("./api/_supabase");

const header = "【総合評価】  A[2][3]  B[14]  D[4]";
const legacy = [
  header,
  "最高点 [4]別馬 74点（次点と5点差）",
  "3着内候補　最高点[4] ＋ 相手[14][3]",
  "最終評価首位 [3]",
  "予想判断　軸再考（最高点馬がB以下）／相手難（12頭以上・B以上のカバー度低）",
  "D評価再確認　[4]別馬　74点（首位と0点差） 総合1位／4頭・表示騎手P8",
  "[2] 点数判定S→最終A（S条件未達　次点と10点差以上）",
  "S判定根拠　[3] 速度1位、現騎手P12、南関前走1着、次点と13点差",
  "[4] 点数判定B→最終D（直接対決）",
  "🕰️： [[R]][4][[SMALL]](調教1位)[[/SMALL]][[/R]]",
].join("\n");
const summary = rankSummary(legacy);
assert.equal(summary, [
  header,
  "S〜B評価　計3頭（S0・A2・B1）",
  "予想判断　相手難（12頭以上・B以上のカバー度低）",
  "[4] 点数判定B→最終D（直接対決）",
  "🕰️： [[R]][4][[SMALL]](調教1位)[[/SMALL]][[/R]]"
].join("\n"));
assert.equal(rankSummary(summary),summary);
assert.equal(compactRace({eval_list_text:legacy}).eval_list_text,summary);
assert.equal(rankSummary("【総合評価】 B[1] C[2]\n軸候補なし　首位との点差"),
             "【総合評価】 B[1] C[2]\nS〜B評価　計1頭（S0・A0・B1）\n軸候補なし　S・A評価なし");
assert.equal(rankSummary("【総合評価】（未実行）"),"【総合評価】（未実行）");

const details = "【出走馬分析】\n②甲　A\n騎:甲\n【結論:計59点】\n【好走時】◎外枠先行\n③乙　A\n騎:乙\n【結論:計63点】\n⑭丙　B\n騎:丙\n【結論:計54点】";
const original = Object.freeze({
  data_text: "【展開予想】\n予想\n\n" + legacy + "\n\n【対戦表】\n対戦\n" + details,
  data_html: '<div class="eval-bar">' + legacy + '</div><div id="tab-ai">【好走時】◎外枠先行</div>',
});
const page = rankPage(original,summary);
assert.equal(page.data_text, original.data_text.replace(legacy,summary));
assert.doesNotMatch(page.data_html, /最高点|次点|首位|点差/);
assert.match(page.data_html, /<span class="rank-A">A<\/span>\[2\]\[3\]/);
assert.match(page.data_html, /<span class="chokyo-red">\[4\]<small class="chokyo-detail">/);
assert.match(page.data_html, /<div id="tab-ai">【好走時】◎外枠先行<\/div>$/);
assert.match(original.data_text, /最高点/);
assert.deepEqual(rankPage(page,summary),page);
assert.deepEqual(rankPage(null,summary),{data_text:"",data_html:""});

const grades = Object.freeze({"甲":"A","乙":"A","丙":"B"});
const both = [{n:2,name:"甲",grade:"A"},{n:3,name:"乙",grade:"A"}];
for (const score of [0,63,99]) {
  assert.deepEqual(axisPicks(grades,"[2]甲 騎:甲\n話:◎\n[3]乙 騎:乙\n話:△\n" + details.replace("59点", score+"点")),both);
}
assert.deepEqual(axisPicks({...grades,"甲":"S"},details),[{n:2,name:"甲",grade:"S"}]);
assert.deepEqual(axisPicks({...grades,"甲":"S","乙":"S"},details),both.map(h=>({...h,grade:"S"})));
assert.deepEqual(axisPicks({"甲":"B","乙":"B","丙":"C"},details),[]);
assert.deepEqual(axisPicks(grades,details.split("③")[0]),[]);
assert.deepEqual(axisPicks(grades,details.replace("③","②")),[]);
assert.deepEqual(axisPicks(grades,details.replace("③乙","③甲")),[]);
