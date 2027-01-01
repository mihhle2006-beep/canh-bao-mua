# -*- coding: utf-8 -*-
"""Vòng bảng khi Vietcap chậm / lỗi (29/12/2026: Vietcap trả lời quá chậm với mọi máy GitHub 09:00–13:30, bảng đứng 20–60
phút): giới hạn chờ + hạn chót lượt (nguon.gioi_han), lượt DỰ PHÒNG DNSE (dung.chup_du_phong), vòng dùng dự phòng – không gọi
mạng."""
import json
import time

import pandas as pd
import pytest

from thi_truong import dung, nguon, phut_web
from thi_truong import vong_bang as V
from tests.test_vong_bang import DongHo, Xuat, _chup

T = pd.Timestamp


# ---------- nguon.gioi_han ----------
class _Phien:
    def __init__(self, cham=0.0, ma=200):
        self.goi, self.cham, self.ma = [], cham, ma

    def post(self, url, json=None, headers=None, timeout=None):
        self.goi.append(timeout)
        time.sleep(self.cham)
        if self.ma != 200:
            raise nguon.requests.ConnectionError("Read timed out")
        return type("R", (), {"status_code": 200, "content": b"[1]", "json": lambda s: [1]})()


def test_gioi_han_cho_va_han_chot(monkeypatch):
    p = _Phien()
    monkeypatch.setattr(nguon, "_phien", lambda: p)
    monkeypatch.setattr(nguon.time, "sleep", lambda s: None)
    try:
        assert nguon.goi("https://x/api/a", {"a": 1}, timeout=60) == [1] and p.goi == [60]       # mặc định: như cũ
        nguon.gioi_han(cho=12, han=60)
        nguon.goi("https://x/api/a", {"a": 1}, timeout=60)
        assert p.goi[-1] == 12                                                               # chờ tối đa 12 giây
        nguon.gioi_han(cho=12, han=5)
        nguon.goi("https://x/api/a", {"a": 1})
        assert 4 < p.goi[-1] <= 5                                                            # còn ~5 giây của lượt
        nguon.gioi_han(cho=12, han=0.5)                                                      # hết hạn → lỗi ngay
        n = len(p.goi)
        with pytest.raises(ValueError, match="hết hạn lượt"):
            nguon.goi("https://x/api/a", {"a": 1})
        assert len(p.goi) == n
        p.ma = 0                                                                             # lỗi mạng: thử lại trong hạn
        nguon.gioi_han(cho=12, han=60)
        with pytest.raises(ValueError, match="Read timed out"):
            nguon.goi("https://x/api/a", {"a": 1})
        assert len(p.goi) == n + 3
    finally:
        nguon.gioi_han()
    assert nguon._GIOI_HAN == {"cho": None, "han": None}


def test_bang_gia_thieu_lo_trong_vong_la_loi(monkeypatch):
    """Vòng bảng (gioi_han): 1 lô bảng giá lỗi → cả lượt lỗi (không đẩy bảng thiếu mã); ngoài vòng: như cũ (bỏ lô lỗi)."""
    def goi(url, body=None, **k):
        if "LOI" in body["symbols"]:
            raise ValueError("Read timed out")
        return [{"m": m} for m in body["symbols"]]
    monkeypatch.setattr(nguon, "goi", goi)
    ds = ["A", "B", "LOI", "C"]
    assert nguon.bang_gia(ds, lo=2) == [{"m": "A"}, {"m": "B"}]
    try:
        nguon.gioi_han(cho=12, han=60)
        with pytest.raises(ValueError, match="bảng giá thiếu 1/2 lô"):
            nguon.bang_gia(ds, lo=2)
        assert len(nguon.bang_gia(["A", "B", "C"], lo=2)) == 3
    finally:
        nguon.gioi_han()


def test_vong_khong_thoat_o_luot_chot(tmp_path):
    """Vietcap lỗi tới cuối buổi chiều: lượt chốt 15:05 không thoát lỗi (chạy lại lúc 15:10 vô ích)."""
    dh, x = DongHo("2026-11-16 14:58:00"), Xuat()

    def chup(cb, f, luc=None, in_tien_do=None):
        raise ValueError("Read timed out")
    V.HAN_THOAT, cu = 420, V.HAN_THOAT                                          # 15:04:31 còn 391 giây, chốt 15:05:01 = 421
    try:
        luot, loi = V.vong({}, x, str(tmp_path / "d.json"), luc_fn=dh.luc, ngu=dh.ngu, chup=chup, in_ra=lambda *_: None,
                           nen_fn=lambda ds, l: {})
    finally:
        V.HAN_THOAT = cu
    assert luot == 0 and loi == 15                                              # 14:58:00 … 15:04:31 + chốt 15:05:01


# ---------- dung.chup_du_phong ----------
def _ts(s):
    return int(T(s, tz="Asia/Ho_Chi_Minh").tz_convert("UTC").timestamp())


def _nen(ngay_gia):
    """[(giờ VN, giá đóng)] → nến 1' dict như nen_dnse."""
    t = [_ts(a) for a, _ in ngay_gia]
    c = [b for _, b in ngay_gia]
    return {"t": t, "o": c, "h": [x + 1 for x in c], "l": [x - 1 for x in c], "c": c, "v": [100] * len(c)}


DNSE = {
    "VNINDEX": _nen([("2026-11-13 14:45", 1000.0), ("2026-11-16 09:15", 1005.0), ("2026-11-16 09:16", 1010.0)]),
    "VN30": _nen([("2026-11-13 14:45", 1100.0), ("2026-11-16 09:15", 1101.0), ("2026-11-16 09:16", 1111.0)]),
    "HNXUpcomIndex": _nen([("2026-11-13 14:45", 245.72)]),                                 # UPCoM chưa có nến hôm nay
    "HNXIndex": _nen([("2026-11-16 09:16", 250.0)]),                                       # ngừng tính 28/12/2026
    "VN30F1M": _nen([("2026-11-13 14:45", 1098.0), ("2026-11-16 09:16", 1115.5)]),
}
COT = ["ma", "san", "nganh", "gia", "pt", "gt", "kl_x", "mcd", "nn", "nn5", "nn20", "chuoi", "tc", "tran", "san_gia", "cao",
       "thap", "tt", "gt20", "bit", "rsi", "co_gd", "p5", "p10", "p20", "nn10", "pdn", "p1n"]


def _dong(ma, gia, tc):
    d = dict(ma=ma, san="HSX", nganh=0, gia=gia, pt=1.0, gt=50.0, kl_x=1.2, mcd=0.6, nn=1.5, nn5=3.0, nn20=9.0, chuoi=2,
             tc=tc, tran=round(tc * 1.07, 2), san_gia=round(tc * 0.93, 2), cao=gia, thap=gia, tt=0, gt20=40.0, bit=0, rsi=55,
             co_gd=1, p5=1.0, p10=2.0, p20=3.0, nn10=5.0, pdn=4.0, p1n=5.0)
    return [d[k] for k in COT]


def _goc(phien):
    return {"cap_nhat": f"{phien} 09:40:01", "phien": phien, "dang_gd": True,
            "chi_so": [{"ma": "VNINDEX", "ten": "VN-Index", "gia": 1003.0, "tc": 1000.0, "td": 3.0, "pt": 0.3, "gt": 5000.0,
                        "tang": 200, "giam": 100, "dung": 50, "tran": 5, "san": 1, "t": [15], "c": [1003.0]},
                       {"ma": "VN30", "ten": "VN30", "gia": 1100.0, "tc": 1100.0, "td": 0, "pt": 0, "gt": 2000.0, "tang": 10,
                        "giam": 10, "dung": 10, "tran": 0, "san": 0, "t": [], "c": []},
                       {"ma": "HNXUpcomIndex", "ten": "UPCoM-Index", "gia": 0.0, "tc": 245.72, "td": 0, "pt": 0, "gt": 0,
                        "tang": 0, "giam": 0, "dung": 0, "tran": 0, "san": 0, "t": [], "c": []},
                       {"ma": "HNXIndex", "ten": "HNX-Index", "gia": 250.0, "tc": 250.0, "td": 0, "pt": 0, "gt": 0, "tang": 0,
                        "giam": 0, "dung": 0, "tran": 0, "san": 0, "t": [], "c": []},
                       {"ma": "VN30F1M", "ten": "VN30F1M", "gia": 1100.0, "tc": 1098.0, "td": 2.0, "pt": 0.18, "basis": 0.0,
                        "t": [], "c": []}],
            "vni_ngay": [["2026-11-12", 990.0], [phien, 1003.0]], "vni_tuan": {"t": [], "c": []},
            "thanh_khoan": {"khop": 4000, "tong": 5000, "thoa_thuan": None, "du_kien": 15000, "tb20": 14000, "ty_le": 0.3},
            "khoi_ngoai": {"hom_nay": -50.0, "chuoi": -3, "tong20": -900, "ls": [1, 2, -50.0]},
            "tu_doanh": {"phien": "2026-11-12", "rong": 10.0, "tong20": 50, "ls": [1, 10.0]},
            "tac_dong": {"rong": 3.0, "len": [["AAA", 1.0, 2.0]], "xuong": [], "n": {"5": {"len": [], "xuong": [], "rong": 1}}},
            "ban_do": {"cot": ["ma", "nganh", "vh", "pt", "gt", "nn", "td", "tt"],
                       "dong": [["AAA", 0, 1000.0, 1.0, 50.0, 1.5, None, 0], ["BBB", 0, 500.0, -1.0, 20.0, 0.2, None, 0]]},
            "loc": {"cot": COT, "dong": [_dong("AAA", 10.1, 10.0), _dong("BBB", 20.0, 20.2)], "bit": dung.BIT, "du_tk": 2.0},
            "ten": {"AAA": "A", "BBB": "B"}}


def _nen_ma():
    """Nến 1' hôm nay của AAA (dict gọn như vong_bang.nen_hom_nay – DNSE, giá nghìn đồng)."""
    t = [_ts("2026-11-16 09:15"), _ts("2026-11-16 09:16"), _ts("2026-11-16 09:17")]
    return {"AAA": phut_web.ma_hoa(t, [10.2, 10.4, 10.6], [10.3, 10.9, 10.7], [10.1, 10.3, 10.5], [10.2, 10.5, 10.6],
                                   [1000, 2000, 3000])}


CB = {"ls": {"AAA": {"day_du": {"ngay": "2026-11-13", "c": [10000.0 + 10 * i for i in range(30)], "cn": {"2025": 10000.0}}}}}


def test_du_phong_cung_phien(tmp_path, monkeypatch):
    """Nền là lượt Vietcap cùng phiên: chỉ số / phái sinh theo DNSE (GT, độ rộng giữ), UPCoM không có nến hôm nay giữ thẻ
    cũ, thẻ HNX-Index của nền cũ (ngừng tính 28/12/2026) bỏ,
    giá mã có nến DNSE vào bảng lọc + bản đồ nhiệt (tham chiếu, trần / sàn giữ), mã khác giữ nguyên; ghi du_phong."""
    monkeypatch.chdir(tmp_path)
    goc = _goc("2026-11-16")
    ra = str(tmp_path / "du_lieu.json")
    out = dung.chup_du_phong(CB, goc, T("2026-11-16 10:00:01"), _nen_ma(), lay=DNSE.get, ra=ra)
    assert goc["chi_so"][0]["gia"] == 1003.0 and goc["loc"]["dong"][0][3] == 10.1           # nền không bị sửa
    cs = {x["ma"]: x for x in out["chi_so"]}
    v = cs["VNINDEX"]
    assert (v["gia"], v["tc"], v["td"], v["pt"]) == (1010.0, 1000.0, 10.0, 1.0)
    assert (v["gt"], v["tang"], v["giam"]) == (5000.0, 200, 100) and v["t"] == [15, 16] and v["c"] == [1005.0, 1010.0]
    assert cs["HNXUpcomIndex"] == goc["chi_so"][2] and "HNXIndex" not in cs
    assert [x["ma"] for x in out["chi_so"]] == ["VNINDEX", "VN30", "HNXUpcomIndex", "VN30F1M"]
    f = cs["VN30F1M"]
    assert (f["gia"], f["tc"], f["basis"]) == (1115.5, 1098.0, 4.5) and "tang" not in f
    i = {k: j for j, k in enumerate(COT)}
    a, b = out["loc"]["dong"]
    assert (a[i["gia"]], a[i["tc"]], a[i["pt"]], a[i["cao"]], a[i["thap"]]) == (10.6, 10.0, 6.0, 10.9, 10.1)
    assert a[i["gt"]] == round((10.2 * 1000 + 10.5 * 2000 + 10.6 * 3000) / 1e6, 2) and a[i["tran"]] == 10.7
    assert a[i["p5"]] == round((10600 / CB["ls"]["AAA"]["day_du"]["c"][-5] - 1) * 100, 2)
    assert a[i["pdn"]] == 6.0 and a[i["p1n"]] is None and b[i["pdn"]] == 4.0                   # lãi từ đầu năm theo giá mới
    assert a[i["nn"]] == 1.5 and b == _dong("BBB", 20.0, 20.2)                              # số Vietcap khác giữ
    hm = {r[0]: r for r in out["ban_do"]["dong"]}
    assert hm["AAA"][3] == 6.0 and hm["AAA"][2] == round(1000.0 * 10.6 / 10.1) and hm["BBB"][3] == -1.0
    assert out["thanh_khoan"] == goc["thanh_khoan"] and out["tac_dong"] == goc["tac_dong"]
    assert out["vni_ngay"][-1] == ["2026-11-16", 1010.0] and len(out["vni_ngay"]) == 2
    assert (out["cap_nhat"], out["phien"], out["dang_gd"]) == ("2026-11-16 10:00:01", "2026-11-16", True)
    assert out["du_phong"] == {"goc": "2026-11-16 09:40:01", "phien_goc": "2026-11-16", "so_ma": 1, "so_cs": 3}
    assert json.load(open(ra, encoding="utf-8"))["du_phong"]["so_ma"] == 1                  # file nền Pages (không NaN)
    lai = dung.chup_du_phong(CB, out, T("2026-11-16 10:00:31"), _nen_ma(), lay=DNSE.get)     # dự phòng nối dự phòng
    assert lai["du_phong"]["goc"] == "2026-11-16 09:40:01" and lai["loc"]["dong"][0][i["tc"]] == 10.0


def test_du_phong_nen_phien_truoc(tmp_path, monkeypatch):
    """Vietcap lỗi từ đầu buổi – nền là bản Pages phiên trước: phiên mới theo nến DNSE; số của phiên trước bỏ trống
    (thanh khoản, khối ngoại hôm nay, tác động, % / GT mã không có nến), tham chiếu = giá cuối phiên trước."""
    monkeypatch.chdir(tmp_path)
    goc = _goc("2026-11-13")
    out = dung.chup_du_phong(CB, goc, T("2026-11-16 09:20:01"), _nen_ma(), lay=DNSE.get)
    i = {k: j for j, k in enumerate(COT)}
    a, b = out["loc"]["dong"]
    assert (a[i["tc"]], a[i["gia"]], a[i["pt"]], a[i["tran"]], a[i["co_gd"]]) == (10.1, 10.6, round((10.6 / 10.1 - 1) * 100, 2),
                                                                                  None, 1)
    assert (b[i["tc"]], b[i["gia"]], b[i["pt"]], b[i["gt"]], b[i["nn"]], b[i["co_gd"]]) == (20.0, 20.0, None, None, None, 0)
    assert b[i["gt20"]] == 40.0 and b[i["ma"]] == "BBB"
    hm = {r[0]: r for r in out["ban_do"]["dong"]}
    assert hm["BBB"][3] is None and hm["BBB"][4] is None and hm["AAA"][3] == a[i["pt"]]
    assert out["thanh_khoan"] == {"khop": None, "tong": None, "thoa_thuan": None, "du_kien": None, "tb20": 14000,
                                  "ty_le": None}
    assert out["khoi_ngoai"]["hom_nay"] is None and out["khoi_ngoai"]["ls"] == [1, 2, -50.0]
    assert out["tac_dong"] == {"rong": None, "len": [], "xuong": [], "n": {}} and out["tu_doanh"] == goc["tu_doanh"]
    v = next(x for x in out["chi_so"] if x["ma"] == "VNINDEX")
    assert v["gt"] is None and v["tang"] is None and v["gia"] == 1010.0
    assert out["vni_ngay"][-2:] == [["2026-11-13", 1003.0], ["2026-11-16", 1010.0]]
    assert out["phien"] == "2026-11-16" and out["du_phong"]["phien_goc"] == "2026-11-13"
    lai = dung.chup_du_phong(CB, out, T("2026-11-16 09:20:31"), _nen_ma(), lay=DNSE.get)     # lượt sau: nền cùng phiên mới
    assert lai["du_phong"]["phien_goc"] == "2026-11-13" and lai["loc"]["dong"][0][i["tc"]] == 10.1


def test_du_phong_truoc_nen_dau_tien(tmp_path, monkeypatch):
    """Vietcap lỗi 09:00–09:15: VN-Index DNSE chưa có nến hôm nay, phái sinh có từ 09:00 → phiên hôm nay, thẻ chỉ số đứng ở giá đóng
    cửa phiên trước (chưa có thay đổi), không ghi đè điểm phiên trước; lượt nối sau lượt Vietcap 09:0x không lùi về phiên trước."""
    monkeypatch.chdir(tmp_path)
    nen = {**{k: _nen([("2026-11-13 14:45", v)]) for k, v in (("VNINDEX", 1003.0), ("VN30", 1100.0), ("HNXUpcomIndex", 245.72))},
           "VN30F1M": _nen([("2026-11-13 14:45", 1098.0), ("2026-11-16 09:00", 1101.0)])}
    luc = T("2026-11-16 09:05:01")
    out = dung.chup_du_phong(CB, _goc("2026-11-13"), luc, {}, lay=nen.get)
    cs = {x["ma"]: x for x in out["chi_so"]}
    assert (out["phien"], out["dang_gd"], out["cho_mo_cua"]) == ("2026-11-16", True, True)
    assert (cs["VNINDEX"]["gia"], cs["VNINDEX"]["tc"], cs["VNINDEX"]["pt"], cs["VNINDEX"]["gt"], cs["VNINDEX"]["c"]) == (1003.0, 1003.0, None, None, [])
    assert (cs["VN30F1M"]["gia"], cs["VN30F1M"]["td"]) == (1101.0, 3.0) and out["vni_ngay"][-1] == ["2026-11-13", 1003.0]
    vc = {**_goc("2026-11-16"), "cho_mo_cua": True}                          # lượt Vietcap 09:04 đã là phiên hôm nay
    nen["VN30F1M"] = _nen([("2026-11-13 14:45", 1098.0)])
    out = dung.chup_du_phong(CB, vc, luc, {}, lay=nen.get)
    assert out["phien"] == "2026-11-16" and out["chi_so"][0] == vc["chi_so"][0] and out["thanh_khoan"] == vc["thanh_khoan"]
    out = dung.chup_du_phong(CB, _goc("2026-11-13"), luc, {}, lay=nen.get)       # không có dấu hiệu phiên mới → như cũ
    assert (out["phien"], out["dang_gd"], out["cho_mo_cua"]) == ("2026-11-13", False, False)


def test_du_phong_loi():
    with pytest.raises(ValueError, match="chưa có dữ liệu nền"):
        dung.chup_du_phong(CB, None, T("2026-11-16 10:00"), lay=DNSE.get)
    with pytest.raises(ValueError, match="không có nến VN-Index"):
        dung.chup_du_phong(CB, _goc("2026-11-16"), T("2026-11-16 10:00"), lay=lambda m: None)


# ---------- vòng dùng dự phòng ----------
def _du_phong(goi):
    def dp(cb, goc, luc, nen_ma, ra):
        goi.append((luc, (goc or {}).get("cap_nhat"), nen_ma))
        if goc is None:
            raise ValueError("dự phòng DNSE: chưa có dữ liệu nền")
        return {"cap_nhat": f"{luc:%Y-%m-%d %H:%M:%S}", "phien": "2026-11-13", "du_phong": {"so_cs": 5, "so_ma": 60}}
    return dp


def test_vong_du_phong_khi_vietcap_loi(tmp_path):
    """Vietcap lỗi 10:00–10:08 (< 10'): mọi ô vẫn có lượt (dự phòng); lỗi liền ≥ 2 lượt → lượt giữa chỉ dự phòng, 2 phút
    thử lại Vietcap 1 lần; Vietcap trả lời lại → hết dự phòng. Lượt dự phòng mang phiên khác hôm nay không bị coi là ngày lễ."""
    dh, x, log, dp, vc = DongHo("2026-11-16 09:59:20"), Xuat(), [], [], []
    ra = str(tmp_path / "du_lieu.json")
    tot = _chup(ra)

    def chup(cb, f, luc=None, in_tien_do=None):
        vc.append(luc)
        if T("2026-11-16 10:00") <= luc < T("2026-11-16 10:08"):
            raise ValueError("Read timed out")
        return {**tot(cb, f, luc=luc, in_tien_do=in_tien_do), "phien": "2026-11-16"}

    def luc():
        return dh.t if dh.t < T("2026-11-16 10:15") else T("2026-11-16 11:40")                # cắt ngắn buổi
    luot, loi = V.vong({}, x, ra, luc_fn=luc, ngu=dh.ngu, chup=chup, in_ra=log.append,
                       nen_fn=lambda ds, l: {"AAA": {"t0": 1}}, du_phong=_du_phong(dp))
    o = [int(t[-9:-5]) for t, _ in x.o]
    assert all(b - a == 1 for a, b in zip(o, o[1:])) and luot == len(o)                     # không sót ô nào
    trong = [t for t in vc if T("2026-11-16 10:00") <= t < T("2026-11-16 10:08")]
    assert [f"{t:%H:%M:%S}" for t in trong] == ["10:00:01", "10:00:31", "10:02:31", "10:04:31", "10:06:31"]
    assert loi == 5 and len(dp) == 17                         # 10:00:01 … 10:08:01 (Vietcap thử lại lúc 10:08:31)
    assert dp[0][1] == "2026-11-16 09:59:43" and dp[1][1] == "2026-11-16 10:00:01"         # nền: lượt trước (Vietcap / dự phòng)
    assert all(n == {"AAA": {"t0": 1}} for _, _, n in dp)
    assert vc[vc.index(T("2026-11-16 10:06:31")) + 1] == T("2026-11-16 10:08:31")          # 2' sau lần thử cuối
    assert sum("dự phòng DNSE" in d for d in log) == 1 and any("Vietcap trả lời lại" in d for d in log)
    assert not hasattr(x, "ngay_nghi")


def test_vong_du_phong_dau_buoi_dung_ban_pages_roi_thoat(tmp_path):
    """Vietcap lỗi từ đầu buổi: lượt dự phòng dựng trên bản Pages (nạp 1 lần); vẫn quá 10' không có lượt Vietcap → thoát ở
    lần chạy đầu (đổi máy) dù bảng vẫn có lượt dự phòng."""
    dh, x, dp, nap = DongHo("2026-11-16 09:00:00"), Xuat(), [], []
    x.ban_nen = lambda: nap.append(1) or {"cap_nhat": "2026-11-13 15:05:01", "chi_so": [{}]}

    def chup(cb, f, luc=None, in_tien_do=None):
        raise ValueError("Read timed out")
    with pytest.raises(V.LoiLienTuc, match="10 phút không có lượt Vietcap"):
        V.vong({}, x, str(tmp_path / "du_lieu.json"), luc_fn=dh.luc, ngu=dh.ngu, chup=chup, in_ra=lambda *_: None,
               nen_fn=lambda ds, l: {}, du_phong=_du_phong(dp))
    assert nap == [1] and dp[0][1] == "2026-11-13 15:05:01" and dp[1][1] == "2026-11-16 09:00:00"
    assert len(x.o) == len(dp) >= 20
    dh, x = DongHo("2026-11-16 09:00:00"), Xuat()                                           # không có bản Pages: lượt lỗi
    luot, loi = V.vong({}, x, str(tmp_path / "du_lieu.json"), luc_fn=dh.luc, ngu=dh.ngu, chup=chup, in_ra=lambda *_: None,
                       nen_fn=lambda ds, l: {}, du_phong=_du_phong([]), so_luot=4)
    assert (luot, loi) == (0, 4) and x.o == []


def test_vong_goi_du_phong_that(tmp_path, monkeypatch):
    """Vòng gọi đúng dung.chup_du_phong (đúng tham số – lần chạy thử 29/12/2026 truyền file_ra vào chỗ hàm tải nến): Vietcap
    lỗi → lượt dự phòng có chỉ số DNSE + giá mã có nến, ghi file nền Pages."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(nguon, "nen_dnse", lambda m: DNSE.get(m))
    dh, x = DongHo("2026-11-16 10:00:00"), Xuat()
    x.ban_nen = lambda: _goc("2026-11-16")
    ra = str(tmp_path / "du_lieu.json")

    def chup(cb, f, luc=None, in_tien_do=None):
        raise ValueError("Read timed out")
    luot, loi = V.vong(CB, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=chup, in_ra=lambda *_: None,
                       nen_fn=lambda ds, l: _nen_ma(), du_phong=dung.chup_du_phong, so_luot=2)
    assert (luot, loi) == (2, 2) and len(x.o) == 2
    d = json.load(open(ra, encoding="utf-8"))
    assert d["du_phong"]["so_cs"] == 3 and d["du_phong"]["so_ma"] == 1 and d["chi_so"][0]["gia"] == 1010.0


def test_ma_nen_khi_chua_co_gtgd_hom_nay(monkeypatch):
    """Lượt dự phòng trên nền phiên trước: mã chưa có nến DNSE bị bỏ trống GTGD hôm nay → chọn mã lấy nến theo GTGD TB 20
    phiên (chạy thử 29/12/2026: chỉ còn 2 mã ma_them, kẹt cả buổi)."""
    monkeypatch.setattr("thi_truong.ma_them", lambda: [])
    monkeypatch.delenv("MA_GIU_FILE", raising=False)
    out = {"loc": {"cot": ["ma", "gt", "gt20"], "dong": [["AAA", 5.0, 1.0], ["BBB", None, 90.0], ["CCC", None, None]]}}
    assert V.ma_nen(out, so_ma=2)[:2] == ["BBB", "AAA"]                     # sau đó: mã thêm (ma_them.txt)


def test_main_truyen_du_phong_va_lan_chay(tmp_path, monkeypatch):
    import types
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GH_TOKEN", "x")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    monkeypatch.setattr(V.tinh, "gio_vn", lambda: T("2026-11-16 09:30"))
    monkeypatch.setattr(V, "XuatGit", lambda *a, **k: types.SimpleNamespace(git=types.SimpleNamespace(doc=lambda *a: None)))
    monkeypatch.setattr(V.dung, "doc_chuan_bi", lambda *a: {"tao_luc": "x", "vu": []})
    nhan = {}

    def vong(*a, **k):
        nhan.update(k)
        return 3, 1
    monkeypatch.setattr(V, "vong", vong)
    assert V.main(["--repo", "o/bang", "--goc", str(tmp_path / "g")]) == 0
    assert nhan["lan_chay"] == 2 and nhan["du_phong"] is V.dung.chup_du_phong


def test_trang_khong_ghi_nguon():
    """Chủ quỹ 29/12/2026: trang không cần ghi đang dùng nguồn nào."""
    h = open("trang_bang/index.html", encoding="utf-8").read()
    assert "du_phong" not in h and "DNSE" not in h


def test_bo_chi_so_va_loc_hnx_da_ngung():
    """28/12/2026: cổ phiếu HNX chuyển hết sang HOSE, HNX-Index / HNX30 ngừng tính → bảng không lấy, trang không lọc."""
    assert "HNXIndex" not in nguon.CHI_SO and "HNX30" not in nguon.CHI_SO and "HNXUpcomIndex" in nguon.CHI_SO
    assert set(nguon.MA_DNSE) == set(nguon.CHI_SO) | {"VN30F1M"}
    h = open("trang_bang/index.html", encoding="utf-8").read()
    assert 'data-s="HNX"' not in h and 'data-s="HNX30"' not in h and 'data-s="UPCOM"' in h and 'data-s="VN30"' in h
    assert 'if (ST.san === "HNX" || ST.san === "HNX30") ST.san = "";' in h          # lựa chọn cũ lưu ở trình duyệt


def test_ds_san_vietcap_ghi_file(monkeypatch, tmp_path):
    """Lượt đêm Kho BCTC: danh sách sàn từ Vietcap → danh-muc ptcp/san_niem_yet.json (giữ HNX_CU); Vietcap lỗi → giữ file."""
    san = pytest.importorskip("ptcp.san")
    if not hasattr(san, "ghi_san"):
        pytest.skip("ptcp cũ (chưa có ghi_san)")
    from thi_truong import ds_san
    f = tmp_path / "san.json"
    f.write_text(json.dumps({"ngay": "2026-11-09", "HOSE": ["HPG"], "HNX": ["SHS"], "UPCOM": ["ACV"]}), encoding="utf-8")
    monkeypatch.setattr(san, "FILE", str(f))
    ma = [f"A{i:02d}" for i in range(120)]
    vc = [{"symbol": m, "board": "HSX", "type": "STOCK"} for m in ma + ["SHS", "AMY"]] \
        + [{"symbol": m.replace("A", "U"), "board": "UPCOM", "type": "STOCK"} for m in ma] \
        + [{"symbol": "CHPG2601", "board": "HSX", "type": "CW"}]
    assert ds_san.main(lambda: vc) == 0
    d = json.loads(f.read_text(encoding="utf-8"))
    assert "AMY" in d["HOSE"] and "SHS" in d["HOSE"] and d["HNX"] == [] and d["HNX_CU"] == ["SHS"] and "Vietcap" in d["nguon"]

    def loi():
        raise ValueError("Read timed out")
    hong = lambda u: loi()                                                     # noqa: E731
    assert ds_san.main(loi, hong) == 1 and json.loads(f.read_text(encoding="utf-8"))["HOSE"] == d["HOSE"]
    y = open(".github/workflows/kho_bctc.yml", encoding="utf-8").read()
    assert "python -m thi_truong.ds_san) || python -m ptcp.san" in y
    assert "--bo_sung HOSE,UPCOM" in y                       # mã mới lên HOSE ngoài top GTGD cũng có BCTC (01/01/2027 sót 7 mã, có HDX)


def test_ds_san_vietcap_chan_thi_lay_cafef_dnse(monkeypatch, tmp_path):
    """01/01/2027: Vietcap trả HTTP 400 cho máy GitHub lượt đêm → ghép CafeF (sàn) + DNSE (còn giao dịch): thêm mã mới, đổi sàn,
    không gỡ mã cũ; một trong hai hỏng / cụt → giữ file."""
    san = pytest.importorskip("ptcp.san")
    if not hasattr(san, "ghi_san"):
        pytest.skip("ptcp cũ (chưa có ghi_san)")
    from thi_truong import ds_san
    f = tmp_path / "san.json"
    u = [f"U{i:02X}" for i in range(256)] + [f"V{i:02X}" for i in range(144)]
    h = [f"A{i:02X}" for i in range(256)] + [f"B{i:02X}" for i in range(144)]
    cu = {"ngay": "2026-12-30", "HOSE": h + ["NGU"], "HNX": [], "UPCOM": u + ["CHU"], "HNX_CU": ["SHS"]}
    f.write_text(json.dumps(cu), encoding="utf-8")
    monkeypatch.setattr(san, "FILE", str(f))
    cafef = [{"Symbol": m, "CenterId": 1} for m in h + ["MOI", "CHU", "HUY"]] + [{"Symbol": m, "CenterId": 9} for m in u] \
        + [{"Symbol": "OTC", "CenterId": 8}, {"Symbol": "CHPG2601", "CenterId": 1}]
    dnse = {"symbols": h + u + ["MOI", "CHU", "OTC", "CHPG2601"]}

    def chan():
        raise ValueError("HTTP 400")
    lay = lambda url: dnse if "entrade" in url else cafef                       # noqa: E731
    assert ds_san.main(chan, lay) == 0
    d = json.loads(f.read_text(encoding="utf-8"))
    assert set(d["HOSE"]) == set(h) | {"NGU", "MOI", "CHU"} and set(d["UPCOM"]) == set(u)      # HUY: DNSE không có → không thêm
    assert d["HNX_CU"] == ["SHS"] and "CafeF" in d["nguon"]
    f.write_text(json.dumps(cu), encoding="utf-8")
    assert ds_san.main(chan, lambda url: {"symbols": h[:50]} if "entrade" in url else cafef) == 1
    assert json.loads(f.read_text(encoding="utf-8")) == cu
    assert ds_san.main(lambda: [], lay) == 0                                    # Vietcap trả rỗng (không lỗi) → cũng sang nguồn hai


def test_ma_upcom_lon_luon_co_tren_bang():
    """01/01/2027: MVN (55.000 tỷ, khớp 0,19 tỷ) vắng trên bảng vì chỉ xét GTGD 1 phiên."""
    from thi_truong import dung, tinh

    def x(ma, san, gia, cp, gt):
        return {"listingInfo": {"symbol": ma, "board": san, "type": "STOCK", "refPrice": gia, "listedShare": cp},
                "matchPrice": {"matchPrice": gia if gt else 0, "accumulatedValue": gt * 1000}}
    ds = [x("MVN", "UPCOM", 45800, 1.2e9, 0.19), x("SSH", "UPCOM", 60000, 375e6, 0), x("NHO", "UPCOM", 5000, 1e7, 0.1),
          x("SOI", "UPCOM", 9000, 2e7, 4.0), x("HPG", "HSX", 25000, 6e9, 300)]
    assert dung.ma_upcom(tinh.chuan_bang(ds), ["NHO"]) == ["MVN", "SSH", "SOI"]
    for d in ds:                                                    # trước 9:00: nguồn xoá số phiên trước
        d["matchPrice"] = {"matchPrice": 0, "accumulatedValue": 0}
    assert dung.ma_upcom(tinh.chuan_bang(ds), ["SOI", "HPG"]) == ["MVN", "SSH", "SOI"]
    assert dung.ma_upcom(tinh.chuan_bang([])) == []
