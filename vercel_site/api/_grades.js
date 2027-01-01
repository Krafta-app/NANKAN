// 旧予想は保存されたランクを固定し、配信時に総合評価欄だけ現行の表示にする。
function rankSummary(text) {
  if (!text) return "";
  const [header, ...lines] = text.split(/\r?\n/);
  const counts = {S: 0, A: 0, B: 0};
  const numbers = new Set();
  for (const [, grade, group] of header.matchAll(/([SABCDEFG])((?:[ 　]*\[\d{1,2}\])+)/g)) {
    for (const n of group.match(/\d+/g)) {
      numbers.add(Number(n));
      if (grade in counts) counts[grade]++;
    }
  }
  const output = [header];
  if (numbers.size || header.includes("評価なし[")) {
    const {S,A,B} = counts;
    output.push(`S〜B評価　計${S+A+B}頭（S${S}・A${A}・B${B}）`);
  }
  for (let line of lines) {
    line = line.trim();
    if (/^(S〜B評価|最高点|3着内候補|最終評価首位|D評価再確認|\[\d+\] S試行枠)/.test(line)) continue;
    if (line.startsWith("予想判断　")) {
      const notes = line.slice("予想判断　".length).split("／")
        .filter(note => !/最高点|軸再考|首位|次点|点差/.test(note));
      if (!notes.length) continue;
      line = "予想判断　" + notes.join("／");
    }
    if (line.startsWith("軸候補なし")) line = "軸候補なし　S・A評価なし";
    if (/^(?:\[\d+\] 点数判定|[SABCDE]判定根拠)/.test(line) && /最高点|首位|次点|点差/.test(line)) continue;
    output.push(line);
  }
  return output.join("\n");
}

// Sが複数なら全頭。Sがいない場合はA全頭。数値・談話・結果は選出に使わない。
function axisPicks(grades, details) {
  const tiers = Object.values(grades || {});
  if (!details || tiers.some(g => !/^[SABCDEFG]$/.test(g))) return [];
  const grade = tiers.includes("S") ? "S" : "A";
  const names = Object.keys(grades || {}).filter(name => grades[name] === grade);
  if (!names.length) return [];
  const selected = [];
  const rows = details.split("【出走馬分析】").pop().matchAll(/^([①-⑳])(.+?)　.\r?\n騎:/gm);
  for (const [, num, name] of rows) {
    if (names.includes(name)) selected.push({n: num.charCodeAt(0) - 0x245f, name, grade});
  }
  if (selected.length !== names.length || new Set(selected.map(r => r.name)).size !== names.length ||
      new Set(selected.map(r => r.n)).size !== names.length) return [];
  return selected.sort((a,b) => a.n - b.n);
}

function evalHtml(summary) {
  return summary.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/上位評価の信頼度/g, "B以上のカバー度").replace(/\n/g, "　")
    .replace(/([SABCDEFG])(?=\[\d+\])/g, '<span class="rank-$1">$1</span>')
    .replace(/\[\[R\]\]/g, '<span class="chokyo-red">').replace(/\[\[\/R\]\]/g, "</span>")
    .replace(/\[\[SMALL\]\]/g, '<small class="chokyo-detail">').replace(/\[\[\/SMALL\]\]/g, "</small>");
}

function rankPage(page, summary) {
  const data_text = page?.data_text || "";
  const data_html = page?.data_html || "";
  if (!summary || (data_text.includes(summary) && !/最高点|3着内候補|最終評価首位|D評価再確認|点差|首位同点/.test(data_html))) {
    return {data_text, data_html};
  }
  // 配信時の差し替えは評価ブロックだけ。過去走、調教、①〜⑳の採点内訳は保持。
  return {
    data_text: data_text.replace(/^【(?:総合評価|評価一覧)】[^\r\n]*(?:\r?\n(?!【)[^\r\n]+)*/m, () => summary),
    data_html: data_html.replace(/(<div class="eval-bar">)[\s\S]*?(<\/div>)/,
      (_, start, end) => start + evalHtml(summary) + end),
  };
}

module.exports = { rankSummary, axisPicks, rankPage };
