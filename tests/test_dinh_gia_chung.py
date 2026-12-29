# -*- coding: utf-8 -*-
"""Trang mã (30/12/2026): nhãn ĐỊNH GIÁ CHUNG (Định giá × Quant – dg_chung) và 16 mục gom thành 6 nhóm (NHOM_TAB) trong docs/ma/index.html.
Chạy đúng đoạn mã của trang bằng node."""
import json
import os
import re
import shutil
import subprocess

import pytest

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRANG = open(os.path.join(GOC, "docs", "ma", "index.html"), encoding="utf-8").read()
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="cần node")


def _doan(dau, cuoi):
    i = TRANG.index(dau)
    return TRANG[i:TRANG.index(cuoi, i) + len(cuoi)]


def _js(ma):
    khoi = "\n".join(["const esc = s => String(s);", _doan("const TAB = ", "]];"), _doan("const NHOM_TAB = ", "]];"), _doan("function thanh_tab(", "\n}\n"),
                      _doan("const KH_W = ", "\n"), "let Q_DS = null;", _doan("function dg_chung(", "\n}\n"), ma])
    r = subprocess.run(["node", "-e", khoi], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def test_moi_muc_nam_dung_mot_nhom():
    d = _js("console.log(JSON.stringify({tab: TAB.map(t => t[0]), nhom: NHOM_TAB.map(x => x.slice(1)), html: TAB.map(t => thanh_tab('AAA', t[0])), la: thanh_tab('AAA', 'khong-co')}))")
    assert sorted(d["tab"]) == sorted(x for n in d["nhom"] for x in n) and len(d["nhom"]) == 6
    for t, h in zip(d["tab"], d["html"]):
        assert h.count('aria-current="page"') == 1 and f'href="#AAA/{t}" aria-current="page"' in h, t    # đúng mục đang xem được tô
        assert h.count('class="tab"') == 1 and ('class="tab2"' in h) == (t != "tong-quan")
        assert len(re.findall(r"<a ", h.split("</nav>")[0])) == 6
    assert 'href="#AAA/tong-quan" aria-current="page"' in d["la"]


def test_dinh_gia_chung():
    ds = {"A": ["dn", 100, 144, 0, 0, "RẺ"], "B": ["bds", 100, 60, 0, 0, "ĐẮT"], "C": ["nh", 100, 200, None, None, None],
          "D": ["dn", 100, 300, 0, 0, "CHƯA KẾT LUẬN"], "E": ["dn", 100, 0, 0, 0, None]}
    goi = {"hai_ben": ("A", 100, 100), "nguoc": ("B", 150, 100), "ngan_hang": ("C", 90, 100), "chua": ("D", 130, 100), "quant_trong": ("E", 70, 100),
           "khong_quant": ("Z", 125, 100), "chi_quant": ("A", None, 100), "khong_co_gi": ("Z", None, 100), "khong_gia": ("A", 100, None), "gia_moi": ("A", 100, 200)}
    d = _js(f"Q_DS = {{ma: {json.dumps(ds)}}}; const g = {json.dumps(goi)}; console.log(JSON.stringify(Object.fromEntries(Object.entries(g).map(([k, [m, j, gia]]) => "
            "[k, dg_chung(m, {gia_tri: j}, gia)]))))")
    w = float(re.search(r"const KH_W = ([\d.]+)", TRANG).group(1))
    assert d["hai_ben"]["gt"] == pytest.approx(100 ** (1 - w) * 144 ** w) and d["hai_ben"]["vi"] == "trung bình hai cách"
    assert d["nguoc"]["nhan"] == "TRÁI CHIỀU"
    assert d["ngan_hang"]["gt"] == 90 and d["ngan_hang"]["nhan"] == "HỢP LÝ" and d["ngan_hang"]["q"] == 1        # vẫn hiện Quant, không trộn
    assert d["chua"]["gt"] == pytest.approx(130 ** (1 - w) * 300 ** w) and "chưa chắc" in d["chua"]["vi"]       # vẫn trộn, có ghi chú
    assert d["quant_trong"]["nhan"] == "ĐẮT" and d["khong_quant"]["nhan"] == "RẺ"
    assert d["chi_quant"]["gt"] == 144 and d["chi_quant"]["vi"] == "chỉ có Quant"
    assert d["khong_co_gi"] is None and d["khong_gia"] is None
    assert d["gia_moi"]["ch"] == pytest.approx(d["hai_ben"]["gt"] / 200 - 1)                                    # theo giá đang chạy, không theo giá lúc dựng
    assert "KH_W" not in open(os.path.join(GOC, "thi_truong", "xep_hang_web.py"), encoding="utf-8").read()
    for x in ('r.re_dat === "RẺ"', "r.gia_tri"):                                                                # lọc / xếp hạng vẫn dùng số cũ
        assert x in TRANG
