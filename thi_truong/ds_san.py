# -*- coding: utf-8 -*-
"""
DANH SÁCH SÀN cho danh-muc ptcp/san_niem_yet.json – lượt đêm Kho BCTC (kho_bctc.yml, 01:37 giờ VN).

29/12/2026: lệnh cũ (python -m ptcp.san: VNDirect → vnstock) hỏng mọi đêm trên GitHub – VNDirect trả trang chặn (403) cho
lệnh không có header trình duyệt, máy chưa cài vnstock – nên file đứng ở 09/11/2026: mã mới lên sàn không vào rổ quỹ /
kho BCTC / trang tra cứu, 299 mã HNX chuyển HOSE 28/12 vẫn bị tính ±10%. Lệnh này lấy danh sách từ Vietcap
price/symbols/getAll qua nguon.tat_ca_ma (đúng client bảng thị trường dùng mỗi ngày) rồi ghi bằng ptcp.san.ghi_san
(kiểm tra số mã, giữ HNX_CU).  Chạy:  PYTHONPATH=danh-muc python -m thi_truong.ds_san

NGUỒN HAI (01/01/2027: Vietcap trả HTTP 400 cho máy GitHub của lượt đêm → file không cập nhật): CafeF cho biết SÀN của mã, DNSE
cho biết mã CÒN giao dịch → mã có ở cả hai. Hai danh sách này không nói rõ mã huỷ niêm yết / tạm ngừng nên chỉ THÊM mã mới và
ĐỔI sàn, không gỡ mã nào của file cũ (gỡ để lượt Vietcap sau). Đo 01/01/2027: khớp 1.513 / 1.514 mã của file Vietcap.
"""
import sys

from thi_truong import nguon

CAFEF_MA = "https://cafefnew.mediacdn.vn/Search/company.json"                # [{Symbol, CenterId 1 HOSE · 2 HNX · 9 UPCoM · 8 OTC}]
DNSE_MA = "https://services.entrade.com.vn/chart-api/symbols?type=stock"     # {"symbols": [mã còn giao dịch]}
CAFEF_SAN = {1: "HOSE", 2: "HNX", 9: "UPCOM"}


def _tai(url):
    import json

    import requests
    r = requests.get(url, timeout=40)
    r.raise_for_status()
    return json.loads(r.content.decode("utf-8-sig"))


def nguon_hai(cu, lay=None):
    """cu: danh sách đang có {"HOSE", "HNX", "UPCOM"} → {"HOSE", "HNX", "UPCOM": [mã]} ghép CafeF + DNSE + file cũ."""
    lay = lay or _tai
    con = {str(m).strip().upper() for m in lay(DNSE_MA)["symbols"]}
    san = {str(x.get("Symbol") or "").strip().upper(): CAFEF_SAN[x["CenterId"]] for x in lay(CAFEF_MA)
           if x.get("CenterId") in CAFEF_SAN}
    cua = {m: s for m, s in san.items() if m in con and len(m) == 3 and m.isalnum()}
    if min(sum(v == k for v in cua.values()) for k in ("HOSE", "UPCOM")) < 300:
        raise ValueError(f"CafeF / DNSE chỉ khớp {len(cua)} mã")
    cu_san = {m: s for s in CAFEF_SAN.values() for m in cu.get(s) or ()}
    gop = {**cu_san, **cua}
    return {s: sorted(m for m, x in gop.items() if x == s) for s in CAFEF_SAN.values()}


def main(lay=None, lay_hai=None):
    from ptcp import san
    try:
        if san.ghi_san(san.tu_vietcap((lay or nguon.tat_ca_ma)()), "Vietcap price/symbols/getAll (type STOCK, board HSX / HNX / UPCOM)") == 0:
            return 0
    except Exception as e:                                           # noqa: BLE001 – Vietcap lỗi: sang nguồn hai
        print(f"Vietcap lỗi ({type(e).__name__}: {str(e)[:80]}) → CafeF + DNSE")
    try:
        cu = san.doc_san()
        moi = nguon_hai(cu, lay_hai)
        them = sorted(set().union(*moi.values()) - set(cu["HOSE"]) - set(cu["HNX"]) - set(cu["UPCOM"]))
        print(f"CafeF + DNSE: thêm {len(them)} mã mới {', '.join(them[:20])}")
        return san.ghi_san(moi, "CafeF company.json × DNSE chart-api/symbols (chỉ thêm mã mới / đổi sàn)")
    except Exception as e:                                           # noqa: BLE001 – cả hai lỗi: lệnh dự phòng chạy tiếp
        print(f"CafeF + DNSE lỗi ({type(e).__name__}: {str(e)[:80]}) – giữ file cũ ({san.doc_ngay() or '?'})")
        return 1


if __name__ == "__main__":
    sys.exit(main())
