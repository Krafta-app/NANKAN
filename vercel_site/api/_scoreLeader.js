// 保存済みの旧形式は、予想時の全頭分の点数がそろう場合だけ補足する。
function withScoreLeader(text, details) {
  if (!text || !details || text.includes("最高点")) return text;
  const lines = text.split("\n");
  const expected = [...lines[0].matchAll(/\[(\d+)\]/g)].map(m => Number(m[1]));
  const rows = [...details.split("【出走馬分析】").pop().matchAll(
    /^([①-⑳])(.+?)　.\r?\n騎:.*\r?\n【結論:計(-?\d+)点】/gm
  )].map(([, num, name, score]) => ({ n: num.charCodeAt(0) - 0x245f, name, score: Number(score) }));
  if (!rows.length || rows.length !== expected.length ||
      new Set(rows.map(x => x.n)).size !== rows.length ||
      rows.some(x => !expected.includes(x.n))) return text;
  rows.sort((a, b) => b.score - a.score || a.n - b.n);
  const top = rows[0];
  const ties = rows.filter(x => x.score === top.score);
  const gap = rows.length > 1 ? `（次点と${top.score - rows[1].score}点差）` : "";
  const line = ties.length > 1
    ? `最高点（同点） ${ties.map(x => `[${x.n}]`).join("")} ${top.score}点`
    : `最高点 [${top.n}]${top.name} ${top.score}点${gap}`;
  lines.splice(1, 0, line);
  return lines.join("\n");
}

module.exports = { withScoreLeader };
