// 大井の保存予想を再点検する補助表示。点数や最終ランクは上書きしない。
function reviewCandidates(field) {
  return field.flatMap(h => {
    if (h.grade !== "D" || !(h.power >= 8)) return [];
    const rank = 1 + field.filter(other => other.score > h.score).length;
    return rank * 2 <= field.length ? [{...h, rank}] : [];
  });
}

function withOiReview(race, details) {
  const text = race.eval_list_text || "";
  if (!details || !text || race.place_name !== "大井" || /新馬/.test(race.race_name) ||
      /中央・地方交流|D評価再確認/.test(text) || Object.keys(race.grades || {}).some(name => name.startsWith("[J]"))) return text;
  const lines = text.split("\n");
  const expected = new Map();
  for (const [, grade, nums] of lines[0].matchAll(/([SABCDE])((?:\[\d+\])+)/g)) {
    for (const [, n] of nums.matchAll(/\[(\d+)\]/g)) expected.set(Number(n), grade);
  }
  if (!expected.size || expected.size !== [...lines[0].matchAll(/\[\d+\]/g)].length) return text;
  const field = [];
  for (const [, symbol, name, power, score] of details.split("【出走馬分析】").pop().matchAll(
    /^([①-⑳])(.+?)　.\r?\n騎:.*?　P:(\d+|不明).*\r?\n【結論:計(-?\d+)点】/gm
  )) {
    const num = symbol.charCodeAt(0) - 0x245f;
    if (!expected.has(num) || name.startsWith("[J]")) return text;
    field.push({num, name, grade: expected.get(num), power: Number(power), score: Number(score)});
    expected.delete(num);
  }
  if (expected.size) return text;
  const top = Math.max(...field.map(h => h.score));
  const notes = reviewCandidates(field).map(h =>
    `D評価再確認　[${h.num}]${h.name}　${h.score}点（首位と${top-h.score}点差） 総合${h.rank}位／${field.length}頭・表示騎手P${h.power}`);
  const index = lines.findIndex(line => line.startsWith("上位評価の信頼度"));
  lines.splice(index < 0 ? 1 : index + 1, 0, ...notes);
  return lines.join("\n");
}
module.exports = { reviewCandidates, withOiReview };
