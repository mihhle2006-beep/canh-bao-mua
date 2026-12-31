// SOI SỐ TRANG TRA CỨU MÃ mỗi lượt dữ liệu (01/01/2027 – P/E biểu đồ lệch đầu trang ở 49 / 171 mã mà không ai biết): chạy CHÍNH
// hàm vẽ P/E · P/B của docs/ma/index.html cho mọi mã, so điểm cuối với P/E · P/B đầu trang; + "Nước ngoài giữ" về 0 đột ngột.
// Kết quả → ds.json["kiem_so"] = {n, pe: [mã lệch > 3 %], pb, nn}; cong_cu/du_phong.py tuoi đọc hằng ngày, quá nhiều → nhắn Telegram.
//   node thi_truong/kiem_so.js <thư mục du_lieu>
"use strict";
const fs = require("fs"), path = require("path");
const LECH = 0.03;

function nap(file) {
  const h = fs.readFileSync(file, "utf8"), cat = (a, b) => { const i = h.indexOf(a), j = h.indexOf(b, i + 1); if (i < 0 || j < 0) throw new Error("index.html: không thấy " + a); return h.slice(i, j); };
  const ma = [["const sua_cs", "\nconst ds_tu_cot"], ["function chuoi_pe(", "\nlet BD_PE"], ["function chuoi_gia(k, ma)", "\nfunction "], ["function giai_gia_dai(", "\nfunction "]];
  return new Function("LIVE", "live_cs", "MKT", ma.map(x => cat(...x)).join("\n") + "\nreturn {sua_cs, chuoi_pe};")({}, () => null, null);
}

function soi(dl, ds, F) {
  const doc = (thu_muc, ma) => { try { return JSON.parse(fs.readFileSync(path.join(dl, thu_muc, ma + ".json"), "utf8")); } catch (e) { return null; } };
  const kq = {n: 0, pe: [], pb: [], nn: []};
  for (const {ma} of ds) {
    const r = doc("ma", ma), g = doc("gia", ma), n = doc("dn", ma);
    if (!r || !g?.c0?.length || !n) continue;
    kq.n++;
    const nn = g.nn_pt || [];
    if (nn.length && !nn[nn.length - 1] && nn.slice(-20).some(v => v > 0.1)) kq.nn.push(ma);
    const gia = g.c0[g.c0.length - 1] * 1000, P = r.eps > 0 && gia / r.eps < 150 && n.cs?.ky?.length ? F.chuoi_pe({r, g, n: F.sua_cs(n, r), gd: doc("gia_dai", ma)}, ma) : null;
    if (!P) continue;
    const z = P.d.length - 1, lech = (v, dau) => !v || Math.abs(v / dau - 1) > LECH;
    if (lech(P.pe[z], gia / r.eps)) kq.pe.push(ma);
    if (r.bvps > 0 && lech(P.pb[z], gia / r.bvps)) kq.pb.push(ma);
  }
  return kq;
}

if (require.main === module) {
  const dl = process.argv[2], f = path.join(dl, "ds.json"), d = JSON.parse(fs.readFileSync(f, "utf8"));
  const kq = d.kiem_so = soi(dl, d.ds, nap(path.join(__dirname, "..", "docs", "ma", "index.html")));
  fs.writeFileSync(f + ".tam", JSON.stringify(d)); fs.renameSync(f + ".tam", f);
  console.log(`Soi số ${kq.n} mã: ` + [["pe", "P/E"], ["pb", "P/B"], ["nn", "nước ngoài về 0"]].map(([k, t]) => `${t} ${kq[k].length}${kq[k].length ? " (" + kq[k].slice(0, 15).join(", ") + ")" : ""}`).join(" · "));
}
module.exports = {nap, soi};
