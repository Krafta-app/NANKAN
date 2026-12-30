const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { parseOdds } = require("./api/odds");
const js = fs.readFileSync(__dirname + "/public/app.js", "utf8");
const info = vm.runInNewContext(js.slice(js.indexOf("function withdrawalInfo("),
  js.indexOf("function syncWithdrawalNotice(")) + "\nwithdrawalInfo");
const row = (n, win, place) => '<td>'+n+'</td><td><a href="/uma_info/'+n+'.do">馬'+n+
  '</a></td><td><span>'+win+'</span></td><td>'+place+'</td>';
const horses = parseOdds(row(4,"出走取消","－")+row(7,"－","－")+row(8,"2.1","1.1-1.5"));
assert.equal(horses.length, 3);
assert.equal(horses[0].withdrawal, "出走取消");
assert.equal(horses[0].ninki, null);
assert.equal(horses[1].withdrawal, null);
assert.equal(horses[2].ninki, 1);
const race = { race_id:"2026123020140508" };
const text = "ハナ候補は④馬4。\n◆前5頭（想定順） ④馬4 → ⑧馬8 → ⑦馬7\n他の印①";
const odds = { ...race, horses };
assert.equal(info(text,race,odds).title,"④出走取消\n繰り上げの逃げ候補 ⑧馬8");
assert.equal(info(text,{race_id:"other"},odds), null);
assert.equal(info(text,{...race,uma_ids:{馬4:"24"}},odds), null);
assert.equal(info("別の予想④",race,odds).title,"④出走取消");
horses[2] = parseOdds(row(8,"競走除外","－"))[0];
assert.equal(info(text,race,odds).title,"④出走取消・⑧競走除外\n繰り上げの逃げ候補 ⑦馬7");

// 別のレースへ移った後に届いた旧リクエストで、取消通知もオッズも上書きしない。
async function verifyRequestOrder() {
  const queue = [];
  const state = {raceDetail:{race},oddsRequest:0};
  let count = 0;
  const load = vm.runInNewContext(js.slice(js.indexOf("async function loadOdds("),
    js.indexOf("function demoOdds("))+"\nloadOdds",{
    state, setStatus(){}, summaryLine(){}, renderOdds(){},
    syncWithdrawalNotice(){count++;}, apiGet(){return new Promise(resolve=>queue.push(resolve));},
  });
  const old = load();
  const current = {race_id:"2026123020140509",horses:[]};
  state.raceDetail = {race:current};
  const fresh = load();
  queue[1](current);
  await fresh;
  queue[0](odds);
  await old;
  assert.equal(state.odds,current);
  assert.equal(count,1);
  assert.equal(state.oddsLoading,false);
}
verifyRequestOrder().catch(e=>{console.error(e);process.exitCode=1;});
