# -*- coding: utf-8 -*-
"""cong_cu/nhin_truoc.py – biết lỗi trước khi tới ngày: chọn mốc, so với hôm nay, danh sách nhập tay sắp hết hạn."""
import os
import sys
from datetime import date, datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cong_cu"))
import ngay_nghi  # noqa: E402
import nhin_truoc as N  # noqa: E402

NGHI = {date.fromisoformat(x) for x in ngay_nghi.DU_PHONG}


def _ngay(ds):
    return [f"{x.astimezone(N.VN):%Y-%m-%d %H}" for x in ds]


def test_moc_co_du_tet_dau_thang_va_nua_dem():
    m = _ngay(N.moc_ngay(date(2027, 1, 2), NGHI))
    for can in ("2027-02-03 10", "2027-02-11 10",                     # phiên cuối trước Tết, phiên đầu sau Tết
                "2027-02-01 10", "2027-02-01 01", "2027-04-01 10",    # đầu tháng / quý; 01:00 VN khi máy UTC còn 31/01
                "2028-01-04 10", "2028-02-29 10"):                    # năm sau, năm nhuận
        assert can in m, (can, m)
    assert any("2027-02-04" <= x < "2027-02-11" for x in m)           # giữa kỳ nghỉ
    assert m == sorted(m) and len(m) <= N.TOI_DA_MOC + 2
    assert all(x > datetime(2027, 1, 2, 12, tzinfo=timezone.utc) for x in N.moc_ngay(date(2027, 1, 2), NGHI))


def test_moc_qua_nhieu_thi_giu_ky_nghi_dai():
    m = _ngay(N.moc_ngay(date(2027, 1, 2), NGHI, so_ngay=360, toi_da=4))
    assert "2027-02-11 10" in m and len(m) <= 6


def test_so_moc_chi_bao_loi_moi_va_chay_lai_truoc_khi_ghi():
    moc = [N._utc(date(2027, 2, 3)), N._utc(date(2027, 2, 11)), N._utc(date(2027, 3, 1))]
    goi = []

    def chay(m, r, chi=None):
        goi.append((m, r, chi and sorted(chi)))
        h = {"tests/a.py::san_hong"} if chi is None else set()        # hỏng ngay hôm nay → Kiem thu báo, không nhắc lại
        if m and m >= moc[1]:
            h.add("tests/a.py::sau_tet")
        if m == moc[2] and chi is None:
            h.add("tests/a.py::chap_chon")                            # chạy lại thì đạt → không báo
        return h, 5
    hong, nen = N.so_moc(moc, {"danh-muc": "x"}, chay)
    assert hong == [("danh-muc", "tests/a.py::sau_tet", moc[1], moc[0])]
    assert nen == {"danh-muc": {"tests/a.py::san_hong"}}
    assert (moc[2], "danh-muc", ["tests/a.py::chap_chon"]) in goi     # test đã ghi không chạy lại


def test_tin_ro_ngay_va_im_khi_khong_co_viec():
    assert N.tin([], [], date(2027, 1, 2)) == ""
    t = N.tin(["Lịch họp Fed…"], [("danh-muc", "tests/a.py::b", N._utc(date(2027, 2, 11)), N._utc(date(2027, 2, 3)))], date(2027, 1, 2))
    assert "11/02/2027 (còn 40 ngày): danh-muc a.py::b – mốc 03/02 vẫn đạt" in t and "• Lịch họp Fed…" in t


def test_doc_ket_qua_pytest():
    chu = "FAILED tests/test_a.py::test_x[1-2] - assert 1 == 2\nERROR tests/test_b.py - ImportError\n1 failed, 3 passed in 1s\n"
    assert N.doc_hong(chu) == {"tests/test_a.py::test_x", "tests/test_b.py"}


def _han(hom_nay, **k):
    from ptcp import ngay
    d = {"fomc": ["2027-11-17", "2028-01-26"], "muc_tieu": {2026: 1, 2027: 1}, "nghi_json": {**ngay_nghi.DU_PHONG, "2028-07-27": "x"},
         "nghi_du_phong": [date(2028, 11, 24)], "nghi_le": ngay.nghi_le}
    return N.han_danh_sach(hom_nay, **{**d, **k})


def test_nhac_truoc_khi_danh_sach_nhap_tay_het():
    assert _han(date(2027, 1, 2)) == []
    assert any("Fed" in x for x in _han(date(2027, 12, 4)))           # còn < 60 ngày
    assert any("năm 2028" in x and "MUC_TIEU" in x for x in _han(date(2027, 12, 4)))
    assert any("Lịch nghỉ chưa có năm 2028" in x for x in _han(date(2027, 11, 13)))       # Tết 2028 (24/01) nhắc trước ≥ 60 ngày
    assert any("DU_PHONG" in x for x in _han(date(2028, 1, 8), muc_tieu={2028: 1}))
    assert any("27/07/2028" in x for x in _han(date(2027, 12, 4), nghi_le=lambda n: (date(n, 1, 1),)))


def test_danh_sach_that_con_han(monkeypatch):
    """Danh sách trong code đọc được. Không so với ngày hôm nay (hết hạn thì tin 🔭 nhắc, không làm Kiem thu đỏ)."""
    pytest.importorskip("ptcp")
    assert N.doc_han(date(2027, 1, 2)) == []
    # trang Fed đã có lịch 2028 → không nhắc nữa; trang lỗi → vẫn nhắc
    nam_sau = [f"2028-{m:02d}-20" for m in range(1, 9)]
    fed = lambda ds: [x for x in ds if "Fed" in x]                    # noqa: E731
    assert fed(N.doc_han(date(2027, 12, 4), lay_fed=lambda: nam_sau)) == []

    def hong():
        raise OSError("mạng")
    assert fed(N.doc_han(date(2027, 12, 4), lay_fed=hong))


def test_test_chay_thu_khong_mang_khoa(monkeypatch):
    """Test chạy trước ngày không được thấy khoá Telegram / token (không gửi tin, không gọi API thật)."""
    monkeypatch.setenv("TELEGRAM_TOKEN", "x")
    monkeypatch.setenv("DANH_MUC_TOKEN_GHI", "y")
    monkeypatch.setenv("CONG_KHAI", "1")
    thay = {}

    class R:
        returncode, stdout = 0, "7 passed in 1s"
    monkeypatch.setattr(N.subprocess, "run", lambda lenh, **k: thay.update(k["env"], lenh=lenh) or R())
    assert N.chay_moc(N._utc(date(2027, 2, 11)), "gia_lap", ".", "/tmp") == (set(), 7)
    assert not {"TELEGRAM_TOKEN", "DANH_MUC_TOKEN_GHI", "CONG_KHAI"} & set(thay)
    assert thay["lenh"][:3] == ["faketime", "-f", "@2027-02-11 03:00:00"]
