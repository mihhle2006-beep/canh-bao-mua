# -*- coding: utf-8 -*-
import argparse
import os
import sys
import time

from . import dung, nguon

CHO_THU_LAI = 20                                                    # giây


def chup(cb, ra, trang="", lan_chay=None):
    """Chụp bảng; nguồn lỗi → mở kết nối mới, thử lại 1 lần. Tháng 12/2026: 8 lượt chết vì đúng 1 lần Vietcap trả HTTP 400 (bảng chỉ
    số), nguon.goi không thử lại mã 4xx. Vẫn lỗi: lần chạy đầu → báo lỗi, đồng hồ chạy lại ở MÁY KHÁC (Vietcap từ chối theo máy –
    cách chữa tốt nhất, đủ số liệu); lần chạy lại (GITHUB_RUN_ATTEMPT ≥ 2) mà vẫn lỗi → dự phòng DNSE trên nền dữ liệu đang chạy ở
    trang (dung.chup_du_phong), DNSE cũng hỏng → báo lỗi như cũ, không đăng bảng sai."""
    loi = None
    for k in range(2):
        try:
            return dung.chup(cb, ra)
        except Exception as e:                                      # noqa: BLE001 – ghi lại, xử lý bên dưới
            loi = e
            print(f"⚠ chụp lần {k + 1}: {type(e).__name__}: {str(e)[:120]}")
            if k == 0:
                nguon.lam_moi_phien()
                time.sleep(CHO_THU_LAI)
    lan = int(lan_chay or os.environ.get("GITHUB_RUN_ATTEMPT") or 1)
    if not trang or lan < 2:
        raise loi
    try:
        from . import vong_bang
        goc, luc = dung.tai_trang(trang), dung.tinh.gio_vn()
        try:
            nen = vong_bang.nen_hom_nay(vong_bang.ma_nen(goc), luc)
        except Exception:                                           # noqa: BLE001 – thiếu nến từng mã: vẫn có chỉ số
            nen = {}
        out = dung.chup_du_phong(cb, goc, luc, nen, ra=ra)
    except Exception as e:                                          # noqa: BLE001
        print(f"⚠ dự phòng cũng hỏng: {type(e).__name__}: {str(e)[:120]}")
        raise loi from e
    print(f"::warning::Vietcap lỗi 2 lần chạy ({str(loi)[:80]}) → bảng dùng nguồn dự phòng")
    return out


def chuan_bi(cache, lan_chay=None):
    """dung.chuan_bi; nguồn chặn máy này (01/01/2027: getAll HTTP 400) → lần đầu báo lỗi để đồng hồ chạy lại ở máy khác; lần chạy lại
    vẫn lỗi → dùng dữ liệu chuẩn bị lần trước (bảng vẫn lên, chỉ danh sách mã / lịch sử cũ hơn 1 lượt)."""
    try:
        return dung.chuan_bi(cache)
    except Exception as e:                                          # noqa: BLE001
        cu = dung.doc_chuan_bi(cache)
        if int(lan_chay or os.environ.get("GITHUB_RUN_ATTEMPT") or 1) < 2 or not cu:
            raise
        print(f"::warning::không dựng lại được dữ liệu chuẩn bị ({type(e).__name__}: {str(e)[:80]}) → dùng bản {cu.get('tao_luc') or '?'}")
        return cu


def main(argv=None):
    p = argparse.ArgumentParser(description="Bảng thị trường → docs/thi_truong/du_lieu.json")
    p.add_argument("--chuan_bi", action="store_true", help="dựng lại dữ liệu chuẩn bị (sau phiên) rồi chụp")
    p.add_argument("--ra", default=dung.FILE_RA)
    p.add_argument("--cache", default=dung.FILE_CB)
    p.add_argument("--tu_trang", default="", help="lượt đổi code ngoài giờ: lấy dữ liệu thị trường từ trang (địa chỉ "
                   "thư mục thi_truong/ trên Pages), không gọi nguồn; lỗi → dựng như thường")
    p.add_argument("--trang", default="", help="địa chỉ thư mục thi_truong/ trên Pages: chụp trúng lúc chưa mở cửa (nguồn "
                   "đã xoá số phiên trước) → giữ bản phiên trước đang chạy trên trang")
    a = p.parse_args(argv)
    if a.tu_trang and not a.chuan_bi:
        try:
            dung.dung_lai_trang(a.tu_trang, a.ra)
            return 0
        except (OSError, ValueError) as e:
            print(f"::warning::không lấy được dữ liệu từ trang ({str(e)[:80]}) → dựng từ nguồn")
    cb = None if a.chuan_bi else dung.doc_chuan_bi(a.cache)
    if cb is None:
        cb = chuan_bi(a.cache)
    out = chup(cb, a.ra, a.trang)
    if a.trang and dung.chua_mo_cua(out):
        try:
            dung.dung_lai_trang(a.trang, a.ra)
        except (OSError, ValueError) as e:
            print(f"::warning::chưa mở cửa, không giữ được bản phiên trước ({str(e)[:80]}) → dùng giá tham chiếu")
    return 0


if __name__ == "__main__":
    sys.exit(main())
