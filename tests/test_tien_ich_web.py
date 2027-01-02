# -*- coding: utf-8 -*-
"""Tiện ích Tra cứu mã: đọc giá người dùng gõ, điều kiện nhắc giá (chạy mã thật của docs/ma/index.html trong node)."""
import json
import re
import shutil
import subprocess

import pytest


def _chay(ma_js):
    if not shutil.which("node"):
        pytest.skip("không có node")
    h = open("docs/ma/index.html", encoding="utf-8").read()
    ham = "\n".join(re.search(rf"^const {t} = .*$", h, re.M).group(0) for t in ("doc_gia", "nhac_cham"))
    r = subprocess.run(["node", "-e", f"{ham}\nconsole.log(JSON.stringify({ma_js}))"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_doc_gia_kieu_viet():
    assert _chay('["28,5", "28.5", " 28500 ", "28.500", "28.500đ", "246,8", "1.234.000"].map(doc_gia)') == [28.5, 28.5, 28.5, 28.5, 28.5, 246.8, 1234]
    assert _chay('["abc", "", "-5"].map(x => doc_gia(x) > 0)') == [False] * 3


def test_nhac_gia_cham_muc():
    len_ = '{len: true, muc: 20}, {len: false, muc: 18}'
    assert _chay(f"[{len_}].map(x => nhac_cham(x, 19.9, 18.1))") == [False, False]
    assert _chay(f"[{len_}].map(x => nhac_cham(x, 20, 18))") == [True, True]
    assert _chay("[nhac_cham({len: false, muc: 18}, 0, 0)]") == [False]                 # thiếu giá thấp nhất → không báo nhầm


def test_pe_theo_ngay_khop_gia_ngay_lay_so():
    """P/E quý mới nhất của Vietcap tính theo giá ngày lấy số (không phải giá cuối quý) → P/E cuối chuỗi = giá / EPS thật;
    quý cũ chốt ở giá 105 ngày sau cuối quý; dòng "Q5" (cả năm) bỏ qua."""
    if not shutil.which("node"):
        pytest.skip("không có node")
    h = open("docs/ma/index.html", encoding="utf-8").read()
    i = h.index("function chuoi_pe(")
    js = h[i:h.index("\nlet BD_PE", i)] + """
const d = [], c = []; for (let t = Date.UTC(2026, 2, 31); t <= Date.UTC(2026, 11, 31); t += 864e5) { d.push(new Date(t).toISOString().slice(0, 10)); c.push(100 - d.length / 10); }
const gia = x => c[d.indexOf(x)];
globalThis.chuoi_gia = () => ({d, c});
const k = {r: {}, n: {ngay_phan: {cs: "2026-12-20"}, cs: {ky: ["Q2.26", "Q3.26", "Q5.26"], pe: [gia("2026-10-13") / 5, gia("2026-12-20") / 8, 999], pb: [1, 1, 1]}}};
const o = chuoi_pe(k, "X"), i = o.d.indexOf("2026-08-01"), z = o.d.length - 1;
console.log(JSON.stringify([o.pe[i] / (gia("2026-08-01") / 5), o.pe[z] / (c[c.length - 1] / 8)]));
"""
    kq = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
    assert kq.returncode == 0, kq.stderr
    assert json.loads(kq.stdout) == pytest.approx([1, 1])


def test_pe_theo_ngay_theo_lnst_bctc_va_co_tuc_tien():
    """P/E quý = vốn hoá ÷ LNST mẹ 4 quý của BCTC (không theo P/E nguồn), 0 = chưa có số; cổ tức tiền chốt sau ngày lấy số không
    làm EPS hụt; quý nguồn chưa có vốn hoá → EPS đầu trang."""
    if not shutil.which("node"):
        pytest.skip("không có node")
    h = open("docs/ma/index.html", encoding="utf-8").read()
    i, j = h.index("const sua_cs"), h.index("function chuoi_pe(")
    js = h[i:h.index("\nconst ds_tu_cot", i)] + "\n" + h[j:h.index("\nlet BD_PE", j)] + """
const g = {d: ["2026-12-23", "2026-12-24", "2026-12-28"], c: [36, 36, 36], c0: [40, 40, 36]};          // cổ tức tiền 4.000 đ chốt 28/12
globalThis.chuoi_gia = () => ({d: g.d, c: g.c});
const chay = mc => { const r = {eps: 5000, bvps: 20000, ln4q: {ky: ["2026-Q3"], v: [50]}},
  n = sua_cs({ngay_phan: {cs: "2026-12-24"}, sk: [{ma_sk: "DIV", ngay: "2026-12-28", gia_tri: 4000}], cs: {ky: ["Q3.26", "Q5.26"], pe: [mc && 6, 1], pb: [mc && 2, 1], marketCap: [mc, 1]}}, r);
  const o = chuoi_pe({r, n, g}, "X"); return [...o.pe, ...o.pb]; };
console.log(JSON.stringify([chay(400), chay(380), chay(0)]));             // 380: vốn hoá nguồn trễ 1 phiên
"""
    kq = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
    assert kq.returncode == 0, kq.stderr
    for x in json.loads(kq.stdout):
        assert x == pytest.approx([8, 8, 7.2, 2, 2, 1.8])


def test_soi_so_bat_ma_lech(tmp_path):
    """thi_truong/kiem_so.js: mã khớp không bị nêu; P/E đầu trang lệch và nước ngoài về 0 bị nêu tên trong ds.json."""
    if not shutil.which("node"):
        pytest.skip("không có node")
    d = [f"2026-12-{i:02d}" for i in range(1, 32)]
    nen_phut = {"t0": 1796094000, "dt": [0] + [1440] * 30, "c": [5000] + [0] * 14 + [-1000] + [0] * 15, "v": [1] * 31} | {k: [0] * 31 for k in "ohl"}    # nhảy giả 25 %
    phang = {k: [40] * 31 for k in ("o", "h", "l", "c", "c0", "v")}
    for ma, eps, nn, sai in (("KHOP", 5000, 20, {}), ("LECH", 2500, 20, {}), ("NN0", 5000, 0, {}), ("BQ", 5000, 20, {"c": [40] * 29 + [41, 40], "h": [42] * 31})):
        for thu_muc, x in (("ma", {"ky": "Q3.26", "eps": eps, "bvps": 20000, "ln4q": {"ky": ["2026-Q3"], "v": [50]}}),
                           ("gia", phang | {"d": d, "nn_pt": [20] * 30 + [nn]} | sai),
                           ("dn", {"ngay_phan": {"cs": "2026-12-24"}, "ct": {"so_cp": 1e7}, "cs": {"ky": ["Q3.26"], "pe": [6], "pb": [2], "marketCap": [400]}}),
                           ("phut/5", nen_phut)):
            (tmp_path / thu_muc).mkdir(exist_ok=True, parents=True)
            (tmp_path / thu_muc / f"{ma}.json").write_text(json.dumps(x), encoding="utf-8")
    f = tmp_path / "ds.json"
    f.write_text(json.dumps({"cap_nhat": "x", "ds": [{"ma": m, "san": "HOSE", "von": 1} for m in ("KHOP", "LECH", "NN0", "BQ")]}), encoding="utf-8")
    kq = subprocess.run(["node", "thi_truong/kiem_so.js", str(tmp_path)], capture_output=True, text=True, timeout=60)
    assert kq.returncode == 0, kq.stderr
    j = json.loads(f.read_text(encoding="utf-8"))
    loi = {k: v for k, v in j["kiem_so"]["loi"].items() if v}
    assert j["cap_nhat"] == "x" and j["kiem_so"]["n"] == 4 and loi == {
        "EPS đầu trang khác LNST 4 quý ÷ số cổ phiếu": ["LECH"], "nến phút khác thang giá nến ngày": ["KHOP", "LECH", "NN0", "BQ"], "nước ngoài giữ về 0": ["NN0"], "giá đóng cửa khác giá khớp cuối": ["BQ"]}


def test_gia_tru_quyen_som_mot_phien():
    """Vietcap trừ quyền ngay tối TRƯỚC ngày GDKHQ (HNA 31/12/2026: 18,15 trong khi khớp 19,75): chưa tới ngày → giá thật;
    phiên GDKHQ → lịch sử theo tham chiếu, không trừ hai lần; nghỉ lễ 01/01 không bị báo "chưa cập nhật"."""
    if not shutil.which("node"):
        pytest.skip("không có node")
    h = open("docs/ma/index.html", encoding="utf-8").read()
    i = h.index("function giai_gia_dai(")
    js = h[i:h.index("\nfunction sma(", i)] + """
const live_cs = () => null; let LIVE = {}, MKT = {phien: "2026-12-31", vni_ngay: [["2026-12-30", 1], ["2026-12-31", 1]]};
const g = (...c) => sua_gia({d: ["2026-12-30", "2026-12-31"], o: [...c], h: [...c], l: [...c], c: [...c], c0: [21, 19.75], v: [1, 1]});
const ve = (x, san) => { const o = chuoi_gia({g: x, r: {san}}, "X"); return [...o.c.map(v => +v.toFixed(2)), o.cu || "", !!o.dc]; };
const ra = [ve(g(19.3, 18.15), "HOSE")];
MKT = {phien: "2027-01-04", vni_ngay: [["2026-12-31", 1], ["2027-01-04", 1]]}; LIVE = {X: {gia: 18.3, tc: 18.15, co_gd: 1}};
ra.push(ve(g(19.3, 18.15), "HOSE"), ve(g(19.3, 18.15), "UPCoM"), ve(g(21, 19.75), "HOSE"));
MKT.vni_ngay = [["2026-12-31", 1], ["2027-01-02", 1]]; ra.push(ve(g(21, 19.75), "UPCoM"));          // thiếu hẳn một phiên
console.log(JSON.stringify(ra));
"""
    kq = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
    assert kq.returncode == 0, kq.stderr
    assert json.loads(kq.stdout) == [[21, 19.75, "", False], [19.3, 18.15, 18.3, "", True], [19.3, 18.15, 18.3, "", True],
                                     [19.3, 18.15, 18.3, "", True], [21, 19.75, 18.3, "2026-12-31", False]]
