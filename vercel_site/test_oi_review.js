const assert = require("node:assert/strict");
const {reviewCandidates, withOiReview} = require("./api/_oiReview");

const text = "【総合評価】 A[1] D[2][3][4]";
const race = {place_name:"大井", race_name:"一般", eval_list_text:text};
const details = [..."①②③④"].map((n,i) =>
  n+"馬"+i+"　"+"ADDD"[i]+"\n騎:甲　P:"+[12,7,8,15][i]+"(前P:13)\n【結論:計"+[88,51,51,20][i]+"点】"
).join("\n");
const result = withOiReview(race, details);
assert.equal(result,text+"\nD評価再確認　[3]馬2　51点（首位と37点差） 総合2位／4頭・表示騎手P8");
assert.equal(withOiReview(race,details.split("④")[0]),text);
assert.equal(withOiReview(race,details.replace("P:8","P:不明")),text);
assert.equal(withOiReview({...race,place_name:"浦和"},details),text);
assert.equal(withOiReview({...race,race_name:"２歳新馬"},details),text);
assert.equal(withOiReview({...race,grades:{"[J]馬":"A"}},details),text);
assert.equal(withOiReview({...race,eval_list_text:result},details),result);
for (const [scores, index] of [[[88,88,60,51,51,39,37,24,17,10],3],
                              [[69,57,52,49,46,38,38,35,34,34,33,28,11],5]]) {
  const horses = scores.map((score,i) => ({score,grade:i===index?"D":"A",power:8}));
  assert.equal(reviewCandidates(horses)[0].rank,index+1);
}
