const assert = require("node:assert/strict");
const fs = require("node:fs");
const html = fs.readFileSync(__dirname + "/public/index.html", "utf8");
const js = fs.readFileSync(__dirname + "/public/app.js", "utf8");
const app = {
  URLSearchParams, location: { search: "" },
  document: { addEventListener() {}, getElementById: id => id, createElement: () => ({}) },
};
const { state, els, TAB_PANELS } = require("node:vm").runInNewContext(
  js + "\n;({state, els, TAB_PANELS})", app
);

const tabs = [...html.matchAll(/data-tab="([^"]+)"/g)].map(m => m[1]);
assert.deepEqual(tabs, ["pace", "odds", "speed", "index", "ai", "match", "memo"]);
assert.deepEqual(Object.keys(TAB_PANELS), tabs);
assert.deepEqual([...html.matchAll(/id="(panel\w+)"/g)].map(m => m[1]), Object.values(TAB_PANELS));

app.cacheElements();
const pending = [], failed = [];
app.renderLoading = panel => pending.push(panel);
app.renderEmpty = panel => failed.push(panel);
app.renderHeavyPanelsLoading();
app.renderHeavyPanelsError("テスト");
assert.deepEqual(pending, ["panelPace", "panelSpeed", "panelIndex", "panelAi", "panelMatch"]);
assert.deepEqual(failed, pending);

// 重複タブを外した後も、指数表には馬番に対応する結果を残す。
function tableRow(...values) {
  return {
    textContent: values.join(" "),
    children: values.map(textContent => ({ textContent })),
    appendChild(cell) { this.children.push(cell); },
  };
}
const head = tableRow("順位", "馬", "指数", "最高指数");
const row = tableRow("1", "[12]テスト", "80.5", "-");
const table = {
  querySelector: selector => selector === "thead tr" ? head : null,
  querySelectorAll: selector => ({ "thead th": head.children, "tbody tr": [row] })[selector] || [],
};
app.renderSection = () => {};
els.panelSpeed = { querySelector: selector => selector === ".speed-index-table" ? table : null };
state.raceDetail = { horses: [{ umaban: 3, finish_rank: 1 }, { umaban: 12, finish_rank: 2 }] };
app.renderSpeed();
assert.equal(head.children.at(-1).textContent, "結果");
assert.equal(row.children.at(-1).textContent, "2着");
