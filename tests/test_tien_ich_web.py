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
