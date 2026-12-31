// Trang đã tách (cong_cu/goi_trang.py) + sw.js: đếm số lần máy chủ phải gửi trang.js qua từng tình huống → JSON ra stdout (tests/test_goi_trang.py đọc)
import fs from "node:fs"; import http from "node:http"; import path from "node:path"; import {createRequire} from "node:module";
const {chromium, devices} = createRequire(import.meta.url)("playwright"), [site, moi] = process.argv.slice(2);
const MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json"};
let dem_gia = 0, dem = 0, dem_ds = 0, ds_khac = false, ma = path.join(site, "ma"), che = null, tat = false;           // che: "404" | nội dung trả thay trang.js; tat: máy chủ mất mạng
const sv = http.createServer((q, r) => {
  if (tat) return q.socket.destroy();
  const p = decodeURIComponent(new URL(q.url, "http://x").pathname), la = p === "/ma/trang.js"; if (la) dem++; if (p === "/ma/du_lieu/ds_cot.json") dem_ds++; if (p === "/ma/du_lieu/gia/AAA.json") dem_gia++;
  if (la && che) { r.writeHead(che === "404" ? 404 : 200, {"content-type": MIME[".js"]}); return r.end(che === "404" ? "" : che); }
  let f = p.startsWith("/ma/") && !p.startsWith("/ma/du_lieu/") ? path.join(ma, p.slice(4)) : path.join(site, p);
  fs.readFile(f, (e, b) => { r.writeHead(e ? 404 : 200, {"content-type": MIME[path.extname(f)] || "application/octet-stream", "cache-control": "no-store"}); r.end(ds_khac && p === "/ma/du_lieu/ds_cot.json" ? Buffer.concat([b, Buffer.from(" ")]) : b); });
});
await new Promise(o => sv.listen(0, "127.0.0.1", o));
const goc = `http://127.0.0.1:${sv.address().port}/ma/index.html`, b = await chromium.launch(process.env.PW_CHROMIUM ? {executablePath: process.env.PW_CHROMIUM} : {}), kq = {};
const chan = c => c.route(u => !String(u).startsWith("http://127.0.0.1"), r => r.abort());
const mo = async (c, h = "#AAA", cho = ".ma-dau") => { const p = await c.newPage(); await p.goto(goc + h, {waitUntil: "load"}); await p.waitForSelector(cho, {timeout: 15000}); return p; };
const co_giu = (p, duoi) => p.evaluate(async d => (await (await caches.open("tra-cuu-ban")).keys()).some(k => k.url.includes(d)), duoi);
const giu = async (p, duoi) => { for (let i = 0; i < 60; i++) { if (await co_giu(p, duoi)) return; await p.waitForTimeout(200); } throw new Error("sw.js không giữ " + duoi); };
{
  const c = await b.newContext(); await chan(c);
  let p = await mo(c); kq.lan1 = dem; await giu(p, "trang.js?ban=0123456789"); await giu(p, "/du_lieu/ds_cot.json?ban="); await p.close();
  dem = dem_ds = 0; p = await mo(c); await p.waitForTimeout(300); kq.lan2 = dem; kq.ds2 = dem_ds; await p.close();
  {                                                                                                      // dữ liệu từng mã: không đổi → không tải lại; đổi → lấy bản mới; thiếu tệp dấu → tải như cũ
    const f = path.join(site, "ma/du_lieu/gia/AAA.json"), h = path.join(site, "ma/du_lieu/bam/AAA.json"), cu = fs.readFileSync(f), dau = fs.readFileSync(h, "utf8");
    const xem = async () => { dem_gia = 0; const t = await mo(c); await t.waitForTimeout(300); const x = [dem_gia, await t.evaluate(() => KHO.AAA.g.cap_nhat)]; await t.close(); return x; };
    kq.gia = [(await xem())[0]];
    const d = JSON.parse(cu); d.cap_nhat = "MOI"; fs.writeFileSync(f, JSON.stringify(d));
    fs.rmSync(h); await c.serviceWorkers()[0].evaluate(() => BAM.clear()); kq.gia.push(...await xem());
    fs.writeFileSync(f, cu); fs.writeFileSync(h, dau); await c.serviceWorkers()[0].evaluate(() => BAM.clear()); kq.gia.push((await xem())[0], (await xem())[0]);
  }
  { const k = await b.newContext(); await chan(k); ds_khac = true; const q = await mo(k); await giu(q, "trang.js?ban="); await q.waitForTimeout(500); kq.ds_sai_dau = await co_giu(q, "/du_lieu/ds_cot.json?ban="); ds_khac = false; await k.close(); }
  const cu = fs.readFileSync(path.join(ma, "trang.js")); ma = moi;                                       // đưa code mới lên, CDN còn trả trang.js cũ một lúc
  che = cu; p = await mo(c); await p.waitForTimeout(500); await p.close(); dem = 0; che = null;
  p = await mo(c); kq.cdn_cu = dem; await giu(p, "trang.js?ban=abcdef0123"); await p.close();
  p = await mo(c); kq.ban_moi = [await p.evaluate(() => BAN), await p.evaluate(async () => (await (await caches.open("tra-cuu-ban")).keys()).filter(k => /trang\.js/.test(k.url)).length)]; await p.close();
  tat = true; try { p = await mo(c); kq.mat_mang = true; await p.close(); } catch (e) { kq.mat_mang = false; } tat = false; await c.close();
}
{
  const c = await b.newContext(); await chan(c); dem = 0; che = "404";
  const p = await c.newPage(); await p.goto(goc + "#AAA"); await p.waitForFunction(() => /Chưa tải được trang/.test(document.body.innerText), null, {timeout: 15000});
  kq.hong = {lan_tai: dem, chu: await p.$eval("#noi-dung", e => e.innerText)}; che = null; await c.close();
}
{                                                                                                         // Bảng thị trường: số về sau, trang không nhảy (từ lần mở thứ hai)
  const c = await b.newContext({...devices["iPhone 13"]}); await chan(c); kq.nhay = [];
  await c.route(/\/bang\/du_lieu\.json/, async r => { await new Promise(o => setTimeout(o, 900)); await r.continue(); });
  await c.addInitScript(() => { window.__n = 0; new PerformanceObserver(l => l.getEntries().forEach(x => { __n += x.value; })).observe({type: "layout-shift", buffered: true}); });
  for (let i = 0; i < 2; i++) { const p = await c.newPage(); await p.goto(goc.replace("/ma/", "/bang/")); await p.waitForSelector("#cs > *"); await p.waitForTimeout(500); kq.nhay.push(+(await p.evaluate(() => __n)).toFixed(3)); await p.close(); }
  await c.close();
}
{
  const c = await b.newContext({...devices["iPhone 13"]}); await chan(c); const p = await mo(c), d = kq.dt = {};
  await p.click("#day-them"); d.them = await p.isVisible(".lien a[href='#loc']"); await p.click(".lien a[href='#loc']"); await p.waitForSelector("#l-tim");
  d.dong = !(await p.isVisible(".lien a[href='#nganh']")); await p.click("#day-td"); d.theo_doi = await p.isVisible("#ds-td"); await p.click("#day-td");
  await p.evaluate(() => { document.querySelector("#noi-dung").insertAdjacentHTML("beforeend", '<p class="nhan-xet" id="thu">' + "chữ dài ".repeat(120) + "</p>"); });
  await p.waitForSelector("#thu + .nut-gap"); const cao = () => p.$eval("#thu", e => e.clientHeight), a = await cao(); await p.click("#thu + .nut-gap"); d.xem_them = (await cao()) > 3 * a;
  // bảng dài: báo cáo còn dòng chính, bảng sự kiện còn 8 hàng; bấm nút → đủ, bấm lại → gọn
  await p.evaluate(() => { const hang = (n, f) => Array.from({length: n}, (_, i) => `<tr class="${f(i)}"><td>dòng ${i}</td></tr>`).join("");
    document.querySelector("#noi-dung").insertAdjacentHTML("beforeend", `<div class="bang-boc" id="t-bc"><table class="bctc"><tbody>${hang(40, i => i % 4 ? "an-d" : "c1")}</tbody></table></div><div class="bang-boc" id="t-sk"><table class="xep"><tbody>${hang(30, () => "")}</tbody></table></div>`); });
  await p.waitForSelector("#t-sk + .nut-gap"); const hien = id => p.$$eval(`${id} tr`, r => r.filter(x => x.getClientRects().length).length); d.bang = [];
  for (const id of ["#t-bc", "#t-sk"]) for (let i = 0; i < 3; i++) { d.bang.push(await hien(id)); await p.click(`${id} + .nut-gap`); }
  d.tran = 0; for (const h of ["#AAA", "#AAA/tai-chinh", "#AAA/dinh-gia", "#AAA/quant", "#loc", "#"]) { await p.goto(goc + h); await p.waitForTimeout(500); d.tran = Math.max(d.tran, await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)); }
  await p.goto(goc + "#AAA"); await p.waitForSelector(".nut-td"); await p.click(".nut-td"); d.sao = await p.$eval(".nut-td", e => e.getAttribute("aria-pressed") === "true" && !!e.querySelector("svg") && e.innerText.trim() === "");
  const m = await b.newContext({viewport: {width: 1366, height: 900}}); await chan(m); const q = await mo(m); d.may_an = !(await q.isVisible("#day")) && await q.isVisible(".lien a[href='#loc']");
}
await b.close(); sv.close(); console.log(JSON.stringify(kq)); process.exit(0);
