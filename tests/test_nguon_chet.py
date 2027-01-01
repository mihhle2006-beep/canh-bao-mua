# -*- coding: utf-8 -*-
"""Từng nguồn của Bảng thị trường CHẾT (lỗi HTTP / trả rỗng / trả null) → bảng vẫn phải ra, hoặc báo lỗi rõ – không đăng bảng sai (01/01/2027:
tháng 12/2026 có 8 lượt "Bang thi truong" chết vì đúng 1 lần Vietcap trả HTTP 400)."""
import json

import pandas as pd
import pytest

from tests.test_thi_truong import MAU_VIC
from thi_truong import __main__ as M
from thi_truong import dung, nguon, tinh

LUC = pd.Timestamp("2026-12-30 10:30")
CB = {"vu": ["VIC"], "nganh": {}, "ten": {"VIC": "Vingroup"}, "ls": {}, "dai": {}, "td": {}, "nn_san": [], "td_san": [], "ho_so": None,
      "vni_ngay": [], "nhom": {}, "quy": None}


def _nen(gia, goc):
    """Nến gap-chart: 2 cây hôm trước (đóng cửa = goc) + 3 cây sáng 30/12, GTGD luỹ kế (triệu đồng)."""
    t = [pd.Timestamp(x) - tinh.LECH_GIO for x in ("2026-12-29 14:29", "2026-12-29 14:45", "2026-12-30 09:15", "2026-12-30 10:00",
                                                    "2026-12-30 10:29")]
    c = [goc - 1, goc, goc + 1, gia - 1, gia]
    return {"t": [str(int(x.tz_localize("UTC").timestamp())) for x in t], "o": c, "h": c, "l": c, "c": c, "v": [1] * 5,
            "accumulatedValue": [9e6, 14e6, 1e6, 4e6, 6e6]}


@pytest.fixture
def song(monkeypatch):
    """Mọi nguồn sống; trả hàm chet(tên, kiểu) để giết 1 nguồn."""
    vic = json.loads(json.dumps(MAU_VIC))
    vic["listingInfo"]["board"] = "HSX"
    tra = {"nen": lambda ma, khung="ONE_MINUTE", so_nen=400, **k: _nen(1580.0 if ma != "VN30F1M" else 1675.0, 1574.0),
           "chi_so": lambda *a, **k: [{"symbol": "VNINDEX", "price": 1580.0, "refPrice": 1574.0, "change": 6.0, "changePercent": 0.38,
                                       "totalValue": 6e6, "totalStockIncrease": 200, "totalStockDecline": 100,
                                       "totalStockNoChange": 50, "totalStockCeiling": 3, "totalStockFloor": 1}],
           "tat_ca_ma": lambda *a, **k: [{"symbol": "VIC", "board": "HSX", "type": "STOCK"}],
           "bang_gia": lambda ds, lo=400: [vic], "tac_dong": lambda *a, **k: {"topUp": [{"symbol": "VIC", "impact": 5.7}], "topDown": []},
           "buoc_gia": lambda ma: []}
    for k, f in tra.items():
        monkeypatch.setattr(nguon, k, f)
    monkeypatch.delenv("MA_GIU_FILE", raising=False)
    monkeypatch.setattr(M, "CHO_THU_LAI", 0)

    def chet(ten, kieu):
        def f(*a, **k):
            if kieu == "loi":
                raise ValueError(f"{ten}: HTTP 400")
            return [] if kieu == "rong" else None
        monkeypatch.setattr(nguon, ten, f)
    return chet


def _chup(tmp_path):
    return dung.chup(CB, str(tmp_path / "d.json"), luc=LUC, in_tien_do=lambda *a: None)


@pytest.mark.parametrize("kieu", ["loi", "rong", "null"])
@pytest.mark.parametrize("ten", ["chi_so", "tat_ca_ma", "tac_dong", "buoc_gia"])
def test_nguon_phu_chet_bang_van_ra(song, tmp_path, ten, kieu):
    song(ten, kieu)
    o = _chup(tmp_path)
    vni = next(x for x in o["chi_so"] if x["ma"] == "VNINDEX")
    assert vni["gia"] == 1580.0 and vni["gt"] == 6000 and vni["tang"] is not None, (ten, kieu, vni)
    assert len(o["loc"]["dong"]) == 1 and o["thanh_khoan"]["tong"] == 6000


def test_tham_chieu_phai_sinh_chet_bang_van_ra(song, tmp_path, monkeypatch):
    goc = nguon.nen

    def nen(ma, khung="ONE_MINUTE", so_nen=400, **k):
        if khung == "ONE_DAY":
            raise ValueError("gap-chart: HTTP 400")
        return goc(ma, khung, so_nen)
    monkeypatch.setattr(nguon, "nen", nen)
    assert len(_chup(tmp_path)["loc"]["dong"]) == 1


@pytest.mark.parametrize("kieu", ["rong", "null"])
def test_bang_gia_rong_thi_bao_loi_khong_dang_bang_cut(song, tmp_path, kieu):
    song("bang_gia", kieu)
    with pytest.raises((ValueError, TypeError)):
        _chup(tmp_path)
    assert not (tmp_path / "d.json").exists()


def test_mat_1_lo_bang_gia_thi_bao_loi(song, tmp_path):
    cb = {**CB, "vu": ["VIC", "AAA", "BBB"]}                          # chỉ trả VIC → bảng lọc cụt 2 / 3
    with pytest.raises(ValueError, match="1/3 mã"):
        dung.chup(cb, str(tmp_path / "d.json"), luc=LUC, in_tien_do=lambda *a: None)


# ---------------------------------------------------------------- lượt dựng: thử lại → máy khác → dự phòng
def test_chup_thu_lai_1_lan(song, monkeypatch, tmp_path):
    lan, moi = [], []

    def chup(cb, ra):
        lan.append(1)
        if len(lan) == 1:
            raise ValueError("marketIndex/getList: HTTP 400")
        return {"ok": 1}
    monkeypatch.setattr(dung, "chup", chup)
    monkeypatch.setattr(nguon, "lam_moi_phien", lambda: moi.append(1))
    assert M.chup({}, "x", "https://t") == {"ok": 1} and moi == [1]


def test_chup_loi_lan_dau_thi_bao_loi_lan_sau_dung_du_phong(song, monkeypatch, tmp_path, capsys):
    def hong(*a, **k):
        raise ValueError("marketIndex/getList: HTTP 400")
    goi = []
    monkeypatch.setattr(dung, "chup", hong)
    monkeypatch.setattr(dung, "tai_trang", lambda t: {"phien": "2026-12-29"})
    monkeypatch.setattr(dung, "chup_du_phong", lambda cb, goc, luc, nen, ra=None: goi.append((goc["phien"], ra)) or {"dp": 1})
    from thi_truong import vong_bang
    monkeypatch.setattr(vong_bang, "nen_hom_nay", hong)               # thiếu nến từng mã vẫn dựng được
    with pytest.raises(ValueError, match="HTTP 400"):
        M.chup({}, "x", "https://t", lan_chay=1)                      # lần đầu: để đồng hồ chạy lại ở máy khác
    assert goi == []
    assert M.chup({}, "x", "https://t", lan_chay=2) == {"dp": 1} and goi == [("2026-12-29", "x")]
    assert "::warning::" in capsys.readouterr().out
    monkeypatch.setattr(dung, "chup_du_phong", hong)
    with pytest.raises(ValueError, match="HTTP 400"):
        M.chup({}, "x", "https://t", lan_chay=2)                      # dự phòng cũng hỏng → báo lỗi, không đăng bảng sai


def test_chuan_bi_loi_lan_chay_lai_dung_ban_cu(monkeypatch, tmp_path, capsys):
    """01/01/2027 20:38: Vietcap chặn máy đúng lúc dựng lại danh sách mã → cả lượt bảng hỏng."""
    def hong(*a, **k):
        raise ValueError("price/symbols/getAll: HTTP 400")
    f = tmp_path / "cb.json"
    monkeypatch.setattr(dung, "chuan_bi", hong)
    with pytest.raises(ValueError, match="HTTP 400"):
        M.chuan_bi(str(f), lan_chay=2)                                # chưa có bản cũ
    f.write_text('{"tao_luc": "2026-12-31 19:07", "vu": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="HTTP 400"):
        M.chuan_bi(str(f), lan_chay=1)                                # lần đầu: để đồng hồ chạy lại ở máy khác
    assert M.chuan_bi(str(f), lan_chay=2)["tao_luc"] == "2026-12-31 19:07" and "::warning::" in capsys.readouterr().out
