// SOI SỐ TRANG TRA CỨU MÃ mỗi lượt dữ liệu (01/01/2027 – P/E biểu đồ lệch đầu trang ở 49 / 171 mã mà không ai biết): cùng một
// số lấy từ hai chỗ phải khớp nhau. P/E · P/B chạy CHÍNH hàm vẽ của docs/ma/index.html. Mỗi kiểu lỗi trong LOI đều đã có thật.
// Kết quả → ds.json["kiem_so"] = {n, loi: {tên lỗi: [mã]}}; cong_cu/du_phong.py tuoi đọc hằng ngày, quá nhiều mã → nhắn Telegram.
//   node thi_truong/kiem_so.js <thư mục du_lieu>
"use strict";
const fs = require("fs"), path = require("path");
const LECH = 0.03, GAN = 20;                             // lệch > 3 % · chỉ xét 20 phiên gần nhất
const LOI = {pe: "P/E biểu đồ khác đầu trang", pb: "P/B biểu đồ khác đầu trang", nn: "nước ngoài giữ về 0", cp: "số cổ phiếu cũ",
  ln: "LNST 4 quý khác BCTC", dc: "giá đóng cửa khác giá khớp cuối", nen: "nến có giá ngoài cao – thấp", nhay: "giá nhảy quá biên độ HOSE",
  tre: "thiếu từ 2 phiên gần nhất (vốn hoá ≥ 1.000 tỷ)", eps: "EPS đầu trang khác LNST 4 quý ÷ số cổ phiếu", bv: "BVPS đầu trang khác vốn chủ ÷ số cổ phiếu",
  phut: "nến phút khác thang giá nến ngày"};
const giua = a => [...a].sort((x, y) => x - y)[a.length >> 1];

function nap(file) {
  const h = fs.readFileSync(file, "utf8"), cat = (a, b) => { const i = h.indexOf(a), j = h.indexOf(b, i + 1); if (i < 0 || j < 0) throw new Error("index.html: không thấy " + a); return h.slice(i, j); };
  const ma = [["const sua_cs", "\nconst ds_tu_cot"], ["function chuoi_pe(", "\nlet BD_PE"], ["function sua_gia(", "\nfunction "], ["function chuoi_gia(k, ma)", "\nfunction "], ["function giai_gia_dai(", "\nfunction "], ["function giai_phut(", "\n}"]];
  return new Function("LIVE", "live_cs", "MKT", ma.map(x => cat(...x)).join("\n") + "\n}\nreturn {sua_cs, sua_gia, chuoi_pe, giai_phut};")({}, () => null, null);
}

function soi(dl, ds, F) {
  const doc = (thu_muc, ma) => { try { return JSON.parse(fs.readFileSync(path.join(dl, thu_muc, ma + ".json"), "utf8")); } catch (e) { return null; } };
  const kq = Object.fromEntries(Object.keys(LOI).map(k => [k, []])), cuoi = {}; let so = 0, lich = [];
  for (const {ma, san, von} of ds) {
    const r = doc("ma", ma), g = doc("gia", ma), n = doc("dn", ma), b = doc("bctc", ma);
    if (!r || !g?.c0?.length || !n) continue;
    so++;
    const L = g.d.length, i0 = Math.max(1, L - GAN), co = f => { for (let i = i0; i < L; i++) if (g.v[i] > 0 && f(i)) return true; return false; };
    if (von >= 1000) cuoi[ma] = g.d[L - 1];
    if (g.d[L - 1] > (lich[lich.length - 1] || "")) lich = g.d;
    // hệ số điều chỉnh (điều chỉnh ÷ gốc) chỉ đổi ở ngày chốt quyền và chỉ đi lên tới 1
    if (co(i => (g.c[i - 1] / g.c0[i - 1]) / (g.c[i] / g.c0[i]) > 1.01)) kq.dc.push(ma);
    if (co(i => Math.max(g.o[i], g.c[i]) > g.h[i] * 1.002 || Math.min(g.o[i], g.c[i]) < g.l[i] * 0.998)) kq.nen.push(ma);
    if (san === "HOSE" && co(i => g.v[i - 1] > 0 && Math.abs(g.c[i] / g.c[i - 1] - 1) > 0.105)) kq.nhay.push(ma);
    if (n.ct?.so_cp && r.von && r.gia && Math.abs(r.von * 1e9 / r.gia / n.ct.so_cp - 1) > 0.01) kq.cp.push(ma);
    const cp = n.ct?.so_cp, qn = n.cs?.ky?.lastIndexOf(r.ky), mc = n.cs?.marketCap?.[qn], pb = n.cs?.pb?.[qn], khac = (v, dau) => Math.abs(v / dau - 1) > LECH;
    const l = r.ln4q?.v?.[r.ln4q.v.length - 1];
    if (cp && l && r.eps && Math.abs(l - r.eps * cp / 1e9) > Math.max(0.06, Math.abs(l) * LECH)) kq.eps.push(ma);          // 0,06: LNST lưu làm tròn 0,1 tỷ
    if (cp && mc > 0 && pb > 0 && r.bvps > 0 && khac(mc * 1e9 / pb / cp, r.bvps)) kq.bv.push(ma);
    const P5 = F.giai_phut(doc("phut/5", ma)), dong = new Map();
    if (P5) P5.d.forEach((s, i) => dong.set(new Date(s * 1000).toISOString().slice(0, 10), P5.c[i]));
    const tl = g.d.map((d, i) => dong.has(d) ? g.c[i] / dong.get(d) : null).filter(v => v).slice(-80);
    if (tl.length >= 20 && Math.abs(giua(tl.slice(0, 10)) / giua(tl.slice(-10)) - 1) > 0.01) kq.phut.push(ma);
    const q = b?.q || [], me = (b?.kd?.isa22 || []).slice(0, q.length).slice(-4), l4 = r.ln4q, t = q.length ? q[q.length - 1] : "";
    if (me.length === 4 && me.every(v => v != null) && l4) { const s = me.reduce((a, v) => a + v, 0), v = l4.v[l4.ky.indexOf(`20${t.slice(3)}-Q${t[1]}`)];
      if (v != null && Math.abs(s - v) > Math.max(1, Math.abs(v) * LECH)) kq.ln.push(ma); }
    const nn = g.nn_pt || [];
    if (nn.length && !nn[nn.length - 1] && nn.slice(-20).some(v => v > 0.1)) kq.nn.push(ma);
    const gia = g.c0[g.c0.length - 1] * 1000, P = r.eps > 0 && gia / r.eps < 150 && n.cs?.ky?.length ? F.chuoi_pe({r, g: F.sua_gia(g), n: F.sua_cs(n, r), gd: doc("gia_dai", ma)}, ma) : null;
    if (!P) continue;
    const z = P.d.length - 1, lech = (v, dau) => !v || Math.abs(v / dau - 1) > LECH;
    if (lech(P.pe[z], gia / r.eps)) kq.pe.push(ma);
    if (r.bvps > 0 && lech(P.pb[z], gia / r.bvps)) kq.pb.push(ma);
  }
  for (const ma in cuoi) if (cuoi[ma] < lich[lich.length - 2]) kq.tre.push(ma);          // trễ 1 phiên: mã không khớp lệnh hôm đó, không phải lỗi
  return {n: so, loi: Object.fromEntries(Object.entries(kq).map(([k, v]) => [LOI[k], v]))};
}

if (require.main === module) {
  const dl = process.argv[2], f = path.join(dl, "ds.json"), d = JSON.parse(fs.readFileSync(f, "utf8"));
  const kq = d.kiem_so = soi(dl, d.ds, nap(path.join(__dirname, "..", "docs", "ma", "index.html")));
  fs.writeFileSync(f + ".tam", JSON.stringify(d)); fs.renameSync(f + ".tam", f);
  console.log(`Soi số ${kq.n} mã:\n` + Object.entries(kq.loi).map(([t, v]) => `  ${t}: ${v.length}${v.length ? " (" + v.slice(0, 15).join(", ") + ")" : ""}`).join("\n"));
}
module.exports = {nap, soi};
