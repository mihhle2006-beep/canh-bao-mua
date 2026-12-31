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
