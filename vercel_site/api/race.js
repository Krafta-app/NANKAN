const { withOiReview } = require("./_oiReview");
const { resultIndex } = require("./_results");
const { withCoverage } = require("./_coverage");
const {
  buildHorses,
  compactRace,
  handleOptions,
  parseJsonField,
  postgrestIn,
  requireSupabase,
  sendError,
  sendJson,
  supabaseFetch,
} = require("./_supabase");

const { withScoreLeader, axisPicks } = require("./_scoreLeader");

module.exports = async function handler(req, res) {
  if (handleOptions(req, res)) return;
  if (req.method !== "GET") return sendError(res, 405, "GETだけ対応しています");
  if (!requireSupabase(res)) return;

  const raceKey = String(req.query.race_key || "");
  if (!raceKey) return sendError(res, 400, "race_key が必要です");
  const includePage = req.query.include_page !== "0";

  try {
    const raceRows = await supabaseFetch("races", {
      query: {
        select: "*",
        race_key: `eq.${raceKey}`,
        limit: "1",
      },
    });
    if (!raceRows || !raceRows.length) return sendError(res, 404, "レースが見つかりません");

    const race = compactRace(raceRows[0]);
    let resultsAvailable = true;
    const [pageRows, resultRows] = await Promise.all([
      includePage || race.eval_list_text
        ? supabaseFetch("race_pages", {
            query: {
              select: includePage ? "data_html,data_text" : "data_text",
              race_key: `eq.${raceKey}`,
              limit: "1",
            },
          }).catch(() => [])
        : Promise.resolve([]),
      resultIndex([raceKey]).then(({found,available}) => {
        resultsAvailable = available || found.has(raceKey);
        return found.get(raceKey) || [];
      }),
    ]);

    race.eval_list_text = withScoreLeader(race.eval_list_text, pageRows?.[0]?.data_text);
    race.eval_list_text = withCoverage(race.eval_list_text, pageRows?.[0]?.data_text);
    race.eval_list_text = withOiReview(race, pageRows?.[0]?.data_text);
    const results = resultRows || [];
    race.has_result = results.length > 0;
    const horses = buildHorses(race, results);
    const umaIds = horses.map((horse) => horse.uma_id).filter(Boolean);
    let noteRows = [];
    if (umaIds.length) {
      noteRows = await supabaseFetch("horse_notes", {
        query: {
          select: "uma_id,horse_name,note_text,pattern_json,updated_at",
          uma_id: postgrestIn(umaIds),
        },
      }).catch(() => []);
    }

    const notes = {};
    const patterns = {};
    for (const row of noteRows || []) {
      notes[row.uma_id] = {
        uma_id: row.uma_id,
        horse_name: row.horse_name,
        note_text: row.note_text || "",
        updated_at: row.updated_at || "",
      };
      patterns[row.uma_id] = parseJsonField(row.pattern_json, {});
    }

    sendJson(res, 200, {
      ok: true,
      race,
      axis: axisPicks(race.grades, pageRows?.[0]?.data_text),
      page: {
        data_html: pageRows?.[0]?.data_html || "",
        data_text: includePage ? pageRows?.[0]?.data_text || "" : "",
      },
      pageLoaded: includePage,
      horses,
      results,
      resultsAvailable,
      notes,
      patterns,
    });
  } catch (err) {
    sendError(res, err.status || 500, "レース詳細の読み込みに失敗しました", err.message);
  }
};
