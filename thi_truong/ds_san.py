# -*- coding: utf-8 -*-
"""
DANH SÁCH SÀN cho danh-muc ptcp/san_niem_yet.json – lượt đêm Kho BCTC (kho_bctc.yml, 01:37 giờ VN).

29/12/2026: lệnh cũ (python -m ptcp.san: VNDirect → vnstock) hỏng mọi đêm trên GitHub – VNDirect trả trang chặn (403) cho
lệnh không có header trình duyệt, máy chưa cài vnstock – nên file đứng ở 09/11/2026: mã mới lên sàn không vào rổ quỹ /
kho BCTC / trang tra cứu, 299 mã HNX chuyển HOSE 28/12 vẫn bị tính ±10%. Lệnh này lấy danh sách từ Vietcap
price/symbols/getAll qua nguon.tat_ca_ma (đúng client bảng thị trường dùng mỗi ngày) rồi ghi bằng ptcp.san.ghi_san
(kiểm tra số mã, giữ HNX_CU).  Chạy:  PYTHONPATH=danh-muc python -m thi_truong.ds_san
"""
import sys

from thi_truong import nguon


def main(lay=None):
    from ptcp import san
    try:
        ds = (lay or nguon.tat_ca_ma)()
    except Exception as e:                                           # noqa: BLE001 – Vietcap lỗi: lệnh dự phòng chạy tiếp
        print(f"Vietcap lỗi ({type(e).__name__}: {str(e)[:80]}) – giữ file cũ ({san.doc_ngay() or '?'})")
        return 1
    return san.ghi_san(san.tu_vietcap(ds), "Vietcap price/symbols/getAll (type STOCK, board HSX / HNX / UPCOM)")


if __name__ == "__main__":
    sys.exit(main())
