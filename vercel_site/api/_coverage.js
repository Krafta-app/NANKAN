// 旧予想の一覧用。確定着順を参照せず、保存された予想のみで race_confidence.py と同じ点を算出。
function withCoverage(text, details) {
  if (!text || !details || text.includes("上位評価の信頼度")) return text;
  const lines = text.split("\n");
  const grades = new Map();
  for (const [, grade, nums] of lines[0].matchAll(/([SABCDE])((?:\[\d+\])+)/g)) {
    for (const [, n] of nums.matchAll(/\[(\d+)\]/g)) grades.set(Number(n), grade);
  }
  if (grades.size < 3 || grades.size !== [...lines[0].matchAll(/\[\d+\]/g)].length) return text;
  const high = [], low = [];
  let riders = 0;
  const rows = details.split("【出走馬分析】").pop().matchAll(
    /^([①-⑳]).+?　.\r?\n騎:.*?　P:(\d+|不明).*\r?\n【結論:計(-?\d+)点】/gm
  );
  for (const [, num, power, score] of rows) {
    const id = num.charCodeAt(0) - 0x245f;
    const grade = grades.get(id);
    if (!grade) return text;
    grades.delete(id);
    if ("SAB".includes(grade)) high.push(Number(score));
    else {
      low.push(Number(score));
      if (Number(power) >= 10) riders++;
    }
  }
  if (grades.size) return text;
  high.sort((a,b) => b-a);
  const gap = high.length >= 3 && low.length ? high[2] - Math.max(...low) : 0;
  const raw = 100 * high.length / (high.length + low.length) + Math.max(-10, Math.min(20, gap)) / 2 - 5 * riders;
  const score = high.length < 3 ? 0 : Math.max(0, Math.min(100, Math.round(raw)));
  const level = score >= 55 ? "高" : score >= 35 ? "中" : "低";
  lines.splice(lines[1]?.startsWith("S〜B評価") ? 2 : 1, 0,
    `上位評価の信頼度 ${level}（${score}点）　B以上${high.length}/${high.length + low.length}頭`);
  return lines.join("\n");
}
module.exports = { withCoverage };
