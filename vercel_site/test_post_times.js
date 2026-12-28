const assert = require("node:assert/strict");
const {fillPostTimes, parseProgram} = require("./api/_postTimes");

const program = "20261228201403";
const item = (id, time) => `<li class="nk23_c-block01__list__item is-bg1">
  <span class="nk23_c-block01__text">${time}</span>
  <ul><li>キャンペーン</li></ul>
  <a href="/syousai/${id}.do">レース</a></li>`;
const times = parseProgram(
  item(program+"09","20:10") + item(program+"10","20:50") +
  item("2026122920140401","10:50") + item(program+"08","25:30"), program);
assert.deepEqual([...times], [[program+"09","20:10"],[program+"10","20:50"]]);

(async () => {
  const rows = [9,10,11].map(n => ({
    date: "20261228", race_num: n, place_code:"10", race_id: program+String(n).padStart(2,"0"), post_time: "",
  }));
  rows[1].post_time = "20:55";
  rows.push({...rows[0], place_code:"13"}, {...rows[0], date:"20261227"}, {...rows[0], race_num:2});
  let calls = 0;
  await fillPostTimes(rows, async key => { calls++; assert.equal(key, program); return times; });
  assert.equal(calls,1);
  assert.deepEqual(rows.map(x => x.post_time), ["20:10","20:55","","","",""]);
  await fillPostTimes(rows, async () => { throw Error("unavailable"); });
  assert.equal(rows[2].post_time,"");
})().catch(err => {console.error(err); process.exitCode=1;});
