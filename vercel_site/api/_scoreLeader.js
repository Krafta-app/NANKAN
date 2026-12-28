function scoreRows(details) {
  return [...details.split("【出走馬分析】").pop().matchAll(
    /^([①-⑳])(.+?)　.\r?\n騎:.*\r?\n【結論:計(-?\d+)点】/gm
  )].map(([, num, name, score]) => ({ n: num.charCodeAt(0) - 0x245f, name, score: Number(score) }));
}

// 保存済みの旧形式は、予想時の全頭分の点数がそろう場合だけ補足する。
function withScoreLeader(text, details) {
  if (!text || !details || text.includes("最高点")) return text;
  const lines = text.split("\n");
  const expected = [...lines[0].matchAll(/\[(\d+)\]/g)].map(m => Number(m[1]));
  const rows = scoreRows(details);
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

// 保存された能力ランク・得点は変更せず、最高ランク内だけで比較する。
function axisPicks(grades, details) {
  const order = "SABCDEFG";
  const names = Object.keys(grades || {});
  if (!details || !names.length || names.some(name => !/^[SABCDEFG]$/.test(grades[name]))) return [];
  const best = Math.min(...names.map(name => order.indexOf(grades[name])));
  if (best > order.indexOf("A")) return [];
  const candidates = names.filter(name => grades[name] === order[best]);
  const rows = scoreRows(details).filter(row => candidates.includes(row.name));
  if (rows.length !== candidates.length || new Set(rows.map(r => r.name)).size !== candidates.length ||
      new Set(rows.map(r => r.n)).size !== rows.length) return [];
  const marks = new Map();
  for (const [,num,name,mark] of details.matchAll(/^\[(\d{1,2})\]([^\s]+)[^\n]*\r?\n話:[^\S\r\n]*([◎△]?)/gm)) {
    marks.set(Number(num), { name, mark });
  }
  for (const row of rows) {
    const note = marks.get(row.n);
    row.adjustment = note?.name !== row.name ? 0 : note.mark === "◎" ? 3 : note.mark === "△" ? -3 : 0;
    row.axisScore = row.score + row.adjustment;
  }
  const top = Math.max(...rows.map(r => r.axisScore));
  return rows.filter(row => row.axisScore === top);
}

module.exports = { withScoreLeader, axisPicks };
