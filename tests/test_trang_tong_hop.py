# -*- coding: utf-8 -*-
"""Trang tổng hợp – không cần mạng, không cần ptcp."""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from canh_bao import cau_hinh as C  # noqa: E402
from canh_bao import trang_tong_hop as TH  # noqa: E402


def test_do_chinh_xac():
    nk = pd.DataFrame({"loai": ["PTCP"] * 4 + ["MUA_NGAY"], "nhom": ["MUA", "MUA", "MUA", "ĐỨNG NGOÀI", "MUA"],
                       "ket_qua": ["ĐÚNG", "SAI", "ĐANG CHỜ", "ĐÚNG", "BỎ QUA"],
                       "ket_qua_pct": [5.0, -3.0, np.nan, -2.0, np.nan]})
    b = TH.do_chinh_xac(nk).set_index(["Loại", "Nhóm"])
    r = b.loc[("PTCP", "MUA")]
    assert (r["Tổng"], r["Đúng"], r["Sai"], r["Đang chờ"], r["Đúng %"], r["TB lãi/lỗ %"]) == (3, 1, 1, 1, 50, 1)
    assert np.isnan(b.loc[("MUA_NGAY", "MUA"), "Đúng %"])


def test_trang_cong_khai_khong_lo_danh_muc(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with open(C.FILE_TRANG_THAI_CL, "w", encoding="utf-8") as f:
        json.dump({"thi_truong": {"ngay": "2026-10-07", "diem": 5, "so_chi_bao": 8, "vni": 1712.3, "cl": 2,
                                  "ten_cl": "CL2", "ty_trong": {"A0": .7, "B": 0, "VNI": .3}, "dieu_kien_doi": "",
                                  "di_ngang": {"dang": False, "bien": 15.2}, "chi_bao": [
                                      {"ten": "VNI > MA200", "dat": True, "chi_tiet": ""}]},
                   "khuyen_nghi": [{"ma": "FPT", "nhom": "MUA_MOI", "gia": 120, "tu": 118, "den": 121, "cl": 112,
                                    "mt1": 128, "mt3": 144, "ly_do": "MACD <ngày> cắt lên"}],
                   "ds_mua": {"hieu_luc": "2026-10-08"}}, f)
    p = TH.tao(bay_gio="2026-10-07 15:20")
    s = open(p, encoding="utf-8").read()
    assert p == C.FILE_TRANG and "FPT" in s and "1.712,30" in s and "&lt;ngày&gt;" in s
    assert "Danh mục thật" not in s and "giả lập" not in s
    assert "Độ chính xác" not in s and "chinh-xac" not in s              # 06/11/2026: không đưa độ chính xác lên web
    assert "@page{size:A4 landscape" in s and "a4-trang" not in s         # 27/11/2026: màn hình cuộn liền, chỉ khi in mới A4
    vt = {"ma": "XYZ", "so_cp": 1000, "gia_von": 20}
    p2 = TH.tao(giu=[(vt, {"gia": 22, "lai_lo_pct": 10, "cat_lo": 19, "muc": "GIU"}, {"du": True})])
    s2 = open(p2, encoding="utf-8").read()
    assert p2 == TH.FILE_RIENG and "XYZ" in s2 and "Danh mục thật" in s2 and "Độ chính xác" in s2
    assert "XYZ" not in open(p, encoding="utf-8").read()


def test_luu_thi_truong(tmp_path):
    path = str(tmp_path / "cl.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"cl": 1, "ds_mua": {"ma": []}}, f)
    ra = {"doc": {"ngay": pd.Timestamp("2026-10-07"), "diem": 3, "so_chi_bao": 8, "dieu_kien_doi": "cần +2",
                  "bang": pd.DataFrame({"Chỉ báo": ["A", "B"], "Đạt": [np.True_, False], "Chi tiết": ["x", ""]})},
          "vni": np.float64(1700.5), "cl": 1, "ten_cl": {1: "CL1 an toàn", 2: "CL2"},
          "ty_trong": {"A0": .5, "B": .5, "VNI": 0}, "di_ngang": None}
    TH.luu_thi_truong(ra, "2026-10-07 15:20", [{"ma": "AAA", "nhom": "CHO", "gia": np.float64(1.5),
                                               "hieu_luc": pd.Timestamp("2026-10-08"), "khoi_luong": "bỏ"}], path)
    d = json.load(open(path, encoding="utf-8"))
    assert d["cl"] == 1 and "ds_mua" in d                              # giữ khoá cũ
    assert d["thi_truong"]["chi_bao"][0] == {"ten": "A", "dat": True, "chi_tiet": "x"}
    assert d["khuyen_nghi"] == [{"ma": "AAA", "nhom": "CHO", "gia": 1.5, "hieu_luc": "2026-10-08"}]


def test_cong_khai_khong_lo_tham_so_luat(tmp_path):
    path = str(tmp_path / "cl.json")
    ra = {"doc": {"ngay": pd.Timestamp("2026-11-13"), "diem": 0, "so_chi_bao": 8,
                  "dieu_kien_doi": "chuyển CL2 nếu cuối tháng điểm ≥ 5", "bang": None},
          "vni": 1734.9, "cl": 1, "ten_cl": {1: "QUỸ BỨT PHÁ – tối đa 8 mã · 0.75% rủi ro/lệnh · ≤ 20%/mã"},
          "ty_trong": {"B": 1.0}, "di_ngang": None}
    TH.luu_thi_truong(ra, "2026-11-13 15:20", None, path)
    t = json.load(open(path, encoding="utf-8"))["thi_truong"]
    assert t["ten_cl"] == "QUỸ BỨT PHÁ" and "dieu_kien_doi" not in t
    html = TH._khoi_thi_truong({**t, "ten_cl": "QUỸ BỨT PHÁ – tối đa 8 mã", "dieu_kien_doi": "≥ 5"})   # JSON cũ
    assert "QUỸ BỨT PHÁ" in html and "tối đa" not in html and "≥ 5" not in html


def test_theo_doi_tach_dong_va_the_dien_thoai(tmp_path, monkeypatch):
    mo = ["🔴 HDG 15.75 | BÁN đầu phiên tới – chạm cắt lỗ 15.57 · Đã vào lệnh: 26/11 giá vốn 16.50 · hiện lỗ -4.5% (-0.8R)",
          "🟢 VPL 94.50 | GIỮ · Cắt lỗ 84.82 · Đã vào lệnh: 21/10 giá vốn 80.40 · hiện lãi +17.5% (+3.2R)",
          "🟢 VJC 135.80 | GIỮ · Cắt lỗ 132.79 · Đã vào lệnh: 27/10 giá vốn 132.00 · hiện lãi +2.9% (+0.7R) · báo MUA lại 09/11",
          "⬆ FPT 120.00 | DỜI cắt lỗ lên 110 · Cắt lỗ 105.00 · Đã vào lệnh: 01/11 giá vốn 100.00 · hiện lãi +20.0% (+4.0R)",
          "dòng lạ không đúng định dạng"]
    dong = ["❌ VJC – mua 28/10 giá 132.90, đã bán 133.20 ngày 27/11 (-0.4%)"]
    a, b, le = TH.tach_theo_doi(mo, dong)
    assert [x["ma"] for x in a] == ["HDG", "FPT", "VPL", "VJC"]                       # bán → chú ý → giữ (lãi cao trước)
    assert a[0]["loai"] == "ban" and a[0]["cl"] is None and a[1]["loai"] == "chu-y" and a[3]["them"] == "báo MUA lại 09/11"
    assert b[0]["ma"] == "VJC" and b[0]["pct_f"] == -0.4 and b[0]["ngay_ban"] == "27/11" and le == ["dòng lạ không đúng định dạng"]
    h = TH._khoi_theo_doi({"bang": {"luc": "2026-11-28 01:16", "dang_mo": mo, "da_dong": dong}})
    assert "the-dt" in h and 'data-label="Lãi/lỗ"' in h and "chip giam" in h and "dòng lạ" in h and "Vừa đóng" in h
    assert "135,80" in h and "+17,5%" in h and "(-0,8R)" in h and "chạm cắt lỗ 15,57" in h and "135.80" not in h       # một kiểu số cả trang
    assert "cập nhật 01:16 28/11/2026" in h
    monkeypatch.chdir(tmp_path)
    with open(C.FILE_TRANG_THAI_CL, "w", encoding="utf-8") as f:
        json.dump({"khuyen_nghi": [{"ma": "FPT", "nhom": "MUA_MOI", "gia": 120, "tu": 118, "den": 121}],
                   "ds_mua": {"hieu_luc": "2026-11-30"}}, f)
    with open("theo_doi_kn.json", "w", encoding="utf-8") as f:
        json.dump({"bang": {"luc": "x", "dang_mo": mo[:2], "da_dong": []}}, f)
    s = open(TH.tao(bay_gio="2026-11-28 01:16"), encoding="utf-8").read()
    assert 'id="tom-tat"' in s and "Mua phiên 30/11" in s and "<b>HDG</b> BÁN đầu phiên tới" in s
    assert "an-dt" in s or "Bo_Loc" in s
    assert TH._khoi_tom_tat({}, {}) == ""


def test_khop_bo_canh_bao_va_bo_loc_hien_tai():
    cl = {"khuyen_nghi": [{"ma": "AAA", "nhom": "VAO_NHU_MOI"}, {"ma": "BBB", "nhom": "MUA_MOI"}, {"ma": "CCC", "nhom": "CHO"}],
          "ds_mua": {"hieu_luc": "2026-11-30", "ma": [{"ma": "BBB", "nhom": "MUA_MOI"}, {"ma": "AAA", "nhom": "VAO_NHU_MOI"}]},
          "bat_day": {"mua": ["DDD"], "giu": {"EEE": {}}, "ban": {}}}
    mua, sao = TH._mua_theo_sao(cl)
    assert [k["ma"] for k in mua] == ["BBB", "AAA"] and sao == {"BBB": 1, "AAA": 2}          # thứ tự ★ của tin tổng kết
    h = TH._khoi_tin_hieu(cl, {})
    assert "★1" in h and h.index("BBB") < h.index("AAA") and "Hệ bắt đáy: mua DDD · đang giữ EEE" in h
    assert "chưa có tín hiệu" in TH._khoi_tin_hieu({**cl, "bat_day": {"mua": [], "giu": {}, "ban": {}}}, {})
    assert TH._ten_loc("quy_b") == "Quỹ Bứt Phá" and TH._ten_loc("xu_huong ½") == "Xu hướng ½"
    t = pd.Timestamp("2026-11-28")                                                           # thứ Bảy
    assert TH._con_phien(t, pd.Timestamp("2026-12-01")) == 2 and TH._con_phien(t, pd.Timestamp("2026-11-27")) == -1
    bl = {"ma": {"FRT": {"ngay_them": "2026-11-11", "het_han": "2026-12-03", "chien_luoc": ["quy_b", "xu_huong"],
                         "dat_mua": "2026-11-11", "loc_gan_nhat": "2026-11-27"}}}
    q = {"phien": "2026-11-27", "chien_luoc": ["quy_b", "xu_huong"], "ma": {"FRT": ["quy_b"], "HUT": ["xu_huong ½"]}}
    h = TH._khoi_bo_loc(bl, t, q)
    assert "Quét 27/11" in h and "2 mã MUA" in h and "Xu hướng ½" in h and "còn 4 phiên" in h and "Quỹ Bứt Phá, Xu hướng" in h
    assert "Bo_Loc" not in h and "15:02" in h
    assert "quét định kỳ chạy 15:02" in TH._khoi_bo_loc({}, t, None)


def test_so_kieu_viet_trong_chi_tiet():
    assert TH._so_vn("VNI 1,687.5 vs MA200 1,782.9 (-5.4%)") == "VNI 1.687,5 vs MA200 1.782,9 (-5,4%)"
    assert TH._so_vn("14.5% vs 17.1% · ×1.5 · phiên 26/11/2026 · 15:20 · 1/8 · MA200") == "14,5% vs 17,1% · ×1,5 · phiên 26/11/2026 · 15:20 · 1/8 · MA200"
    assert TH._so_vn("đang -0.5R · 40.95–43.00") == "đang -0,5R · 40,95–43,00"
    assert TH._so_vn("đã kiểu Việt 15.000.000 · 1.500 đồng · 1.687,45") == "đã kiểu Việt 15.000.000 · 1.500 đồng · 1.687,45"
