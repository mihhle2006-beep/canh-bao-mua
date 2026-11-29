# -*- coding: utf-8 -*-
"""Trang Danh mục của tôi (docs/ma/index.html): thẻ "Đường biên hiệu quả · CML · SML" – chạy hàm thuần trong node."""
import json
import re
import shutil
import subprocess

import pytest

TRANG = "docs/ma/index.html"


def _chay(ma_js):
    if not shutil.which("node"):
        pytest.skip("không có node")
    h = open(TRANG, encoding="utf-8").read()
    tro = "\n".join(re.search(rf"^const {t} = .*$", h, re.M).group(0) for t in ("esc", "so", "pt", "mau", "tb", "nut", "o_so"))
    i, j = h.index("// ----- đại số nhỏ"), h.index("function dm_chuoi(")
    k, m = h.index("// ----- Markowitz trên hình"), h.index("async function hien_dm() {")
    assert "document.addEventListener" in h[k:m]                       # tab / chú thích / gợi ý: stub document trong node
    goc = r"""globalThis.innerWidth = 1200; const the = (a, b, c) => "<the>" + a + "|" + b + "</the>" + c;
let hg = 3; const rn = () => { hg = hg * 16807 % 2147483647; return hg / 2147483647; };
const gs = () => Math.sqrt(-2 * Math.log(rn() || 1e-9)) * Math.cos(2 * Math.PI * rn());
const T = 156, mkt = Array.from({length: T}, () => 0.002 + 0.03 * gs());
const R = mkt.map(m => [0.004 + 0.8 * m + 0.02 * gs(), 0.001 + 1.2 * m + 0.03 * gs(), 0.003 + 0.5 * m + 0.015 * gs(), -0.001 + 1.0 * m + 0.04 * gs()]);
const S = dm_lw_cc(R), mu = [0, 1, 2, 3].map(j => R.reduce((s, r) => s + r[j], 0) / T * 52), Sa = S.map(r => r.map(v => v * 52));
"""
    js = ("globalThis.document = {addEventListener() {}, getElementById() { return null; }};\n" + tro + "\n" + h[i:j] + "\n" + h[k:m]
          + "\n" + goc + ma_js)
    kq = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=120)
    assert kq.returncode == 0, kq.stderr
    return json.loads(kq.stdout)


def test_bien_hieu_qua_dung_ly_thuyet():
    """Biên: rủi ro tăng → lợi suất tăng; đầu biên = GMV không trần; cuối biên = mã lời nhất; mọi cách chia ngẫu nhiên
    nằm dưới biên; điểm Sharpe tối đa trên biên ≥ Sharpe mọi cách chia ngẫu nhiên; bản có trần không vượt trần."""
    kq = _chay(r"""
const bien = dm_bien(mu, Sa, 1), bt = dm_bien(mu, Sa, 0.3), g = dm_hq(dm_gmv(Sa, 1), mu, Sa);
const sr = p => (p.r - DM_RF) / p.v, tiep = bien.reduce((a, p) => sr(p) > sr(a) ? p : a, bien[0]);
const tren = v => { for (let i = 1; i < bien.length; i++) if (bien[i].v >= v) { const a = bien[i - 1], b = bien[i]; return a.r + (b.r - a.r) * (v - a.v) / (b.v - a.v || 1); } return bien.at(-1).r; };
let rmax = -9, vuot = 0;
for (let k = 0; k < 600; k++) { const e = mu.map(() => -Math.log(rn() || 1e-9)), s = e.reduce((a, b) => a + b, 0), [v, r] = dm_hq(e.map(x => x / s), mu, Sa);
  rmax = Math.max(rmax, (r - DM_RF) / v); if (v >= bien[0].v && v <= bien.at(-1).v && r > tren(v) + 2e-3) vuot++; }
console.log(JSON.stringify({v: bien.map(p => p.v), r: bien.map(p => p.r), g, mu, tiep: sr(tiep), rmax, vuot,
  wt: bt.map(p => Math.max(...p.w)), st: bt.map(p => p.w.reduce((a, b) => a + b, 0))}));""")
    v, r = kq["v"], kq["r"]
    assert len(v) >= 8 and all(b > a for a, b in zip(v, v[1:])) and all(b > a for a, b in zip(r, r[1:]))
    assert v[0] == pytest.approx(kq["g"][0], rel=2e-3) and r[-1] == pytest.approx(max(kq["mu"]), abs=1e-4)
    assert kq["vuot"] == 0 and kq["tiep"] >= kq["rmax"] - 2e-3
    assert max(kq["wt"]) <= 0.3 + 1e-6 and all(s == pytest.approx(1) for s in kq["st"])


def test_the_bien_html_an_toan_va_du_phan():
    """Thẻ có biên (+ bản có trần), CML, SML, bảng alpha; tên mã được esc(); không NaN / emoji."""
    kq = _chay(r"""
const ten = ["AAA", "B<i>", "CCC", "D&E"], tuan = Array.from({length: T + 1}, (_, i) => "d" + i);
let x = 1000; const vni = new Map(tuan.map((d, i) => [d, i ? (x *= 1 + mkt[i - 1]) : x]));
const co = ten.map(m => ({ma: m})), wn = [0.4, 0.3, 0.2, 0.1];
const W = {n: [0.25, 0.25, 0.25, 0.25], rp: dm_rp(S), hrp: dm_hrp(S), gmv: dm_gmv(S, 0.3)};
console.log(JSON.stringify({h: dm_the_bien(co, R, S, wn, W, 0.3, tuan, vni)}));""")
    h = kq["h"]
    for c in ('class="dm-bien"', 'class="dm-bien-t"', 'class="dm-cml"', 'class="dm-sml"', 'class="dm-p-gmv"', 'class="dm-p-tiep"',
              'class="dm-duoi"', 'class="dm-mi"', 'class="dm-scl"', 'class="dm-p-deu"', 'class="dm-p-ht"',
              'data-dmbd="sml"', 'data-dmscl="AAA"', 'data-dmg="mi"', "Beta so VN-Index", "Danh mục hiện tại", "Theo CAPM", "Treynor", "R²"):
        assert c in h, c
    for c in ('class="dm-bs"', 'class="dm-cal"', 'class="dm-p-rp"', 'class="dm-p-hrp"', 'class="dm-p-rf"'):   # đã bỏ cho gọn
        assert c not in h.split("dm-xem dm-xem-sml")[0], c
    assert "B<i>" not in h and "B&lt;i&gt;" in h and "D&amp;E" in h
    assert h.count('class="dm-scl-ma"') == 4 and h.count('style="display:none"') == 3          # SCL: hiện mã nặng nhất (AAA)
    assert "NaN" not in h and "Infinity" not in h and not re.search("[\U0001F300-\U0001FAFF★⭐]", h)


def test_nhanh_duoi_va_michaud():
    """Nhánh dưới: rủi ro tăng → lợi suất GIẢM, gặp biên hiệu quả ở GMV, tận cùng ở mã lời thấp nhất; biên Michaud (TB tỷ
    trọng 20 lần lấy mẫu lại) không vượt biên hiệu quả khi chấm bằng số liệu gốc."""
    kq = _chay(r"""
const bien = dm_bien(mu, Sa, 1), duoi = dm_loc(dm_quet(mu, Sa, 1, 30, true), true), mi = dm_michaud(R, 1);
const md = mi.tb.map(w => dm_hq(w, mu, Sa));
const tren = v => { for (let i = 1; i < bien.length; i++) if (bien[i].v >= v) { const a = bien[i - 1], b = bien[i]; return a.r + (b.r - a.r) * (v - a.v) / (b.v - a.v || 1); } return bien.at(-1).r; };
console.log(JSON.stringify({dv: duoi.map(p => p.v), dr: duoi.map(p => p.r), b0: [bien[0].v, bien[0].r], mu, vet: mi.vet.length,
  vuot: md.filter(([v, r]) => v >= bien[0].v && v <= bien.at(-1).v && r > tren(v) + 2e-3).length, tong: mi.tb.map(w => w.reduce((a, b) => a + b, 0))}));""")
    dv, dr = kq["dv"], kq["dr"]
    assert all(b > a for a, b in zip(dv, dv[1:])) and all(b < a for a, b in zip(dr, dr[1:]))
    assert dv[0] == pytest.approx(kq["b0"][0], rel=5e-3) and dr[0] == pytest.approx(kq["b0"][1], abs=2e-3)
    assert dr[-1] == pytest.approx(min(kq["mu"]), abs=1e-4)
    assert kq["vet"] == 20 and kq["vuot"] == 0 and all(t == pytest.approx(1) for t in kq["tong"])


def test_ma_dinh_mua_so_luong_0():
    """KL 0 = mã định mua: thêm được, cộng dồn không lỗi giá vốn; biểu đồ khi CHƯA mua mã nào không có điểm danh mục hiện
    tại, không NaN; mã nặng nhất mở sẵn ở SCL → mã đầu."""
    h = open(TRANG, encoding="utf-8").read()
    them = re.search(r"^function dm_them\(.*?^}", h, re.M | re.S).group(0)
    ma_ok = re.search(r"^const MA_OK = .*$", h, re.M).group(0)
    kq = _chay(ma_ok + "\nlet DM = [];\n" + them + r"""
const a = [dm_them("fpt", 0, ""), dm_them("FPT", 0, "95,5"), dm_them("VCB", 100, "60"), dm_them("VCB", 0, ""), dm_them("HPG", -1, ""), dm_them("X Y", 0, "")];
const ten = ["AAA", "BBB", "CCC", "DDD"], tuan = Array.from({length: T + 1}, (_, i) => "d" + i);
let x = 1000; const vni = new Map(tuan.map((d, i) => [d, i ? (x *= 1 + mkt[i - 1]) : x]));
const W = {n: [0.25, 0.25, 0.25, 0.25], rp: dm_rp(S), hrp: dm_hrp(S), gmv: dm_gmv(S, 0.3)};
const h0 = dm_the_bien(ten.map(m => ({ma: m})), R, S, [0, 0, 0, 0], W, 0.3, tuan, vni);
console.log(JSON.stringify({a, DM, h0}));""")
    assert kq["a"] == [True, True, True, True, False, False]
    assert kq["DM"] == [{"ma": "FPT", "kl": 0, "gv": 95.5}, {"ma": "VCB", "kl": 100, "gv": 60}]
    h0 = kq["h0"]
    assert 'class="dm-p-ht"' not in h0 and "Danh mục hiện tại" not in h0 and "chưa có danh mục hiện tại" in h0
    assert "NaN" not in h0 and "Infinity" not in h0 and 'class="dm-p-gmv"' in h0 and 'data-dmchup="1"' in h0
    assert h0.count('style="display:none"') == 3 and 'data-dmscl="AAA" aria-pressed="true"' in h0


def test_sigma_chi_hoc_bien_dong():
    """Cách web từ 29/11/2026: biến động riêng từng mã + 1 tương quan TB chung (= bt_phan_bo.sig_tq_hang)."""
    kq = _chay(r"""
const [Sm] = dm_cov(R), St = dm_tq_hang(R), N = St.length, sd = St.map((r, i) => Math.sqrt(r[i]));
const tq = []; for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) tq.push([St[i][j] / (sd[i] * sd[j]), Sm[i][j] / Math.sqrt(Sm[i][i] * Sm[j][j])]);
const R2 = R.map(r => r.slice(0, 2)), [S2] = dm_cov(R2), T2 = dm_tq_hang(R2);
console.log(JSON.stringify({cheo: St.map((r, i) => [r[i], Sm[i][i]]), tq, s2: [S2, T2], w: dm_gmv(St, 0.4)}));""")
    assert all(abs(a - b) < 1e-15 for a, b in kq["cheo"])                     # biến động từng mã giữ nguyên
    tq = kq["tq"]
    assert max(a for a, _ in tq) - min(a for a, _ in tq) < 1e-12              # mọi cặp cùng 1 tương quan
    assert abs(tq[0][0] - sum(b for _, b in tq) / len(tq)) < 1e-12            # = TB tương quan mẫu
    S2, T2 = kq["s2"]
    assert all(abs(S2[i][j] - T2[i][j]) < 1e-15 for i in range(2) for j in range(2))   # 2 mã: trùng ma trận mẫu
    assert abs(sum(kq["w"]) - 1) < 1e-9 and max(kq["w"]) <= 0.4 + 1e-9
    h = open(TRANG, encoding="utf-8").read()
    assert "S = dm_tq_hang(R), S_cc = dm_lw_cc(R)" in h and "gmv: dm_gmv(S, tran)" in h and "rp: dm_rp(S_cc)" in h
