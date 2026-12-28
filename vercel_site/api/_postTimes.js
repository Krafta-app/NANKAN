// 発走時刻のない旧予想だけ、開催単位で南関公式の番組表から補う。
const venue = {10: "20", 11: "21", 12: "19", 13: "18"};
const cache = new Map();

function parseProgram(html, program) {
  const times = new Map();
  // キャンペーン情報に入れ子のliがあるので、レース枠の開始タグで区切る。
  for (const item of html.split(/<li\b[^>]*\bnk23_c-block01__list__item\b[^>]*>/i).slice(1)) {
    const id = item.match(/href=["']\/syousai\/(\d{16})\.do["'?]/)?.[1];
    const time = item.match(/<span\b[^>]*\bnk23_c-block01__text\b[^>]*>\s*([01]?\d|2[0-3])[:：]([0-5]\d)\s*<\/span>/i);
    if (id?.startsWith(program) && time) times.set(id, time[1].padStart(2, "0") + ":" + time[2]);
  }
  return times;
}

async function timetable(program) {
  const now = Date.now();
  for (const [key, entry] of cache) if (entry.until <= now) cache.delete(key);
  if (cache.has(program)) return cache.get(program).times;
  const res = await fetch("https://www.nankankeiba.com/program/" + program + ".do", {
    redirect: "error", signal: AbortSignal.timeout(3000),
    headers: {"User-Agent": "Mozilla/5.0", "Accept-Language": "ja"},
  });
  if (!res.ok) return new Map();
  const times = parseProgram(new TextDecoder("shift_jis").decode(await res.arrayBuffer()), program);
  if (times.size) cache.set(program, {times, until: now + 300000});
  return times;
}

async function fillPostTimes(races, load = timetable) {
  const groups = new Map();
  for (const race of races) {
    const id = String(race.race_id || "");
    if (race.post_time || !/^\d{16}$/.test(id) || id.slice(0,8) !== race.date ||
        id.slice(8,10) !== venue[race.place_code] || Number(id.slice(-2)) !== Number(race.race_num)) continue;
    const program = id.slice(0,14);
    if (!groups.has(program)) groups.set(program, []);
    groups.get(program).push(race);
  }
  await Promise.all([...groups].map(async ([program, rows]) => {
    try {
      const times = await load(program);
      for (const race of rows) race.post_time = times.get(String(race.race_id)) || "";
    } catch {
      // 番組表が取得できなくても予想は表示する。
    }
  }));
}
module.exports = { fillPostTimes, parseProgram };
