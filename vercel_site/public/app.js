const SORT_KEY = "nankan_race_sort";
const state = {
  config: null,
  currentDate: "",
  currentPlace: "",
  currentRaceKey: "",
  races: [],
  dates: [],
  places: [],
  raceDetail: null,
  parsed: null,
  notedUmaIds: new Set(),
  stats: null,
  activeTab: "pace",
  odds: null,
  oddsLoading: false,
  oddsRequest: 0,
  oddsSort: "odds",
  fullRaceLoadingKey: "",
  view: "list",                 // "list"（レース一覧）| "race"（予想）
  sortMode: readStoredSortMode(), // race, time, conf
  nerai: {},                    // race_key -> { isTarget, count, ... }
  neraiReq: "",                 // 直近に投げた狙い判定リクエストの識別子（stale判定用）
  neraiTimer: 0,
  neraiTimerKind: "",
  demo: new URLSearchParams(location.search).has("demo"),
};

const els = {};
const PIN_KEY = "nankan_site_pin";

const PLACE_FALLBACK = { "10": "大井", "11": "川崎", "12": "船橋", "13": "浦和" };
const TAB_PANELS = {
  pace: "panelPace",
  stable: "panelStable",
  odds: "panelOdds",
  speed: "panelSpeed",
  index: "panelIndex",
  ai: "panelAi",
  match: "panelMatch",
  memo: "panelMemo",
};

document.addEventListener("DOMContentLoaded", () => {
  cacheElements();
  bindEvents();
  ensureMarkMenu();
  void boot();
});

function cacheElements() {
  for (const id of [
    "statusLine", "pinBox", "pinInput", "refreshButton",
    "dateSelect", "placeSelect", "raceRail", "raceSummary",
    "listView", "raceView", "backToList", "raceViewTitle", "prevRace", "nextRace", "sortByRace", "sortByTime", "sortByConf",
    "panelPace", "panelStable", "panelOdds", "panelSpeed", "panelIndex", "panelAi", "panelMatch", "panelMemo",
  ]) {
    els[id] = document.getElementById(id);
  }
}

function bindEvents() {
  els.refreshButton.addEventListener("click", () => void refreshAll());
  // 開催日/開催を変えたら一覧に留める（特定のレースは自動で開かない）。
  els.dateSelect.addEventListener("change", () => {
    state.currentDate = els.dateSelect.value;
    state.currentRaceKey = "";
    showListView();
    void loadRaces();
  });
  els.placeSelect.addEventListener("change", () => {
    state.currentPlace = els.placeSelect.value;
    state.currentRaceKey = "";
    showListView();
    void loadRaces();
  });
  els.pinInput.value = localStorage.getItem(PIN_KEY) || "";
  els.pinInput.addEventListener("input", () => {
    localStorage.setItem(PIN_KEY, els.pinInput.value.trim());
  });

  document.querySelectorAll("#raceTabs .tab").forEach((button) => {
    button.addEventListener("click", () => showTab(button.dataset.tab));
  });

  els.sortByRace?.addEventListener("click", () => setSortMode("race"));
  els.sortByTime?.addEventListener("click", () => setSortMode("time"));
  els.sortByConf?.addEventListener("click", () => setSortMode("conf"));
  els.backToList?.addEventListener("click", () => backToList());
  els.prevRace?.addEventListener("click", () => moveRace(-1));
  els.nextRace?.addEventListener("click", () => moveRace(1));
  renderSortToggle();
}

/* ------------------------------- views ------------------------------- */
function showListView() {
  state.view = "list";
  delete document.body.dataset.course;
  if (els.listView) els.listView.hidden = false;
  if (els.raceView) els.raceView.hidden = true;
}

function showRaceView() {
  state.view = "race";
  document.body.dataset.course = "ダ";
  if (els.listView) els.listView.hidden = true;
  if (els.raceView) els.raceView.hidden = false;
  window.scrollTo(0, 0);
}

// 予想ビューから一覧へ戻る。時刻連動の枠囲い・メモ印を更新し、直近の発走前レースへスクロール。
function backToList() {
  state.currentRaceKey = "";
  showListView();
  renderRaceBoard();
  setStatus(listStatusText());
  requestAnimationFrame(scrollBoardToUpcoming);
}

function raceNavList() {
  return [...state.races].sort((a, b) => {
    const p = String(a.place_code || a.place_name || "").localeCompare(String(b.place_code || b.place_name || ""), "ja");
    if (p) return p;
    return numVal(a.race_num) - numVal(b.race_num);
  });
}

function raceNavIndex() {
  return raceNavList().findIndex((race) => race.race_key === state.currentRaceKey);
}

function renderRaceNav() {
  if (!els.prevRace || !els.nextRace) return;
  const list = raceNavList();
  const idx = raceNavIndex();
  const prev = idx > 0 ? list[idx - 1] : null;
  const next = idx >= 0 && idx < list.length - 1 ? list[idx + 1] : null;
  els.prevRace.disabled = !prev;
  els.nextRace.disabled = !next;
  els.prevRace.title = prev ? `前レースへ: ${prev.place_name || ""}${prev.race_num ?? ""}R` : "前レースはありません";
  els.nextRace.title = next ? `次レースへ: ${next.place_name || ""}${next.race_num ?? ""}R` : "次レースはありません";
}

function moveRace(direction) {
  const list = raceNavList();
  const idx = raceNavIndex();
  const next = list[idx + direction];
  if (!next) return;
  void loadRace(next.race_key);
}

function setSortMode(mode) {
  const next = ["time", "conf"].includes(mode) ? mode : "race";
  if (state.sortMode === next) return;
  state.sortMode = next;
  writeStoredSortMode(next);
  renderSortToggle();
  renderRaceBoard();
}

function renderSortToggle() {
  for (const [mode, button] of [["race", els.sortByRace], ["time", els.sortByTime], ["conf", els.sortByConf]]) {
    button.classList.toggle("active", mode === state.sortMode);
    button.setAttribute("aria-pressed", String(mode === state.sortMode));
  }
}

function readStoredSortMode() {
  try {
    const mode = localStorage.getItem(SORT_KEY);
    return ["time", "conf"].includes(mode) ? mode : "race";
  } catch { return "race"; }
}

function writeStoredSortMode(value) {
  try { localStorage.setItem(SORT_KEY, value); } catch { /* private mode */ }
}

function listStatusText() {
  const places = new Set(state.races.map((r) => r.place_name || "")).size;
  const races = state.races.length;
  if (!races) return "対象レースなし";
  const completed = state.races.filter((race) => race.has_result).length;
  return `${places}場 ${races}R ／ 結果登録 ${completed}/${races}R`;
}

async function boot() {
  setStatus("設定確認中");
  await loadConfig();
  renderPinState();
  if (!state.config?.configured && !state.demo) {
    renderSetupState();
    return;
  }
  const notesReady = loadAllNotes();
  await loadRaces();
  void notesReady.then(() => {
    if (state.races.length && state.view === "list") renderRaceBoard();
  });
}

async function refreshAll() {
  const notesReady = loadAllNotes();
  await loadRaces(true);
  await notesReady;
  if (state.races.length) renderRaceBoard();
  if (state.raceDetail?.race) void loadOdds();
}

async function loadConfig() {
  if (state.demo) {
    state.config = demoConfig();
    return;
  }
  try {
    state.config = await apiGet("/api/config");
  } catch (err) {
    state.config = { configured: false, memoEnabled: false, memoAuthRequired: false };
    showToast(`設定確認に失敗しました: ${err.message}`);
  }
}

// 全メモを一度だけ取得し、レース一覧のメモ印・評価一覧の太字に使う uma_id 集合を作る。
async function loadAllNotes() {
  try {
    const data = state.demo ? demoNotes("") : await apiGet("/api/notes?query=");
    const ids = new Set();
    for (const note of data.notes || []) {
      const hasText = (note.note_text || "").trim();
      const hasPattern = Object.values(note.pattern || parseJson(note.pattern_json) || {}).some(Boolean);
      if (note.uma_id && (hasText || hasPattern)) ids.add(String(note.uma_id));
    }
    state.notedUmaIds = ids;
  } catch {
    state.notedUmaIds = new Set();
  }
}

async function loadRaces(preserveRace = false) {
  setStatus("レース読込中");
  renderLoading(els.raceRail, "レースを読み込み中");

  try {
    let data;
    if (state.demo) {
      data = demoRaces(state.currentDate, state.currentPlace);
    } else {
      const params = new URLSearchParams();
      if (state.currentDate) params.set("date", state.currentDate);
      if (state.currentPlace) params.set("place_code", state.currentPlace);
      data = await apiGet(`/api/races?${params.toString()}`);
    }

    state.dates = data.dates || [];
    if (state.currentDate && state.dates.length && !state.dates.includes(state.currentDate)) {
      state.currentDate = data.selectedDate || data.latestDate || state.dates[0] || "";
      state.currentRaceKey = "";
      return loadRaces(false);
    }
    if (!state.currentDate && (data.selectedDate || data.latestDate)) state.currentDate = data.selectedDate || data.latestDate;

    state.races = data.races || [];
    state.places = data.places || [];
    state.nerai = {};
    renderFilters();
    renderRaceBoard();
    scheduleNeraiLoad();

    // 更新(refresh)時に予想ビューを見ていて、そのレースが残っていれば継続表示する。
    // それ以外（初回・開催変更）は一覧に留め、特定のレースは自動で開かない。
    const keepRace = preserveRace && state.currentRaceKey
      && state.races.some((race) => race.race_key === state.currentRaceKey);
    if (keepRace) {
      await loadRace(state.currentRaceKey);
    } else {
      state.currentRaceKey = "";
      state.raceDetail = null;
      state.parsed = null;
      showListView();
      setStatus(listStatusText());
      requestAnimationFrame(scrollBoardToUpcoming);
    }
  } catch (err) {
    setStatus("読込エラー");
    renderEmpty(els.raceRail, "レース一覧を取得できません", err.message);
  }
}

async function loadRace(raceKey) {
  // 新しいレース名と直前の隊列・信頼度を同時に表示しない。
  state.raceDetail = null;
  state.parsed = null;
  renderHeavyPanelsLoading();
  state.currentRaceKey = raceKey;
  const listed = state.races.find((race) => race.race_key === raceKey);
  if (els.raceViewTitle && listed) {
    els.raceViewTitle.textContent = `${listed.place_name || ""}${listed.race_num ?? ""}R  ${listed.post_time || ""}  ${raceDisplayName(listed)}`.trim();
  }
  showRaceView();
  renderRaceBoard();
  renderRaceNav();
  setStatus("レース詳細読込中");
  renderLoading(els.raceSummary, "予想を読み込み中");

  state.odds = null;
  state.oddsLoading = false;
  state.oddsRequest++;
  state.fullRaceLoadingKey = "";
  try {
    const data = state.demo ? demoRace(raceKey) : await apiGet(`/api/race?race_key=${encodeURIComponent(raceKey)}&include_page=0`);
    if (state.currentRaceKey !== raceKey) return;
    state.raceDetail = data;
    const detail = data.race;
    if (detail && listed?.post_time) detail.post_time ||= listed.post_time;
    if (listed && detail && listed.generated_at === detail.generated_at &&
        raceConfidence(listed) && !raceConfidence(detail)) {
      const line = listed.eval_list_text.split("\n").find(line => line.startsWith("上位評価の信頼度"));
      const lines = (detail.eval_list_text || "").split("\n");
      lines.splice(lines[1]?.startsWith("最高点") ? 2 : 1, 0, line);
      detail.eval_list_text = lines.join("\n");
    }
    state.parsed = parsePrediction(state.raceDetail);
    renderAllPanels();
    setStatus(summaryLine());
    renderRaceNav();
    void loadOdds();
    void ensureFullRaceForActiveTab();
  } catch (err) {
    if (state.currentRaceKey !== raceKey) return;
    state.raceDetail = null;
    state.parsed = null;
    renderAllPanels();
    renderRaceNav();
    setStatus("読込エラー");
    renderEmpty(els.raceSummary, "レース詳細を取得できません", err.message);
  }
}

async function ensureFullRaceForActiveTab() {
  if (!["pace", "stable", "speed", "index", "ai", "match"].includes(state.activeTab)) return;
  await ensureFullRace();
}

async function ensureFullRace() {
  const raceKey = state.currentRaceKey;
  if (!raceKey || !state.raceDetail?.race || state.demo || state.raceDetail.pageLoaded || state.fullRaceLoadingKey === raceKey) return;
  state.fullRaceLoadingKey = raceKey;
  renderHeavyPanelsLoading();
  try {
    const fullDetail = await apiGet(`/api/race?race_key=${encodeURIComponent(raceKey)}`);
    if (state.currentRaceKey !== raceKey) return;
    if (fullDetail.race) fullDetail.race.post_time ||= state.raceDetail?.race?.post_time;
    state.raceDetail = fullDetail;
    state.parsed = parsePrediction(state.raceDetail);
    renderAllPanels();
    setStatus(summaryLine());
  } catch (err) {
    if (state.currentRaceKey === raceKey) renderHeavyPanelsError(err.message);
  } finally {
    if (state.fullRaceLoadingKey === raceKey) state.fullRaceLoadingKey = "";
  }
}

function renderHeavyPanelsLoading() {
  for (const [tab, id] of Object.entries(TAB_PANELS)) {
    if (["pace", "stable", "speed", "index", "ai", "match"].includes(tab)) renderLoading(els[id], "詳細を読み込み中");
  }
}

function renderHeavyPanelsError(message) {
  renderEmpty(els.panelStable, "厩舎情報を取得できません", message);
  renderEmpty(els.panelPace, "展開を取得できません", message);
  renderEmpty(els.panelSpeed, "指数を取得できません", message);
  renderEmpty(els.panelIndex, "相対評価を取得できません", message);
  renderEmpty(els.panelAi, "出走馬分析を取得できません", message);
  renderEmpty(els.panelMatch, "対戦表を取得できません", message);
}

// ---- data_html から各セクションを取り出し、馬番↔uma_id↔メモ の対応表を作る ----
// 旧予想は、その予想に保存された指数順位と近走明細だけで注目理由を復元する。
function archivedCourseReasons(speedEl, details, race) {
  const distance = String(race.dist || "").replace(/,/g, "");
  if (!race.place_name || !/^\d{3,4}$/.test(distance) || !details || !speedEl) return [];
  const leaders = new Set();
  for (const row of speedEl.querySelectorAll(".speed-index-table tbody tr")) {
    if (row.cells[0]?.textContent.trim() !== "1") continue;
    const match = row.cells[1]?.textContent.match(/\[(\d+)\]/);
    if (match) leaders.add(match[1]);
  }
  const reasons = [];
  for (const block of details.split(/(?=^\[\d+\][^\n]* 騎:)/m)) {
    const horse = block.match(/^\[(\d+)\](.+?) 騎:/);
    if (!horse || !leaders.has(horse[1])) continue;
    const history = block.split("【近走】")[1];
    if (!history) continue;
    const runs = history.split(/(?=^\d{2,4}\.\d{1,2}\.\d{1,2}\s)/m).slice(1, 6);
    for (const run of runs) {
      const track = run.match(/^\S+\s+([^\s\d]+)(\d{3,4})(?=\s|$)/);
      const placing = run.match(/→([123])着/);
      if (track?.[1] !== race.place_name || track[2] !== distance || !placing) continue;
      reasons.push(`注目理由： [${horse[1]}]${horse[2]}　速度指数1位・近5走で${race.place_name}${distance}m ${placing[1]}着`);
      leaders.delete(horse[1]);
      break;
    }
  }
  return reasons;
}

function parsePrediction(detail) {
  const html = detail?.page?.data_html || "";
  const race = detail?.race || {};
  const notes = detail?.notes || {};
  const patterns = detail?.patterns || {};

  const result = {
    evalText: evaluationWithCautions(race),
    evalGradeByUma: evalGradesByUma(race.eval_list_text || ""),
    paceEl: null, speedEl: null, indexEl: null, aiEl: null, matchEl: null,
    umaMap: {},          // umaban -> { name, uma_id, noteText }
    notedUmaban: new Set(),
    markCtx: { markPrefix: `${race.date || ""}_${race.place_name || ""}_`, raceNum: String(race.race_num || "") },
  };
  if (!html) return result;

  const doc = new DOMParser().parseFromString(html, "text/html");
  result.paceEl = doc.querySelector("#tab-pace");
  result.speedEl = doc.querySelector("#tab-speed-index");
  result.indexEl = doc.querySelector("#tab-index");
  result.aiEl = doc.querySelector("#tab-ai");
  result.matchEl = doc.querySelector("#tab-match");

  // 名前 -> uma_id の正規化辞書（出馬表の uma_ids から）
  const byNorm = {};
  for (const [name, umaId] of Object.entries(race.uma_ids || {})) {
    byNorm[normName(name)] = umaId;
  }

  // 出走馬分析の各見出しから 馬番→馬名 を取り、uma_id・メモへ橋渡し。
  if (result.aiEl) {
    for (const header of result.aiEl.querySelectorAll(".horse-header")) {
      const umaban = header.querySelector(".mark-btn")?.dataset.uma;
      if (!umaban) continue;
      const span = header.querySelector("span:not(.mark-btn)") || header;
      const raw = (span.textContent || "").trim();
      const name = raw.replace(/^[①-⑳]/, "").replace(/^\[\d{1,2}\]/, "").split(/[\s　]/)[0];
      const umaId = byNorm[normName(name)] || "";
      const noteText = (notes[umaId]?.note_text || "").trim();
      const hasPattern = Object.values(patterns[umaId] || {}).some(Boolean);
      result.umaMap[umaban] = { name, uma_id: umaId, noteText };
      if (noteText || hasPattern) result.notedUmaban.add(String(umaban));
    }
  }
  if (!result.evalText.includes("注目理由：")) {
    const reasons = archivedCourseReasons(result.speedEl, detail.page.data_text, race);
    if (reasons.length) result.evalText += "\n" + reasons.join("\n");
  }
  return result;
}

function renderFilters() {
  fillSelect(
    els.dateSelect,
    state.dates.map((date) => ({ value: date, label: formatDate(date) })),
    state.currentDate,
  );
  const allPlaces = Object.entries(state.config?.placeByCode || PLACE_FALLBACK).map(([value, label]) => ({ value, label }));
  fillSelect(els.placeSelect, [{ value: "", label: "すべて" }, ...allPlaces], state.currentPlace);
}

function raceHasMemo(race) {
  const ids = Object.values(race.uma_ids || {});
  return ids.some((id) => state.notedUmaIds.has(String(id)));
}

// レース順は各場の同じRを横に揃え、発走順とカバー順は場をまたいで比較する。
function renderRaceBoard() {
  const board = els.raceRail;
  board.className = "race-board";
  if (!state.races.length) {
    renderEmpty(board, "該当レースなし", "Macで予想生成後、Supabaseへ同期されると表示されます。");
    return;
  }
  const grouped = state.sortMode === "race";
  board.classList.add(grouped ? "is-grouped" : "is-flat");
  const grid = document.createElement("div");
  grid.className = "race-grid";
  const places = [...new Set(state.races.map(r => r.place_name))];
  const single = !grouped || places.length === 1;
  grid.classList.toggle("single", single);
  grid.style.setProperty("--places", grouped ? places.length : 1);
  const cell = (cls, text) => {
    const div = document.createElement("div");
    div.className = cls;
    div.textContent = text;
    grid.appendChild(div);
    return div;
  };
  const head = title => {
    const el = cell("track-col-head", title);
    const labels = document.createElement("span");
    labels.textContent = "B以上カバー";
    el.appendChild(labels);
  };
  if (grouped) {
    cell("rg-corner", "R");
    const byPlace = places.map(place => {
      const list = state.races.filter(r => r.place_name === place);
      head(`${place}　発走時刻`);
      return new Map(list.map(r => [Number(r.race_num), r]));
    });
    const nums = [...new Set(state.races.map(r => Number(r.race_num)))].sort((a,b) => a-b);
    for (const num of nums) {
      cell("rg-num", `${num}R`);
      for (const races of byPlace) {
        const race = races.get(num);
        if (race) grid.appendChild(buildRaceRow(race, {showPlace: false}));
        else cell("rg-blank", "");
      }
    }
  } else {
    const timeOrder = state.sortMode === "time";
    head(timeOrder ? "競馬場・発走時刻順" : "競馬場・B以上のカバー度順");
    const races = [...state.races].sort((a,b) => {
      const diff = timeOrder
        ? (postMinutes(a.post_time) ?? Infinity) - (postMinutes(b.post_time) ?? Infinity)
        : confidenceScore(b) - confidenceScore(a);
      return diff || String(a.place_name).localeCompare(String(b.place_name),"ja") || numVal(a.race_num) - numVal(b.race_num);
    });
    for (const race of races) grid.appendChild(buildRaceRow(race, {showPlace: true}));
  }
  board.replaceChildren(grid);
}

// 1レース分の行（netkeiba一覧風）。クリックで予想ビューへ。
function buildRaceRow(race, { showPlace }) {
  const meta = parseRaceMeta(race);
  const active = race.race_key === state.currentRaceKey;
  const memo = raceHasMemo(race);
  const upcoming = isUpcomingRace(race);

  const button = document.createElement("button");
  button.type = "button";
  button.className = [
    "rl-row",
    meta.isSpecial ? "is-special" : "",
    upcoming ? "is-upcoming" : "",
    active ? "active" : "",
    memo ? "has-memo" : "",
  ].filter(Boolean).join(" ");

  const numLabel = escapeHtml(`${race.place_name || ""}${race.race_num ?? "?"}R`);

  // クラスは名前欄に入っているので重複を避け、グレード(重賞/OP/L)のときだけバッジを出す。
  const gradeBadge = (meta.grade && meta.isSpecial && !/[（(](?:Ｇ|G|Jpn)/.test(meta.name))
    ? `<span class="rl-grade grade-${meta.gradeCls}">${escapeHtml(meta.grade)}</span>`
    : "";

  const conf = raceConfidence(race);
  const outlook = paceConfidence(race);
  const confBadge = conf
    ? `<span class="rb-conf ${conf.cls}" title="B以上で3着以内を占める目安。最高点馬の勝率とは別です">${conf.level} ${conf.score}点</span>`
    : "";
  const counts = tierCounts(race);
  let axis = "";
  const warnings = raceCautions(race);
  const noAnchor = !(counts.S || counts.A) && !!(counts.B || counts.C || counts.D || counts.E);
  if (noAnchor) {
    axis = '<span class="rl-axis rl-caution" title="S・A評価なし">軸候補なし</span>';
  } else if (warnings.length) {
    axis = warnings.map(note =>
      `<span class="rl-axis rl-caution" title="${escapeHtml(note)}">${escapeHtml(note.split("（")[0])}</span>`
    ).join("");
  } else if ((counts.S || 0) + (counts.A || 0) === 1) {
    axis = conf?.level === "低"
      ? '<span class="rl-axis rl-axis-pick" title="B以上のカバー度は低く、S・A評価は合計1頭">軸評価</span>'
      : '<span class="rl-axis" title="S・A評価が合計1頭">単独軸</span>';
  }
  const info = state.nerai[race.race_key];
  const neraiBadge = !noAnchor && !warnings.length && info?.isTarget
    ? `<span class="rb-nerai" title="同競馬場での対戦やS/A同士の直接対決に該当する馬が${info.count}頭 → 狙いやすいレース">狙</span>`
    : "";

  const distTxt = `${meta.surface}${meta.dist || ""}${meta.dist ? "m" : ""}`;
  const headTxt = meta.headCount ? `${meta.headCount}頭` : "";
  const resultTxt = race.has_result ? '<span class="rl-done">結果</span>' : "";

  button.title = `${race.place_name}${race.race_num}R　${race.post_time || "時刻未定"}　${meta.name}`;
  button.setAttribute("aria-label", [button.title, distTxt, headTxt, outlook?.line, conf && `B以上カバー ${conf.level} ${conf.score}点`, ...warnings].filter(Boolean).join(" "));
  button.innerHTML = `
    ${showPlace ? `<span class="rl-num">${numLabel}</span>` : ""}
    <span class="rl-time">${escapeHtml(race.post_time || "未定")}${memo ? '<i class="memo-dot" title="メモ有り"></i>' : ""}</span>
    <span class="rl-main">
      <span class="rl-line1"><span class="rl-name">${escapeHtml(meta.name || raceDisplayName(race))}</span>${gradeBadge}</span>
      <span class="rl-line2">
        <span class="rl-dist">${escapeHtml(distTxt)}</span>
        ${headTxt ? `<span class="rl-head">${escapeHtml(headTxt)}</span>` : ""}
        ${resultTxt}${axis}${neraiBadge}
        ${outlook ? `<span class="rl-outlook">${paceSummary(outlook)}</span>` : ""}
      </span>
    </span>
    ${confBadge}
  `;
  button.addEventListener("click", () => void loadRace(race.race_key));
  return button;
}

// いちばん近い「これから」のレースの列が見えるよう横スクロールする。
function scrollBoardToUpcoming() {
  const board = els.raceRail;
  if (!board || state.view !== "list") return;
  const row = board.querySelector(".rl-row.is-upcoming");
  if (!row) { board.scrollLeft = 0; return; }
  board.scrollLeft = Math.max(0, row.offsetLeft - board.offsetLeft + row.offsetWidth - board.clientWidth);
}

// 一覧の表示に要る項目を race から取り出す。
function parseRaceMeta(race) {
  const name = String(race.race_name || "").split("詳細")[0].trim().replace(/\s+/g, " ");
  const course = String(race.course || "");
  const surface = /芝/.test(course) ? "芝" : "ダ";
  const dist = race.dist || (course.match(/\d{3,4}/) || [""])[0];
  const grade = parseRaceGrade(name);
  // 名前が付いた特別・重賞は背景色で強調。単なるクラス条件（Ｃ３(一)等）は平場扱い。
  const isSpecial = !!grade
    || /特別|賞|杯|カップ|記念|ステークス|ダービー|オークス|マイル|オープン|Jpn|Ｇ[ⅠⅡⅢ]/.test(name);
  const headCount = Object.keys(race.grades || {}).length || Object.keys(race.uma_ids || {}).length;
  return { name, surface, dist, grade, gradeCls: grade ? "g" : "", isSpecial, headCount };
}

function parseRaceGrade(name) {
  const norm = (s) => s.replace(/Ⅰ/g, "I").replace(/Ⅱ/g, "II").replace(/Ⅲ/g, "III");
  const s = norm(String(name || ""));
  let m = s.match(/Jpn\s?(III|II|I|[123])/);
  if (m) return `Jpn${m[1].replace("3", "III").replace("2", "II").replace("1", "I")}`;
  m = s.match(/(?:G|Ｇ)\s?(III|II|I|[123])/);
  if (m) return `G${m[1].replace("3", "III").replace("2", "II").replace("1", "I")}`;
  if (/リステッド|[(（]Ｌ[)）]|[(（]L[)）]/.test(s)) return "L";
  if (/オープン|[(（](?:OP|Ｏ?Ｐ)[)）]/.test(s)) return "OP";
  return "";
}

// 予想ビューの見出し等に使うレース名（無ければ距離条件で代替）。
function raceDisplayName(race) {
  const m = parseRaceMeta(race);
  if (m.name) return m.name;
  return `${m.surface}${m.dist || ""}${m.dist ? "m" : ""}`.trim() || "レース";
}

// スマホを開いた日本時間より後（＝これから発走）のレースか。
// 開催日が未来なら全て、過去なら無し、当日は発走時刻で判定する。
function isUpcomingRace(race) {
  const runDate = String(state.currentDate || "");
  const today = jstToday8();
  const pm = postMinutes(race.post_time);
  if (!runDate) return pm !== null && pm >= nowJstMinutes();
  if (runDate > today) return true;
  if (runDate < today) return false;
  return pm !== null && pm >= nowJstMinutes();
}

function postMinutes(text) {
  const m = String(text || "").match(/(\d{1,2})[:：](\d{2})/);
  if (!m) return null;
  return Number(m[1]) * 60 + Number(m[2]);
}

// 日本時間の今日を "YYYYMMDD" で返す（閲覧端末のTZに依存しない）。
function jstToday8() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tokyo", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date()).replace(/-/g, "");
}

function nowJstMinutes() {
  const parts = new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(new Date());
  const h = Number(parts.find((p) => p.type === "hour")?.value ?? "0");
  const mi = Number(parts.find((p) => p.type === "minute")?.value ?? "0");
  return h * 60 + mi;
}

function numVal(value) {
  const n = parseInt(String(value ?? ""), 10);
  return Number.isFinite(n) ? n : 999;
}

/* --------------------------- 信頼度・狙い判定 --------------------------- */
function raceConfidence(race) {
  const match = (race.eval_list_text || "").match(/^上位評価の信頼度\s*([高中低])（(\d{1,3})点）/m);
  if (!match || Number(match[2]) > 100) return null;
  return { level: match[1], score: Number(match[2]), cls: { 高: "conf-high", 中: "conf-mid", 低: "conf-low" }[match[1]] };
}

// 保存した予測だけを使う。旧レースと新馬は未判定のままにする。
function paceConfidence(race) {
  const match = (race?.eval_list_text || "").match(/^展開信頼度　ペース ([HMS])・([高中低])　逃げ (優勢|混戦|保留)$/m);
  if (!match) return null;
  const [line, band, level, lead] = match;
  return { line, band, level, lead, speed: {H:"速め", M:"標準", S:"遅め"}[band] };
}

function paceSummary(info) {
  if (!info) return "";
  const { band, level, lead } = info;
  const tone = { 高:"strong", 中:"medium", 低:"weak" }[level];
  return `<span class="outlook-pair"><span>ペース <b>${band}</b></span><span class="outlook-${tone}">信頼度 ${level}</span></span>` +
    `<span class="outlook-lead">逃げ <b>${lead}</b></span>`;
}

function paceGuide(info) {
  const { level, lead, speed } = info;
  const paceText = {
    高:"標準からの差が大きい予想です。過去の一致率は74.9%（194/259戦）。",
    中:"3つの予測が一致し、分類モデルの支持もあります。過去の一致率は56.5%（121/214戦）。",
    低:"強い裏付けがないため、流れが変わる余地があります。過去の一致率は42.9%（278/648戦）。"
  }[level];
  const leadText = {
    優勢:"逃げ候補が他馬をリード。過去の先頭的中率は64.5%（280/434戦）。",
    混戦:"先頭が入れ替わる可能性があります。過去の先頭的中率は49.1%（322/656戦）。",
    保留:"逃げ候補の比較に必要な過去走が不足しています。"
  }[lead];
  return `<summary><strong>展開</strong>${paceSummary(info)}</summary>
    <div class="outlook-body"><p><b>ペースは${speed}</b>　${paceText}</p>
    <p><b>逃げは${lead}</b>　${leadText}</p>
    <small>南関4場の2026年7月1日〜12月25日を集計。前半3区間の時計と最初のコーナーの先頭で判定。数値は各区分の過去実績です。</small></div>`;
}


function confidenceScore(race) {
  return raceConfidence(race)?.score ?? -1;
}

// grades(馬名→tier) から S/A/B… の頭数を数える。無ければ eval_list_text から拾う。
function tierCounts(race) {
  const counts = {};
  const grades = race?.grades || {};
  const vals = Object.values(grades);
  if (vals.length) {
    for (const t of vals) {
      const r = String(t || "").trim().charAt(0).toUpperCase();
      if (/[SABCDEFG]/.test(r)) counts[r] = (counts[r] || 0) + 1;
    }
    if (Object.keys(counts).length) return counts;
  }
  const text = String(race?.eval_list_text || "").split("\n")[0];
  const re = /([SABCDEFG])((?:\s*\[\d{1,2}\])+)/g;
  let m;
  while ((m = re.exec(text))) {
    const n = (m[2].match(/\[\d{1,2}\]/g) || []).length;
    counts[m[1]] = (counts[m[1]] || 0) + n;
  }
  return counts;
}

// 保存済みの予想も発走前の評価欄だけで判定。race_confidence.race_cautions と共通。
function raceCautions(race) {
  if (!["浦和", "大井"].includes(race.place_name)) return [];
  const text = race.eval_list_text || "";
  const stored = text.match(/^予想判断　(.+)$/m);
  if (stored) return stored[1].split("／");
  const conf = raceConfidence(race);
  const leader = text.match(/^最高点 \[(\d+)\].*（次点と(\d+)点差）/m);
  const tied = /^最高点（同点）/m.test(text);
  if (!conf || (!leader && !tied)) return [];
  const grades = evalGradesByUma(text.split("\n")[0]);
  const gap = tied ? 0 : Number(leader[2]);
  const notes = [];
  if (gap > 0 && ["B","C","D","E"].includes(grades[leader[1]])) {
    notes.push("軸再考（最高点馬がB以下）");
  } else if (gap <= 4) {
    notes.push(`1着固定注意（${gap ? `次点と${gap}点差` : "首位同点"}）`);
  } else if (conf.level === "高") {
    notes.push("1着固定注意（B以上の層が厚い）");
  }
  if (Object.keys(grades).length >= 12 && conf.level === "低") {
    const label = race.place_name === "大井" ? "三連複見送り候補" : "相手難";
    notes.push(`${label}（12頭以上・B以上のカバー度低）`);
  }
  return notes;
}

function evaluationWithCautions(race) {
  const lines = (race.eval_list_text || "").split("\n");
  const i = lines.findIndex(line => line.startsWith("上位評価の信頼度"));
  if (i >= 0) {
    const notes = raceCautions(race);
    if (notes.length && !lines.some(line => line.startsWith("予想判断　"))) {
      lines.splice(i + 1, 0, "予想判断　" + notes.join("／"));
    }
    lines[i] = lines[i].replace("上位評価の信頼度", "B以上のカバー度");
  }
  return lines.join("\n");
}

// 「狙」判定を /api/nerai から取得し、一覧のバッジへ反映する。
function scheduleNeraiLoad() {
  if (state.neraiTimer) {
    if (state.neraiTimerKind === "idle" && window.cancelIdleCallback) window.cancelIdleCallback(state.neraiTimer);
    else clearTimeout(state.neraiTimer);
    state.neraiTimer = 0;
    state.neraiTimerKind = "";
  }
  const run = () => {
    state.neraiTimer = 0;
    state.neraiTimerKind = "";
    void loadNerai();
  };
  if (window.requestIdleCallback) {
    const idleId = window.requestIdleCallback(run, { timeout: 1800 });
    state.neraiTimer = idleId;
    state.neraiTimerKind = "idle";
    return;
  }
  state.neraiTimer = setTimeout(run, 900);
  state.neraiTimerKind = "timeout";
}

async function loadNerai() {
  const date = state.currentDate;
  const place = state.currentPlace;
  const reqId = `${date}|${place}`;
  state.neraiReq = reqId;
  if (!date || state.demo) { state.nerai = {}; return; }
  try {
    const params = new URLSearchParams({ date });
    if (place) params.set("place_code", place);
    const data = await apiGet(`/api/nerai?${params.toString()}`);
    if (state.neraiReq !== reqId) return; // 開催が切り替わっていたら破棄
    state.nerai = data.nerai || {};
    if (state.view === "list") renderRaceBoard();
  } catch {
    if (state.neraiReq === reqId) state.nerai = {};
  }
}

// 保存済み予想では当時の隊列グループだけを使い、同じ組の内外を枠順で読む。
function savedPaceRelations(text, horses) {
  const formation = text.match(/◆想定隊列順[:：][ \t]*\n([^\n]+)/);
  if (!formation) return "";
  const groups = formation[1].trim().split(/\s+/);
  if (!groups.every((group) => /^[①-⑳](?:,[①-⑳])*$/.test(group))) return "";
  const labels = (mark) => mark + (horses[mark.codePointAt(0) - 0x245f]?.name || "");
  const marks = groups.flatMap((group) => group.split(","));
  const candidates = groups.find((group) => group.split(",").includes(marks[1]));
  const secondGroup = candidates?.split(",").filter((mark) => mark !== marks[0]) || [];
  const runnerUp = secondGroup.length >= 2
    ? `番手争いは${secondGroup.map(labels).join("・")}。\n`
    : "";
  return runnerUp + groups.map((group, i) => {
    const marks = group.split(",").sort();
    const [inner, ...outer] = marks.map(labels);
    const location = i === 0 ? "先頭の組" : `前から${i + 1}組目`;
    if (!outer.length) return `${location}は${inner}。`;
    return `${location}は${inner}の外に${outer.join("、その外に")}が並ぶ想定。`;
  }).join("\n");
}

// 各列の最内馬の発走枠を基に、外寄りの組がすべてラチ沿いに見えるのを防ぐ。
function positionFormationLanes(figure, fieldSize) {
  if (!figure || !fieldSize) return;
  for (const chip of figure.querySelectorAll(".pace-runner:first-child")) {
    const gate = Number(chip.dataset.number);
    const lane = Math.min(2, Math.floor((gate - 0.5) * 3 / fieldSize));
    chip.parentElement.style.paddingBottom = `calc(${lane} * (clamp(24px, 6vw, 34px) + 3px))`;
  }
}

function withdrawalInfo(text, race, odds) {
  if (!race?.race_id || String(race.race_id) !== String(odds?.race_id)) return null;
  const removed = (odds.horses || []).filter(h => h.withdrawal &&
    (!race.uma_ids?.[h.name] || String(race.uma_ids[h.name]) === String(h.uma_id)));
  if (!removed.length) return null;
  const numbers = new Set(removed.map(h => Number(h.umaban)));
  const line = String(text || "").match(/^◆前5頭[^\n]*/m)?.[0] || "";
  const order = Array.from(line.matchAll(/([①-⑳])([^\s→]+)/g), m => ({
    n: m[1].charCodeAt(0) - 0x245f, label: m[0],
  }));
  const next = numbers.has(order[0]?.n) && order.find(h => !numbers.has(h.n));
  const changes = removed.map(h => String.fromCharCode(0x245f + Number(h.umaban)) + h.withdrawal);
  return { numbers, title: changes.join("・") + (next ? "\n繰り上げの逃げ候補 " + next.label : "") };
}

function syncWithdrawalNotice() {
  const panel = els.panelPace;
  if (!panel) return;
  panel.querySelector(".withdrawal-note")?.remove();
  const info = withdrawalInfo(state.raceDetail?.page?.data_text, state.raceDetail?.race, state.odds);
  for (const chip of panel.querySelectorAll(".pace-runner[data-number]")) {
    chip.classList.toggle("withdrawn", !!info?.numbers.has(Number(chip.dataset.number)));
  }
  const guide = panel.querySelector(".outlook-guide");
  if (guide) guide.hidden = !!info;
  if (!info || !panel.querySelector("pre")) return;
  const note = document.createElement("div");
  note.className = "withdrawal-note";
  note.setAttribute("role", "status");
  const title = document.createElement("strong");
  title.textContent = info.title;
  note.append(title, "以下は出走変更前の予想です。ペース・信頼度は再計算していません。");
  panel.prepend(note);
}

function renderPace() {
  const panel = els.panelPace;
  renderSection(panel, state.parsed?.paceEl, "展開");
  positionFormationLanes(panel.querySelector(".corner-formation"), Object.keys(state.raceDetail?.race?.grades || {}).length);
  const pre = panel.querySelector("pre");
  if (!pre) return;
  const info = paceConfidence(state.raceDetail.race);
  if (info) {
    const guide = document.createElement("details");
    guide.className = "outlook-guide";
    guide.innerHTML = paceGuide(info);
    panel.prepend(guide);
    for (const node of pre.childNodes) {
      if (node.nodeType === Node.TEXT_NODE && node.textContent.includes(info.line)) {
        node.textContent = node.textContent.replace(info.line + "\n\n", "").replace(info.line, "");
      }
    }
  }
  syncWithdrawalNotice();
  const relations = savedPaceRelations(state.parsed.paceEl.textContent, state.parsed.umaMap || {});
  if (!relations) return;
  // 既存の印ボタンと談話を保持したまま、旧隊列の直前に読み方を挿入する。
  for (const node of pre.childNodes) {
    if (node.nodeType === Node.TEXT_NODE && node.textContent.includes("◆想定隊列順")) {
      node.textContent = node.textContent.replace("◆想定隊列順", `◆序盤の位置取り（保存時の隊列と枠順から推定）\n${relations}\n\n◆想定隊列順`);
      break;
    }
  }
}

function stableRows(text) {
  const rows = [];
  const pattern = /^\[(\d{1,2})\]([^\s]+)[^\n]*\n話:([^\n]*)/gm;
  for (const [,num,name,raw] of String(text||"").matchAll(pattern)) {
    const note = raw.trim();
    const has = !["","なし","コメントなし","-"].includes(note);
    rows.push({num,name,has,comment:has ? raw : "未収録"});
  }
  return rows;
}
function renderStable() {
  const panel=els.panelStable;
  if(!panel) return;
  const detail=state.raceDetail;
  if(!detail?.pageLoaded) return renderEmpty(panel,"厩舎・結果","レース詳細の読み込みをお待ちください。");
  const rows=stableRows(detail.page?.data_text);
  if(!rows.length) return renderEmpty(panel,"厩舎情報なし","この保存版には馬別の談話欄がありません。");
  const results=new Map((detail.results||[]).map(r=>[String(r.umaban),r.finish_rank]));
  const intro=document.createElement("p");
  intro.className="stable-intro";
  intro.textContent="談話の記載 "+rows.filter(r=>r.has).length+" / "+rows.length+"頭　｜　"+(results.size?"確定着順":detail.resultsAvailable===false?"結果取得エラー":"結果未登録");
  const table=document.createElement("table");
  table.className="stable-table";
  function line(values,header=false){
    const tr=table.insertRow();
    for(const value of values){
      const cell=document.createElement(header?"th":"td");
      cell.textContent=value;
      tr.appendChild(cell);
    }
    return tr;
  }
  line(["馬番・馬名","厩舎コメント（原文）","着順"],true);
  for (const row of rows) {
    const rank=results.get(row.num);
    const tr=line([row.num+" "+row.name,row.comment,rank?rank+"着":"—"]);
    const button=document.createElement("button");
    button.className="stable-link";
    button.type="button";
    button.textContent=tr.cells[0].textContent;
    button.addEventListener("click",()=>{
      showTab("ai");
      const header=[...els.panelAi.querySelectorAll(".horse-header")].find(h=>h.querySelector(".mark-btn")?.dataset.uma===row.num);
      (header || els.panelAi).scrollIntoView({block:"start"});
    });
    tr.cells[0].replaceChildren(button);
    if(rank && rank<=3) tr.classList.add("placed");
  }
  const help=document.createElement("p");
  help.className="stable-help";
  help.textContent="軸馬はS・Aのうち最高ランクから選び、該当馬がいない場合は見送ります。談話の先頭が◎なら＋3点、△なら−3点、その他は補正なし。能力ランクと最高点は変わりません。馬名を押すと「出走馬分析」に移動します。";
  panel.replaceChildren(intro,table,help);
}

function renderAllPanels() {
  renderStable();
  renderEval();
  renderPace();
  renderOdds();
  renderSpeed();
  renderSection(els.panelIndex, state.parsed?.indexEl, "相対評価");
  renderAi();
  renderSection(els.panelMatch, state.parsed?.matchEl, "対戦表");
  renderMemo();
}

// 指数は予想時点の値を保持し、結果取得後だけ実着順を右端へ足して検証しやすくする。
function renderSpeed() {
  const panel = els.panelSpeed;
  renderSection(panel, state.parsed?.speedEl, "指数");
  const table = panel?.querySelector(".speed-index-table");
  if (!table) return;
  // 保存済みHTMLも新しい「指数・最高指数・コース指数」の並びへ揃える。
  let headers = Array.from(table.querySelectorAll("thead th"));
  const raceIndexColumn = headers.findIndex((th) => (th.textContent || "").trim() === "レース内");
  if (raceIndexColumn >= 0) {
    for (const row of table.querySelectorAll("tr")) {
      row.children[raceIndexColumn]?.remove();
    }
  }
  headers = Array.from(table.querySelectorAll("thead th"));
  for (const th of table.querySelectorAll("thead th")) {
    const label = (th.textContent || "").trim();
    if (label === "今の指数") th.textContent = "指数";
    if (["同場同距離最高", "同場同距離"].includes(label)) th.textContent = "コース指数";
    if (label === "近走") th.textContent = "取得走";
    if (label === "最良走") th.textContent = "最高指数の走り";
  }
  headers = Array.from(table.querySelectorAll("thead th"));
  if (!headers.some((th) => (th.textContent || "").trim() === "最高指数")) {
    const courseColumn = headers.findIndex((th) => (th.textContent || "").trim() === "コース指数");
    const insertAt = courseColumn >= 0 ? courseColumn : 3;
    for (const row of table.querySelectorAll("tr")) {
      const cell = document.createElement(row.closest("thead") ? "th" : "td");
      cell.textContent = row.closest("thead") ? "最高指数" : "-";
      row.insertBefore(cell, row.children[insertAt] || null);
    }
  }
  headers = Array.from(table.querySelectorAll("thead th"));

  // 指数欄は今回採用する枠側だけを表示し、反対側の数値は保存済みHTMLでも隠す。
  for (const basis of table.querySelectorAll("tbody .speed-draw-basis")) {
    const side = (basis.textContent || "").match(/今回(?:の)?(内|外)側/);
    basis.textContent = side ? `今回${side[1]}側` : "今回枠側";
  }

  // 最高指数とコース指数は独立して上位3頭を太字にする。
  const markTop3 = (label) => {
    const column = headers.findIndex((th) => (th.textContent || "").trim() === label);
    if (column < 0) return;
    const values = Array.from(table.querySelectorAll("tbody tr"))
      .map((row, order) => {
        const cell = row.children[column];
        const match = (cell?.textContent || "").match(/-?\d+(?:\.\d+)?/);
        return { cell, order, value: match ? Number(match[0]) : Number.NaN };
      })
      .filter((item) => item.cell && Number.isFinite(item.value))
      .sort((a, b) => (b.value - a.value) || (a.order - b.order));
    for (const item of values.slice(0, 3)) item.cell.classList.add("speed-top3");
  };
  markTop3("最高指数");
  markTop3("コース指数");

  const head = table.querySelector("thead tr");
  if (head) {
    const th = document.createElement("th");
    th.textContent = "結果";
    head.appendChild(th);
  }
  const horses = state.raceDetail?.horses || [];
  for (const row of table.querySelectorAll("tbody tr")) {
    const umaMatch = (row.textContent || "").match(/\[(\d{1,2})\]/);
    const umaban = umaMatch ? Number(umaMatch[1]) : 0;
    const horse = horses.find((item) => Number(item.umaban || 0) === umaban);
    const td = document.createElement("td");
    const finish = Number(horse?.finish_rank || 0);
    td.textContent = finish > 0 ? `${finish}着` : "-";
    if (finish > 0 && finish <= 3) td.className = "speed-result-hit";
    row.appendChild(td);
  }
}

// 南関公式の単勝・複勝オッズをサーバー関数(/api/odds)経由で取得。人気は単勝昇順で導出。
async function loadOdds() {
  const request = ++state.oddsRequest;
  const race = state.raceDetail?.race;
  const raceId = race?.race_id ? String(race.race_id) : "";
  if (!/^\d{16}$/.test(raceId) || state.demo) {
    state.odds = state.demo ? { horses: demoOdds() } : null;
    renderOdds();
    setStatus(summaryLine());
    return;
  }
  state.oddsLoading = true;
  setStatus(summaryLine());
  renderOdds();
  let data;
  try {
    data = await apiGet(`/api/odds?race_id=${encodeURIComponent(raceId)}`);
  } catch (err) {
    data = { error: err.message };
  }
  if (request !== state.oddsRequest || raceId !== String(state.raceDetail?.race?.race_id)) return;
  state.oddsLoading = false;
  // 一時的な取得失敗で確認済みの取消を取り消さない。
  if (!data.error || !state.odds?.horses?.some(h => h.withdrawal)) state.odds = data;
  renderOdds();
  syncWithdrawalNotice();
  setStatus(summaryLine());
}

function demoOdds() {
  return [
    { umaban: 1, name: "サンプルスター", tanshou: 3.2, fukushou: "1.3-1.9", ninki: 2 },
    { umaban: 2, name: "ミナミノライト", tanshou: 2.1, fukushou: "1.1-1.4", ninki: 1 },
    { umaban: 3, name: "カワサキロード", tanshou: 8.4, fukushou: "2.1-3.6", ninki: 3 },
    { umaban: 4, name: "ウラワノカゼ", tanshou: 21.0, fukushou: "3.9-6.8", ninki: 4 },
  ];
}

function renderOdds() {
  const panel = els.panelOdds;
  if (!panel) return;
  if (!state.raceDetail?.race) {
    renderEmpty(panel, "オッズなし", "レースを選んでください。");
    return;
  }
  if (state.oddsLoading) {
    renderLoading(panel, "オッズを取得中");
    return;
  }
  const data = state.odds;
  if (!data || data.error) {
    renderEmpty(panel, "オッズ取得不可", data?.error || "発売前、または取得に失敗しました。↻で再取得できます。");
    return;
  }
  const horses = oddsRowsWithContext(data);
  if (!horses.length) {
    renderEmpty(panel, "オッズなし", "オッズ表を取得できませんでした。");
    return;
  }
  // 並び替え: 馬番=昇順 / 単勝=低い順(人気順、欠損は末尾)。
  const sortKey = state.oddsSort === "odds" ? "odds" : "umaban";
  horses.sort((a, b) => {
    if (sortKey === "odds") {
      const ao = a.tanshou == null ? Infinity : a.tanshou;
      const bo = b.tanshou == null ? Infinity : b.tanshou;
      if (ao !== bo) return ao - bo;
      return a.umaban - b.umaban;
    }
    return a.umaban - b.umaban;
  });
  const fetched = data.fetched_at ? shortDateTime(data.fetched_at) : "";
  const rows = horses
    .map((h) => {
      const tan = h.tanshou != null ? `${h.tanshou.toFixed(1)}` : "－";
      const nin = h.ninki ? `${h.ninki}` : "－";
      const hot = h.tanshou != null && h.tanshou < 10 ? " odds-fav" : "";
      const watch = h.tier === "A" && [2, 3].includes(Number(h.ninki)) && h.tanshou >= 5;
      const gap = ["S", "A"].includes(h.tier) && h.ninki >= 4 && h.tanshou > 0;
      const oddsLabel = watch ? "注目" : gap ? "評価差" : "";
      const oddsStyle = watch ? "background:#d1f3e5;color:#08533a" : "background:#ffedbc;color:#653900";
      const tierChip = h.tier
        ? `<span class="odds-tier tier-${tierClass(h.tier)}">${escapeHtml(h.tier)}</span>`
        : "";
      return `<tr class="${hot.trim()}">
        <td class="odds-uma">${escapeHtml(String(h.umaban))}</td>
        <td class="odds-name"><span class="odds-name-txt">${escapeHtml(h.name || "")}</span>${tierChip}</td>
        <td class="odds-tan"${oddsLabel ? ` style="${oddsStyle}"` : ""}>${escapeHtml(h.withdrawal || tan)}${oddsLabel ? `<small style="display:block;font-size:10px">${oddsLabel}</small>` : ""}</td>
        <td class="odds-nin">${escapeHtml(nin)}${h.ninki ? '<span class="odds-nin-suffix">人気</span>' : ""}</td>
        <td class="odds-fuku">${escapeHtml(h.fukushou || "－")}</td>
      </tr>`;
    })
    .join("");
  const umaSort = sortKey === "umaban" ? " is-sorted" : "";
  const oddsSort = sortKey === "odds" ? " is-sorted" : "";
  panel.innerHTML = `
    <div class="odds-wrap">
      <div class="odds-head">
        <strong>単勝・複勝オッズ</strong>
        <span class="odds-meta">${fetched ? `${escapeHtml(fetched)} 時点` : ""}<button class="odds-refresh" type="button" id="oddsRefreshBtn" title="オッズ再取得">↻</button></span>
      </div>
      <div style="font-size:12px;line-height:1.5;padding:6px 10px"><b style="color:#08533a;background:#d1f3e5">注目</b> A評価・2〜3番人気・単勝5倍以上<br><b style="color:#653900;background:#ffedbc">評価差</b> S・A評価・4番人気以下<br>人気は表示オッズ順。過去の最終オッズから選んだ参考条件で、発売中は変動します。</div>
      <table class="odds-table">
        <thead><tr>
          <th class="odds-sortable${umaSort}" data-sort="umaban" role="button" tabindex="0" title="馬番順に並び替え">馬番${umaSort ? " ▲" : ""}</th>
          <th class="odds-name">馬名 / 評価</th>
          <th class="odds-sortable${oddsSort}" data-sort="odds" role="button" tabindex="0" title="単勝オッズ(人気)順に並び替え">単勝${oddsSort ? " ▲" : ""}</th>
          <th>人気</th>
          <th>複勝</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p class="odds-note">南関公式の暫定オッズ（発売中は変動）。単勝10倍未満を強調。見出しの馬番/単勝で並び替え。↻またはレース再選択で更新。</p>
    </div>`;
  const btn = panel.querySelector("#oddsRefreshBtn");
  if (btn) btn.addEventListener("click", () => void loadOdds());
  for (const th of panel.querySelectorAll(".odds-sortable")) {
    const apply = () => { state.oddsSort = th.dataset.sort; renderOdds(); };
    th.addEventListener("click", apply);
    th.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); apply(); } });
  }
}

function oddsRowsWithContext(data = state.odds) {
  return ((data && !data.error ? data.horses : []) || []).map((horse) => ({
    ...horse,
    tier: oddsTierForHorse(horse),
  }));
}

// オッズ表示用: 馬番/馬名から総合評価tierを引く。
function oddsTierForHorse(horse) {
  const byUma = new Map();
  const byName = new Map();
  const horses = state.raceDetail?.horses || [];
  for (const h of horses) {
    if (h.umaban != null && h.tier) byUma.set(Number(h.umaban), h.tier);
    if (h.name && h.tier) byName.set(normName(h.name), h.tier);
  }
  for (const [name, tier] of Object.entries(state.raceDetail?.race?.grades || {})) {
    if (name && tier) byName.set(normName(name), tier);
  }
  const umaKey = Number(horse?.umaban);
  if (Number.isFinite(umaKey) && byUma.has(umaKey)) return byUma.get(umaKey);
  return byName.get(normName(horse?.name)) || "";
}

function tierClass(tier) {
  const rank = String(tier || "").trim().slice(0, 1).toUpperCase();
  if (["S", "A", "B", "C", "D", "E"].includes(rank)) return rank.toLowerCase();
  return "low";
}

// 保存済みの予想も、本文を変えずに要点と補足に分ける。
function evaluationGroups(lines, picks) {
  const main = [], reasons = [], form = [];
  const shared = new Map();
  const leader = lines.find(line => line.startsWith("最高点 "));
  const same = picks.length === 1 && !!leader?.startsWith("最高点 [" + picks[0].n + "]");
  const noAnchor = lines.some(line => line.startsWith("軸候補なし"));
  const cautions = new Set();
  const delta = pick => pick.adjustment > 0 ? "◎＋3" : pick.adjustment < 0 ? "△−3" : "";
  if (picks.length) {
    const label = picks.length > 1 ? "軸馬候補（同点）" : "軸馬";
    const summary = picks.map(p => {
      const extra = !same && delta(p) ? "（" + delta(p) + "）" : "";
      return "[" + p.n + "]" + p.name + " " + p.axisScore + "点" + extra;
    });
    main.push(label + " " + summary.join(" ／ "));
  }
  for (const line of new Set(lines)) {
    const reason = line.match(/^([SABCDE]判定根拠)\s*((?:\[\d+\])+)\s*(.+)$/);
    if (reason) {
      const [, label, nums, why] = reason;
      const key = label + " " + why;
      if (!shared.has(key)) shared.set(key, {label, why, nums: new Set()});
      for (const num of nums.match(/\[\d+\]/g)) shared.get(key).nums.add(num);
    } else if (/^(判定区分|最終評価首位|中央・地方交流|\[\d+\]\s*点数判定)/.test(line)) {
      reasons.push(line);
    } else if (/^(🕰|⚡|叩2|注目理由|調教相手候補)/.test(line)) {
      form.push(line);
    } else if (line.startsWith("B以上のカバー度")) {
      const [summary, details] = line.split(/　(.+)/);
      main.push(summary);
      if (details) reasons.push("カバー度の内訳　" + details);
    } else if (/^予想判断\s/.test(line)) {
      const notes = line.replace(/^予想判断\s+/, "").replace(/（[^）]*）/g, "");
      for (const note of notes.split("／")) {
        if (note && !(noAnchor && note === "軸再考")) cautions.add(note);
      }
      if (notes.includes("軸再考") || line.includes("（")) reasons.push(line);
    } else if (line.startsWith("軸候補なし")) {
      if (line !== "軸候補なし") reasons.push(line);
    } else if (line === leader && same) {
      // 軸と最高点が一致する場合、馬名と印ボタンを重ねない。
      const extra = delta(picks[0]) ? "　軸補正 " + delta(picks[0]) : "";
      main.splice(1, 0, line.replace(/^最高点 \[\d+\].*? (?=-?\d+点)/, "最高点 ") + extra);
    } else {
      main.push(line);
    }
  }
  if (noAnchor || cautions.size) {
    const title = noAnchor ? "軸候補なし" : "予想判断";
    main.push([title, ...cautions].join("　"));
  }
  for (const {label, nums, why} of shared.values()) {
    // 点数からランクが変わった説明と同じ場合は、変更前後のみを残す。
    for (const [index, line] of reasons.entries()) {
      if (nums.has(line.split(/\s/)[0]) && line.includes("点数判定") && line.endsWith("（" + why + "）")) {
        reasons[index] = line.slice(0, -why.length - 2);
      }
    }
    reasons.push(label + "　" + [...nums].join("") + " " + why);
  }
  return {main, reasons, form, same};
}

// 評価一覧を左カラムに常設表示。各馬番に予想印（◎○▲…）ボタンを付ける。
function renderEval() {
  const parsed = state.parsed;
  const race = state.raceDetail?.race;
  if (!race) {
    renderEmpty(els.raceSummary, "レース未選択", "日付と競馬場を選んでください。");
    return;
  }
  const text = parsed?.evalText || "";
  if (!text) {
    renderEmpty(els.raceSummary, "評価一覧なし", "予想の評価一覧が保存されていません。");
    return;
  }
  const noted = parsed.notedUmaban;
  const wrap = document.createElement("div");
  wrap.className = "eval-panel";

  const lines = text.split("\n")
    .map((line) => line.replace(/^【(?:総合評価|評価一覧)】\s*/, ""))
    .filter(line => !line.startsWith("展開信頼度　"))
    .map(filterEvalChokyoLine)
    .filter((line) => line.trim());
  const tiers = tierCounts(race);
  const noAnchor = !(tiers.S || tiers.A) && !!(tiers.B || tiers.C || tiers.D || tiers.E);
  const picks = noAnchor ? [] : state.raceDetail.axis || [];
  if (noAnchor && !lines.some(line => line.startsWith("軸候補なし"))) {
    lines.splice(1, 0, "軸候補なし　S・A評価なし");
  }
  const heading = document.createElement("div");
  heading.className = "eval-head";
  heading.innerHTML = "<strong>総合評価</strong><span>＋で印を設定</span>";
  if (Object.keys(parsed.umaMap).length) heading.lastChild.append("　馬番で分析へ");
  wrap.appendChild(heading);
  // 評価行だけをランク別に分ける。注記中の馬番は元の行に残す。
  if (/^(?:[SABCDE](?:\[\d+\])+\s*)+$/.test(lines[0])) {
    for (const [, grade, nums] of lines.shift().matchAll(/([SABCDE])((?:\[\d+\])+)/g)) {
      const row = document.createElement("div");
      row.className = "eval-rank-row";
      row.innerHTML = `<b class="rank-${grade}">${grade}</b><span class="eval-rank-items">${evalLineHtml(nums, noted)}</span>`;
      wrap.appendChild(row);
    }
  }
  const groups = evaluationGroups(lines, picks);
  function addLine(parent, line) {
    const row = document.createElement("div");
    row.className = "eval-line";
    if (line.startsWith("最高点")) row.classList.add(groups.same ? "axis-score" : "score-leader");
    if (/^(予想判断\s|軸候補なし)/.test(line)) row.classList.add("rl-caution");
    if (line.startsWith("軸馬")) row.classList.add("axis-pick");
    if (line.startsWith("D評価再確認")) row.classList.add("oi-review");
    row.innerHTML = evalLineHtml(line, noted);
    parent.appendChild(row);
  }
  for (const line of groups.main) addLine(wrap, line);

  // 詳細の遅延読み込み・メモ更新で再描画しても、同じレースなら開いたままにする。
  const previous = els.raceSummary.querySelector(".eval-panel");
  wrap.dataset.race = race.race_key || state.currentRaceKey;
  for (const [id, title] of [["reasons", "判定の内訳"], ["form", "調教・速度・注目馬"]]) {
    if (!groups[id].length) continue;
    const section = document.createElement("details");
    section.className = "eval-details";
    section.dataset.section = id;
    if (previous?.dataset.race === wrap.dataset.race) {
      section.open = !!previous.querySelector('[data-section="' + id + '"][open]');
    }
    const summary = document.createElement("summary");
    summary.textContent = title;
    section.appendChild(summary);
    for (const line of groups[id]) addLine(section, line);
    wrap.appendChild(section);
  }

  if (noted.size) {
    const legend = document.createElement("div");
    legend.className = "eval-legend";
    legend.innerHTML = `<strong>太字の馬番</strong>＝メモ登録あり（${noted.size}頭）`;
    wrap.appendChild(legend);
  }

  for (const chip of wrap.querySelectorAll(".eval-chip")) {
    const num = chip.querySelector(".mark-btn").dataset.uma;
    const info = parsed.umaMap[num];
    if (!info) continue;
    const jump = document.createElement("button");
    jump.type = "button";
    jump.className = "horse-jump";
    jump.title = `${num}番 ${info.name}の出走馬分析`;
    jump.setAttribute("aria-label", jump.title);
    jump.appendChild(chip.lastChild);
    if (chip.closest(".eval-rank-row")) jump.firstChild.textContent = num;
    chip.appendChild(jump);
    jump.addEventListener("click", () => {
      showTab("ai");
      const header = els.panelAi.querySelector(`.horse-header .mark-btn[data-uma="${num}"]`)?.closest(".horse-header");
      if (header) {
        header.tabIndex = -1;
        header.focus({preventScroll: true});
        header.scrollIntoView({block: "center"});
      }
    });
  }
  els.raceSummary.replaceChildren(wrap);
  bindMarks(wrap);
}

function filterEvalChokyoLine(line) {
  const raw = String(line || "").trim();
  if (!raw) return "";
  if (/^前回🕰️\s*[:：]/.test(raw)) return "";

  const m = raw.match(/^(🕰️)\s*[:：]\s*(.*)$/);
  if (!m) return raw;
  const body = m[2].trim();
  if (!body || !/\d+位\/\d+頭/.test(body)) return raw;

  const starts = [...body.matchAll(/(?:\[\[R\]\])?\[\d{1,2}\]/g)].map((hit) => hit.index ?? 0);
  if (!starts.length) return raw;

  const items = starts.map((start, idx) => body.slice(start, starts[idx + 1] ?? body.length).trim()).filter(Boolean);
  const kept = items.filter((item) => {
    const rank = item.match(/(\d+)位\/\d+頭/);
    return !rank || Number(rank[1]) <= 3;
  });
  return kept.length ? `${m[1]}： ${kept.join(" ")}` : "";
}

function evalLineHtml(line, noted) {
  let h = escapeHtml(line);
  // 先にランク文字を着色（馬番[N]の直前のS/A/B…を拾う）。
  h = h.replace(/(^|[\s　])([SABCDEFG])(?=\[|[\s　]|$)/g, (m, pre, r) => `${pre}<span class="rank-${r}">${r}</span>`);
  // 各馬番[N]の前に印ボタンを差し込み、メモ有りなら太字化。
  h = h.replace(/\[(\d{1,2})\]/g, (m, n) => {
    const num = noted.has(String(n)) ? `<strong class="memo-num">[${n}]</strong>` : `[${n}]`;
    return `<span class="eval-chip"><button type="button" class="mark-btn" aria-label="${n}番の予想印" data-uma="${n}"></button>${num}</span>`;
  });
  // 当日横断の調教上位は赤字（🕰️注目欄）。エンジンが [[R]]…[[/R]] で囲む。
  h = h.replace(/\[\[R\]\]/g, '<span class="chokyo-red">').replace(/\[\[\/R\]\]/g, "</span>");
  // 実タイム等の括弧は半分くらいの小さい字（[[SMALL]]…[[/SMALL]]）。
  h = h.replace(/\[\[SMALL\]\]/g, '<small class="chokyo-detail">').replace(/\[\[\/SMALL\]\]/g, "</small>");
  return h;
}

function evalGradesByUma(text) {
  const out = {};
  const re = /([SABCDEFG])((?:\s*\[\d{1,2}\])+)/g;
  let m;
  while ((m = re.exec(String(text || "")))) {
    const grade = m[1];
    for (const n of m[2].match(/\[(\d{1,2})\]/g) || []) {
      const num = n.replace(/\D/g, "");
      if (num) out[num] = grade;
    }
  }
  return out;
}

function setRankElement(el, grade) {
  for (const cls of [...el.classList]) {
    if (/^rank-[SABCDEFG]$/.test(cls)) el.classList.remove(cls);
  }
  el.classList.add(`rank-${grade}`);
  el.textContent = grade;
}

function umabanFromInlineText(text) {
  const s = String(text || "");
  const bracket = s.match(/\[(\d{1,2})\]/);
  if (bracket) return bracket[1];
  const circled = s.match(/[①-⑳]/);
  if (circled) return String(circled[0].charCodeAt(0) - 0x245f);
  return "";
}

function syncInlineRanksToEval(root, parsed) {
  const gradeByUma = parsed?.evalGradeByUma || {};
  if (!root || !Object.keys(gradeByUma).length) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  let activeUma = "";
  let node;
  while ((node = walker.nextNode())) {
    if (node.nodeType === Node.ELEMENT_NODE) {
      if (node.classList?.contains("mark-btn") && node.dataset.uma) {
        activeUma = String(node.dataset.uma);
        continue;
      }
      const rankClass = [...(node.classList || [])].find((cls) => /^rank-[SABCDEFG]$/.test(cls));
      const grade = gradeByUma[activeUma];
      if (activeUma && grade && rankClass && /^[SABCDEFG]$/.test((node.textContent || "").trim())) {
        setRankElement(node, grade);
        activeUma = "";
      }
    } else if (node.nodeType === Node.TEXT_NODE) {
      if (!activeUma) {
        activeUma = umabanFromInlineText(node.nodeValue);
      } else if (/(?:\n| \/ )/.test(node.nodeValue || "")) {
        activeUma = "";
      }
    }
  }
}

// 展開・相対評価・対戦表: data_html のセクションをそのまま流し込み、印ボタンを有効化。
function renderSection(panel, sourceEl, label) {
  if (!state.raceDetail?.race) {
    renderEmpty(panel, `${label}なし`, "レースを選んでください。");
    return;
  }
  if (!state.raceDetail.pageLoaded) {
    renderEmpty(panel, `${label}読込待ち`, "評価一覧を先に表示しています。詳細はこのまま読み込みます。");
    return;
  }
  if (!sourceEl) {
    renderEmpty(panel, `${label}なし`, "このレースには該当データがありません。");
    return;
  }
  const wrap = document.createElement("div");
  wrap.className = "prediction-inline";
  for (const node of [...sourceEl.children]) {
    wrap.appendChild(document.importNode(node, true));
  }
  cleanupInline(wrap);
  syncInlineRanksToEval(wrap, state.parsed);
  bindMarks(wrap);
  panel.replaceChildren(wrap);
}

function renderAi() {
  const panel = els.panelAi;
  const parsed = state.parsed;
  if (!state.raceDetail?.race) {
    renderEmpty(panel, "出走馬分析なし", "レースを選んでください。");
    return;
  }
  if (!state.raceDetail.pageLoaded) {
    renderEmpty(panel, "出走馬分析読込待ち", "評価一覧を先に表示しています。詳細はこのまま読み込みます。");
    return;
  }
  if (!parsed?.aiEl) {
    renderEmpty(panel, "出走馬分析なし", "このレースには該当データがありません。");
    return;
  }
  const wrap = document.createElement("div");
  wrap.className = "prediction-inline";
  for (const node of [...parsed.aiEl.children]) {
    wrap.appendChild(document.importNode(node, true));
  }
  cleanupInline(wrap);
  syncInlineRanksToEval(wrap, parsed);
  injectMemos(wrap, parsed);
  bindMarks(wrap);
  panel.replaceChildren(wrap);
}

// 各馬の厩舎コメント（「…」行）の直下にメモ内容を差し込む。
function injectMemos(root, parsed) {
  const container = root.querySelector(".content-box > div") || root.querySelector(".content-box") || root;
  let umaban = null;
  for (const node of [...container.childNodes]) {
    if (node.nodeType === 1 && node.classList?.contains("horse-header")) {
      umaban = node.querySelector(".mark-btn")?.dataset.uma || null;
      continue;
    }
    // 厩舎コメント（chokyo-label）の直前で差し込む = 「厩舎の話の下」
    if (node.nodeType === 1 && node.classList?.contains("chokyo-label") && umaban) {
      const info = parsed.umaMap[umaban];
      if (info?.noteText) {
        const box = document.createElement("div");
        box.className = "memo-inline";
        box.innerHTML = `<span class="memo-inline-tag">📝 メモ</span><span class="memo-inline-text">${escapeHtml(info.noteText).replace(/\n/g, "<br>")}</span>`;
        container.insertBefore(box, node);
      }
      umaban = null;
    }
  }
}

function cleanupInline(root) {
  root.querySelectorAll("style, script").forEach((node) => node.remove());
  root.querySelectorAll("[onclick]").forEach((node) => {
    node.dataset.originalOnclick = node.getAttribute("onclick") || "";
    node.removeAttribute("onclick");
  });
  root.querySelectorAll("a[href]").forEach((link) => {
    link.target = "_blank";
    link.rel = "noopener";
  });
}

// ---------- 印（◎○▲…）ボタン: 単体予想HTMLと同じ localStorage キーで保存 ----------
function ensureMarkMenu() {
  if (els.markMenu) return;
  const menu = document.createElement("div");
  menu.className = "app-mark-menu";
  menu.id = "appMarkMenu";
  for (const mark of ["◎", "○", "▲", "△", "☆", "✓", "消", ""]) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "mm-item";
    item.textContent = mark || "✕";
    item.dataset.markValue = mark;
    item.addEventListener("click", (event) => {
      event.stopPropagation();
      applyMark(mark);
    });
    menu.appendChild(item);
  }
  document.body.appendChild(menu);
  els.markMenu = menu;
  document.addEventListener("click", hideMarkMenu);
}

function markKey(uma) {
  const ctx = state.parsed?.markCtx || { markPrefix: "", raceNum: "" };
  return `${ctx.markPrefix}keiba_mark_${ctx.raceNum}_${uma}`;
}

function bindMarks(root) {
  root.querySelectorAll(".mark-btn").forEach((btn) => {
    const uma = btn.dataset.uma;
    const saved = uma ? localStorage.getItem(markKey(uma)) : "";
    btn.textContent = saved || "";
    btn.dataset.mark = saved || "";
    btn.addEventListener("click", (event) => {
      event.stopPropagation();
      openMarkMenu(btn);
    });
  });
}

function openMarkMenu(btn) {
  ensureMarkMenu();
  state.markTarget = btn;
  const menu = els.markMenu;
  const rect = btn.getBoundingClientRect();
  menu.style.display = "flex";
  const width = 280;
  let left = window.scrollX + rect.left;
  if (left + width > window.scrollX + window.innerWidth) left = window.scrollX + window.innerWidth - width - 8;
  menu.style.top = `${window.scrollY + rect.bottom + 6}px`;
  menu.style.left = `${Math.max(8, left)}px`;
}

function hideMarkMenu() {
  if (els.markMenu) els.markMenu.style.display = "none";
}

function applyMark(mark) {
  const btn = state.markTarget;
  if (!btn) return;
  const uma = btn.dataset.uma;
  if (mark) localStorage.setItem(markKey(uma), mark);
  else localStorage.removeItem(markKey(uma));
  syncMarks(uma, mark);
  hideMarkMenu();
}

function syncMarks(uma, mark) {
  document.querySelectorAll(`.mark-btn[data-uma="${cssEscape(uma)}"]`).forEach((btn) => {
    btn.textContent = mark || "";
    btn.dataset.mark = mark || "";
  });
}

function cssEscape(value) {
  if (window.CSS?.escape) return CSS.escape(value);
  return String(value).replace(/[^a-zA-Z0-9_-]/g, "\\$&");
}

function renderMemo() {
  const detail = state.raceDetail;
  if (!detail?.race) {
    renderEmpty(els.panelMemo, "メモなし", "レースを選んでください。");
    return;
  }
  const container = document.createElement("div");

  const grid = document.createElement("div");
  grid.className = "memo-grid";
  for (const horse of detail.horses || []) {
    grid.appendChild(createMemoCard(horse));
  }
  container.appendChild(grid);

  const search = document.createElement("div");
  search.className = "notes-search";
  search.innerHTML = `
    <div class="search-row">
      <input id="noteSearchInput" type="search" placeholder="馬名でメモ検索" />
      <button class="search-button" type="button">検索</button>
    </div>
    <div id="noteSearchResult"></div>
  `;
  const input = search.querySelector("input");
  search.querySelector("button").addEventListener("click", () => void searchNotes(input.value));
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") void searchNotes(input.value);
  });
  container.appendChild(search);

  els.panelMemo.replaceChildren(container);
}

function createMemoCard(horse) {
  const note = state.raceDetail?.notes?.[horse.uma_id]?.note_text || "";
  const pattern = { ...(state.raceDetail?.patterns?.[horse.uma_id] || {}) };
  const hasMemo = note.trim() || Object.values(pattern).some(Boolean);
  const card = document.createElement("details");
  card.className = "memo-card";
  card.innerHTML = `
    <summary class="memo-head">
      <div>
        <strong>${escapeHtml(horse.umaban ? `${horse.umaban} ${horse.name}` : horse.name)}</strong>
        <span>${escapeHtml([horse.tier, horse.finish_rank ? `${horse.finish_rank}着` : "", horse.popularity ? `${horse.popularity}人気` : ""].filter(Boolean).join(" / "))}</span>
      </div>
      <div class="memo-head-right">
        ${hasMemo ? '<span class="memo-status">メモ有</span>' : ""}
        ${tierBadge(horse.tier)}
      </div>
    </summary>
  `;

  const body = document.createElement("div");
  body.className = "memo-body";

  const textarea = document.createElement("textarea");
  textarea.value = note;
  textarea.placeholder = "メモ（次走時に厩舎コメント下へ表示）";
  body.appendChild(textarea);

  const patternBox = document.createElement("div");
  patternBox.className = "pattern-box";
  for (const dim of state.config?.patternDims || ["逃げ", "番手", "内枠", "中枠", "外枠"]) {
    const row = document.createElement("div");
    row.className = "pattern-row";
    const label = document.createElement("b");
    label.textContent = dim;
    const group = document.createElement("div");
    group.className = "mark-group";
    for (const mark of ["◯", "△", "✕", "×"]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `mark-button${pattern[dim] === mark ? " active" : ""}`;
      button.textContent = mark;
      button.dataset.dim = dim;
      button.dataset.mark = mark === "×" ? "" : mark;
      button.addEventListener("click", () => {
        group.querySelectorAll(".mark-button").forEach((item) => item.classList.remove("active"));
        button.classList.add("active");
      });
      group.appendChild(button);
    }
    row.append(label, group);
    patternBox.appendChild(row);
  }
  body.appendChild(patternBox);

  const save = document.createElement("button");
  save.type = "button";
  save.className = "save-button";
  save.textContent = state.config?.memoEnabled ? "保存" : "保存不可";
  save.disabled = !state.config?.memoEnabled || !horse.uma_id;
  save.addEventListener("click", () => void saveMemo(horse, textarea, card, save));
  body.appendChild(save);
  card.appendChild(body);

  return card;
}

async function saveMemo(horse, textarea, card, saveButton) {
  const pattern = {};
  card.querySelectorAll(".mark-button.active").forEach((button) => {
    if (button.dataset.mark) pattern[button.dataset.dim] = button.dataset.mark;
  });

  saveButton.disabled = true;
  saveButton.textContent = "保存中";
  try {
    if (state.demo) {
      await sleep(180);
    } else {
      const headers = { "Content-Type": "application/json" };
      const pin = els.pinInput.value.trim();
      if (pin) headers["x-nankan-pin"] = pin;
      const response = await fetch("/api/notes", {
        method: "POST",
        headers,
        body: JSON.stringify({ uma_id: horse.uma_id, horse_name: horse.name, note_text: textarea.value, pattern }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        // 原因(detail)も表示する。例: Supabaseの列不足やRLSエラーを見えるように。
        const detail = payload.detail ? `：${payload.detail}` : "";
        throw new Error((payload.error || "保存に失敗しました") + detail);
      }
    }

    if (!state.raceDetail.notes) state.raceDetail.notes = {};
    if (!state.raceDetail.patterns) state.raceDetail.patterns = {};
    const trimmed = textarea.value.trim();
    state.raceDetail.notes[horse.uma_id] = {
      uma_id: horse.uma_id, horse_name: horse.name, note_text: trimmed, updated_at: new Date().toISOString(),
    };
    state.raceDetail.patterns[horse.uma_id] = pattern;

    // メモ状態の即時反映（太字・厩舎コメント下メモ・一覧の印）
    const hasMemo = trimmed || Object.values(pattern).some(Boolean);
    if (hasMemo) state.notedUmaIds.add(String(horse.uma_id));
    else state.notedUmaIds.delete(String(horse.uma_id));
    state.parsed = parsePrediction(state.raceDetail);
    renderEval();
    renderAi();
    renderRaceBoard();

    saveButton.classList.add("saved");
    saveButton.textContent = "保存済";
    showToast(`${horse.name} を保存しました`);
  } catch (err) {
    saveButton.textContent = "再保存";
    showToast(err.message);
  } finally {
    saveButton.disabled = false;
    setTimeout(() => {
      saveButton.classList.remove("saved");
      saveButton.textContent = "保存";
    }, 1400);
  }
}

async function searchNotes(query) {
  const box = document.getElementById("noteSearchResult");
  if (!box) return;
  renderLoading(box, "検索中");
  try {
    const data = state.demo ? demoNotes(query) : await apiGet(`/api/notes?query=${encodeURIComponent(query || "")}`);
    const notes = data.notes || [];
    if (!notes.length) {
      renderEmpty(box, "該当なし", "メモはまだありません。");
      return;
    }
    const list = document.createElement("div");
    list.className = "memo-grid";
    for (const note of notes) {
      const card = document.createElement("article");
      card.className = "memo-card";
      card.innerHTML = `
        <div class="memo-head">
          <div>
            <strong>${escapeHtml(note.horse_name || "")}</strong>
            <span>${escapeHtml(shortDateTime(note.updated_at) || "")}</span>
          </div>
        </div>
        <p>${escapeHtml(note.note_text || "").replace(/\n/g, "<br>")}</p>
        <div class="tier-cloud">${patternSummary(note.pattern || parseJson(note.pattern_json))}</div>
      `;
      list.appendChild(card);
    }
    box.replaceChildren(list);
  } catch (err) {
    renderEmpty(box, "検索できません", err.message);
  }
}

function showTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll("#raceTabs .tab").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => panel.classList.remove("active"));
  document.getElementById(TAB_PANELS[tab])?.classList.add("active");
  void ensureFullRaceForActiveTab();
}

function renderPinState() {
  els.pinBox.hidden = !state.config?.memoAuthRequired;
}

function renderSetupState() {
  setStatus("Vercel環境変数待ち");
  els.raceRail.replaceChildren();
  renderEmpty(els.raceSummary, "未設定", "SUPABASE_URL と SUPABASE_SERVICE_ROLE_KEY を入れてください。");
  renderEmpty(els.panelPace, "接続待ち", "VercelのEnvironment Variables設定後、再デプロイすると表示されます。");
  for (const id of ["panelSpeed", "panelIndex", "panelAi", "panelMatch", "panelMemo"]) {
    renderEmpty(els[id], "接続待ち", "Supabase接続後に表示されます。");
  }
}

function renderLoading(target, message) {
  const div = document.createElement("div");
  div.className = "empty-state";
  div.innerHTML = `<strong>${escapeHtml(message)}</strong><p>少し待ってください。</p>`;
  target.replaceChildren(div);
}

function renderEmpty(target, title, message) {
  const template = document.getElementById("emptyTemplate");
  const node = template.content.cloneNode(true);
  node.querySelector("strong").textContent = title;
  node.querySelector("p").textContent = message || "";
  target.replaceChildren(node);
}

async function apiGet(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.ok === false) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

function fillSelect(select, options, value) {
  select.replaceChildren(
    ...options.map((option) => {
      const el = document.createElement("option");
      el.value = option.value;
      el.textContent = option.label;
      el.selected = option.value === value;
      return el;
    }),
  );
}

function setStatus(text) {
  els.statusLine.textContent = text;
}

function summaryLine() {
  const race = state.raceDetail?.race;
  if (!race) return "待機中";
  const dist = (race.course || (race.dist ? `${race.dist}m` : "")).replace(race.place_name || "", "").trim();
  const parts = [
    formatDate(race.date),
    dist,
    race.post_time ? `${race.post_time}発走` : "",
    state.raceDetail.resultsAvailable === false ? "結果データを取得できません" : "",
  ].filter(Boolean);
  return parts.join("  ");
}

function formatDate(value) {
  const text = String(value || "");
  if (!/^\d{8}$/.test(text)) return text || "-";
  return `${text.slice(0, 4)}/${text.slice(4, 6)}/${text.slice(6, 8)}`;
}

function shortDateTime(value) {
  if (!value) return "";
  return String(value).replace("T", " ").slice(0, 16);
}

function tierBadge(tier) {
  if (!tier) return "";
  const cls = ["S", "A", "主力", "一軍"].includes(tier) ? " good" : ["B", "二軍"].includes(tier) ? " warn" : "";
  return `<span class="badge${cls}">${escapeHtml(tier)}</span>`;
}

function normName(value) {
  return String(value ?? "").replace(/[\s　]/g, "");
}

function patternSummary(pattern) {
  return Object.entries(pattern || {})
    .filter(([, value]) => value)
    .map(([key, value]) => `<span class="badge">${escapeHtml(key)} ${escapeHtml(value)}</span>`)
    .join("");
}

function parseJson(value) {
  if (!value) return {};
  if (typeof value === "object") return value;
  try {
    return JSON.parse(value) || {};
  } catch {
    return {};
  }
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function showToast(message) {
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.textContent = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 2600);
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// ----------------------------- デモデータ -----------------------------
function demoConfig() {
  return {
    ok: true, configured: true, memoEnabled: true, memoAuthRequired: false,
    placeByCode: PLACE_FALLBACK,
    patternDims: ["逃げ", "番手", "内枠", "中枠", "外枠"],
    patternMarks: ["◯", "△", "✕"],
  };
}

function demoRaces(date, place) {
  const races = [
    {
      race_key: "20260629_10_10", date: "20260629", place_code: "10", place_name: "大井",
      race_num: 10, race_name: "サンプル特別", dist: "1400", course: "ダ1400m", post_time: "20:10",
      eval_list_text: "【総合評価】  S[1]  A[2]  B[3]  C[4]\n🕰️： [[R]][1](大井36.3 1位/35頭)[[/R]] [[R]][3](船橋37.1 3位/22頭)[[/R]]",
      has_result: true, generated_at: "2026-06-29T18:30:00",
      uma_ids: { サンプルスター: "demo-1", ミナミノライト: "demo-2", カワサキロード: "demo-3", ウラワノカゼ: "demo-4" },
    },
    {
      race_key: "20260629_10_11", date: "20260629", place_code: "10", place_name: "大井",
      race_num: 11, race_name: "メインレース", dist: "1600", course: "ダ1600m", post_time: "20:50",
      eval_list_text: "【総合評価】  S[1]  A[2]",
      has_result: false, generated_at: "2026-06-29T18:42:00",
      uma_ids: { サンプルスター: "demo-1", ミナミノライト: "demo-2" },
    },
  ].filter((race) => (!date || race.date === date) && (!place || race.place_code === place));
  return { ok: true, races, dates: ["20260629"], places: [{ place_code: "10", place_name: "大井" }], latestDate: "20260629" };
}

function demoRace(raceKey) {
  const race = demoRaces("", "").races.find((item) => item.race_key === raceKey) || demoRaces("", "").races[0];
  const horses = [
    { umaban: 1, name: "サンプルスター", uma_id: "demo-1", finish_rank: 1, popularity: 2, time_diff: 0, tier: "S" },
    { umaban: 2, name: "ミナミノライト", uma_id: "demo-2", finish_rank: 4, popularity: 1, time_diff: 0.5, tier: "A" },
    { umaban: 3, name: "カワサキロード", uma_id: "demo-3", finish_rank: 2, popularity: 5, time_diff: 0.2, tier: "B" },
    { umaban: 4, name: "ウラワノカゼ", uma_id: "demo-4", finish_rank: 7, popularity: 8, time_diff: 1.4, tier: "C" },
  ];
  return {
    ok: true, race,
    page: { data_html: demoHtml(race), data_text: "" },
    pageLoaded: true,
    horses, results: horses,
    notes: { "demo-1": { note_text: "内枠で揉まれなければ安定。前走は不利あり。" } },
    patterns: { "demo-1": { 内枠: "◯", 番手: "△" } },
  };
}

function demoHtml(race) {
  return `<!doctype html><html><body>
    <div class="sticky-top">
      <div class="eval-bar">【総合評価】  S[1]  A[2]  B[3]  C[4]</div>
      <div class="tabs"></div>
    </div>
    <div id="tab-pace" class="tab-content"><div class="content-box"><pre>【展開予想】\nハナは[1]サンプルスター。番手に[3]。\nMペース想定。</pre></div></div>
    <div id="tab-speed-index" class="tab-content"><div class="content-box">
      <div class="speed-index-note">指数は今回枠側の値だけを表示します。最高指数・コース指数はそれぞれ上位3頭を太字にします。</div>
      <div class="table-wrap"><table class="speed-index-table"><thead><tr><th>順位</th><th>馬</th><th>指数</th><th>最高指数</th><th>コース指数</th><th>取得走</th><th>最高指数の走り</th><th>基準・補正</th></tr></thead><tbody>
        <tr><td>1</td><td class="speed-horse">[1] サンプルスター</td><td class="speed-value">86.4<small class="speed-draw-basis">今回内側</small></td><td class="speed-top3">91.2</td><td class="speed-top3">88.3 (2走)</td><td>5</td><td>川崎ダ1400m</td><td>川崎ダ1400m基準・信頼高</td></tr>
        <tr><td>2</td><td class="speed-horse">[3] カワサキロード</td><td class="speed-value">82.8<small class="speed-draw-basis">今回外側</small></td><td class="speed-top3">89.0</td><td>-</td><td>5</td><td>東京ダ1400m</td><td>東京ダ1400m基準・日別補正なし</td></tr>
      </tbody></table></div>
    </div></div>
    <div id="tab-index" class="tab-content"><div class="content-box">相対評価テーブル（デモ）</div></div>
    <div id="tab-ai" class="tab-content"><div class="content-box"><div>
      <div class="horse-header"><span class="mark-btn" data-uma="1"></span><span>①サンプルスター　S</span></div>
      騎:Ｄｅｍｏ騎手
      【結論:計88点】
      「気配良く順調。」
      <span class="chokyo-label">【調教】</span><div class="chokyo-text">坂路47.0</div>
      <hr>
      <div class="horse-header"><span class="mark-btn" data-uma="2"></span><span>②ミナミノライト　A</span></div>
      騎:Ｄｅｍｏ騎手
      【結論:計80点】
      「叩き2走目で上昇。」
      <span class="chokyo-label">【調教】</span><div class="chokyo-text">坂路48.5</div>
      <hr>
    </div></div></div>
    <div id="tab-match" class="tab-content"><div class="content-box"><pre>【対戦表】\n[1]サンプルスター > [2]ミナミノライト</pre></div></div>
  </body></html>`;
}

function demoNotes(query) {
  const notes = [
    {
      uma_id: "demo-1", horse_name: "サンプルスター",
      note_text: "内枠で揉まれなければ安定。前走は不利あり。",
      pattern: { 内枠: "◯", 番手: "△" }, updated_at: "2026-06-29T19:00:00",
    },
  ].filter((note) => !query || note.horse_name.includes(query));
  return { ok: true, notes };
}
