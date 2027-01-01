const assert = require("node:assert/strict");
const js = require("node:fs").readFileSync(__dirname + "/public/app.js", "utf8");
const app = {
  URLSearchParams, location: { search: "" },
  document: { addEventListener() {}, createElement: () => ({
    children: [], appendChild(node) { this.children.push(node); },
  }) },
};
require("node:vm").runInNewContext(js, app);

const text = [
  "[1]テスト 騎:甲 師:乙", "話:◎順調", "【近走】",
  "26.12.1 川崎1400 12頭11番(外目) 甲 3-3-2-2(3F 39.9\r\n(5))→2着(9人)",
  "26.11.1 川崎1400 12頭9番(外目) 甲 4-2-2→1着(1人)",
  "26.10.1 川崎1400 6枠 甲 1-1-1→1着",
  "26.9.1 川崎1400 12頭8番(中目) 甲 10-9-8-6→2着(3人)",
  "26.8.1 川崎1400 4枠 甲 6-5-4-3→1着(4人)",
  "26.7.1 川崎1400 4枠 甲 6-5-5-5→1着(4人)",
  "", "[2]テスト二 騎:乙 師:甲", "話:なし", "【近走】",
  "26.12.1 川崎1400 乙 1-1→2着(2人)",
  "26.11.1 川崎1400 乙 2-1→2着",
  "26.10.1 川崎1400 乙 9-8→3着(10人)",
  "26.9.1 川崎1400 乙 (3F 39.9)→1着(2人)",
  "26.8.1 川崎1400 乙 0-0→1着(1人)",
].join("\n");
const horses = app.savedRideStyles(text);
assert.equal(horses.size, 1);
assert.deepEqual([...horses.get("1").labels], ["◎外枠先行", "◎外枠逃げ", "◎追込", "◎まくり"]);
assert.equal(app.savedRideStyles("").size, 0);

const inserted = [];
const header = { querySelector: () => ({ dataset: { uma: "1" } }), after: node => inserted.push(node) };
const aiEl = { querySelector: () => inserted[0], querySelectorAll: () => [header] };
app.fillSavedRideStyles({ aiEl, umaMap: { 1: { name: "別の馬" } } }, text);
assert.equal(inserted.length, 0);
const parsed = { aiEl, umaMap: { 1: { name: "テスト" } } };
app.fillSavedRideStyles(parsed, text);
app.fillSavedRideStyles(parsed, text);
assert.equal(inserted.length, 1);
assert.deepEqual(inserted[0].children.map(node => node.textContent), [...horses.get("1").labels]);
