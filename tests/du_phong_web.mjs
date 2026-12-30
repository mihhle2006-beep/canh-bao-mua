// MÁY CHỦ MẤT DỮ LIỆU (test_trinh_duyet_web.py): mở trang 1 lần → máy chủ trả 404 / 503 cho mọi tệp dữ liệu → mở lại: trang phải còn hiện bản
// đã xem (Tra cứu: sw.js; Bảng thị trường: kho trong trình duyệt); lần đầu mạng chập chờn 1 nhịp → tự thử lại.
import fs from "node:fs"; import http from "node:http"; import path from "node:path"; import {createRequire} from "node:module";
const {chromium} = createRequire(import.meta.url)("playwright");
const goc = process.argv[2], MIME = {".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".css": "text/css"};
const b = await chromium.launch(process.env.PW_CHROMIUM ? {executablePath: process.env.PW_CHROMIUM} : {});
async function thu(u, s) {                                                                          // mỗi trang 1 máy chủ riêng → chạy song song
  let che_do = "tot"; const da = new Set();
  const sv = http.createServer((q, r) => {
    const w = decodeURIComponent(q.url.split("?")[0]), f = path.join(goc, w.endsWith("/") ? w + "index.html" : w), dl = /du_lieu/.test(w);
    if (dl && che_do === "chap" && !da.has(w)) { da.add(w); r.writeHead(503); return r.end(); }    // lần đầu lỗi, lần sau được
    if ((dl && che_do === "mat") || !fs.existsSync(f)) { r.writeHead(che_do === "mat" && w.includes("gia") ? 503 : 404); return r.end("loi"); }
    r.writeHead(200, {"content-type": MIME[path.extname(f)] || "application/octet-stream"}); fs.createReadStream(f).pipe(r);
  });
  await new Promise(x => sv.listen(0, "127.0.0.1", x));
  const W = `http://127.0.0.1:${sv.address().port}/`, kq = {};
  const chu = async p => {                                                                         // số chữ trên trang; null = không hiện được
    await p.goto("about:blank"); await p.goto(W + u);
    try { await p.waitForSelector(s, {timeout: 6000}); } catch (e) { return null; }
    await p.waitForTimeout(500); return (await p.innerText("body")).length; };
  const c = await b.newContext(), p = await c.newPage();
  if (u.startsWith("ma/")) { che_do = "chap"; kq.chap = await chu(p); }
  che_do = "tot"; await chu(p); kq.tot = await chu(p); await p.waitForTimeout(400);
  che_do = "mat"; kq.mat = await chu(p);
  kq.moi_tinh = await chu(await (await b.newContext()).newPage());                                // chưa từng xem + máy chủ mất dữ liệu
  sv.closeAllConnections?.(); sv.close(); return kq;
}
const ca = [["quant", "ma/index.html#AAA/quant", "[data-qs='du-phong']"], ["dinh_gia", "ma/index.html#AAA/dinh-gia", "#dp-ctck"], ["bang", "bang/index.html", "#tq svg"]];
const kq = Object.fromEntries(await Promise.all(ca.map(async ([t, u, s]) => [t, await thu(u, s)])));
await b.close(); console.log(JSON.stringify(kq));
process.exit(0);
