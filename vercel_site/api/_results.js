const {getConfig, supabaseFetch, postgrestIn} = require("./_supabase");

// Only published finish data, with no request-controlled storage paths.
async function resultIndex(keys) {
  const {url,key} = getConfig();
  const valid = [...new Set(keys.filter(k => /^\d{8}_1[0-3]_(?:[1-9]|1[0-2])$/.test(k)))];
  const found = new Map();
  let available = true;
  const months = [...new Set(valid.map(k => k.slice(0,6)))];
  await Promise.all(months.map(async month => {
    try {
      const res = await fetch(url+"/storage/v1/object/nankan-private/results/"+month+".json", {
        headers:{apikey:key, Authorization:"Bearer "+key}, redirect:"error",signal:AbortSignal.timeout(6000)
      });
      if (!res.ok) {
        if ([400,404].includes(res.status) && String((await res.json()).statusCode)==="404") return;
        throw Error("Result archive unavailable");
      }
      const batch = await res.json();
      for (const k of valid) {
        if (k.startsWith(month) && Array.isArray(batch[k]) && batch[k].length) found.set(k,batch[k]);
      }
    } catch { available = false; }
  }));
  // Preserve existing table results when present.
  const missing = valid.filter(k=>!found.has(k));
  for(let i=0;i<missing.length;i+=50) {
    try {
      const rows=await supabaseFetch("race_results",{query:{
        select:"*",race_key:postgrestIn(missing.slice(i,i+50)),order:"finish_rank.asc"
      }});
      for (const row of rows || []) {
        if (!found.has(row.race_key)) found.set(row.race_key,[]);
        found.get(row.race_key).push(row);
      }
    } catch { break; }
  }
  return {found,available};
}
module.exports={resultIndex};
