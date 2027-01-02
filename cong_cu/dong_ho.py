# -*- coding: utf-8 -*-
"""
ĐỒNG HỒ – gọi các workflow ĐÚNG GIỜ Việt Nam thay cho lịch cron của GitHub (05/11/2026: cron trễ 4–8 GIỜ – Lọc quỹ 06:07
chạy 10:24, Danh mục 08:30 chạy 15:18, Kiểm thử 07:41 chạy 14:22, Quét bộ lọc 14:20 chạy 22:37).
  • Mỗi phút xét bảng LICH (giờ VN): mốc vừa tới (≤ "trễ tối đa" phút) mà workflow CHƯA có lần chạy nào từ mốc đó (lịch
    GitHub tự chạy đúng giờ / bot tự gọi / bấm tay đều tính) → gọi workflow_dispatch (kèm inputs).
  • Lịch cron cũ GIỮ làm dự phòng; workflow có job "gac" (gac.yml → `dong_ho.py --gac`) tự bỏ qua khi cron tới trễ mà
    đồng hồ / bấm tay đã chạy từ mốc lịch đó. Workflow phân biệt lịch / bấm tay (github.event.schedule) có input "lich":
    đồng hồ truyền đúng chuỗi cron (UTC) → chạy y như lịch.
  • Chạy liên tục: mỗi lượt ≈ 5 giờ 40 phút rồi tự gọi lượt sau (GITHUB_TOKEN gọi workflow_dispatch vẫn tạo lần chạy mới);
    đứt chuỗi → lịch dự phòng của dong_ho.yml (2 giờ / lần) khởi động lại; lượt đến sau thấy lượt cũ còn chạy → thoát.
  • Việc ở repo KÍN danh-muc (máy Mac: vòng đồng bộ DNSE, xin mã OTP đặt lệnh) – dòng "danh-muc/<file>": gọi bằng token
    DANH_MUC_TOKEN_GHI (cần quyền Actions: Read and write ở danh-muc); việc đó đang chạy / đang chờ máy Mac → không gọi.
  • 20:05 hằng ngày: kiểm hạn token repo kín (DANH_MUC_TOKEN_GHI) – còn < 14 ngày → nhắn Telegram.
  • Giám sát 5 phút / lần: workflow trên main vừa LỖI → workflow dữ liệu / trang (CHAY_LAI – chạy lại không gửi tin
    trùng) tự chạy lại job lỗi 1 lần; còn lại, hoặc chạy lại vẫn lỗi → nhắn Telegram NGAY (không đợi tin 🩺 19:55).
  • Lỗi workflow repo danh-muc (đồng bộ DNSE, đặt lệnh) và bang-thi-truong (vòng bảng): cùng GiamSat, tin có nhãn repo.
  • Ngày nghỉ lễ (cong_cu/ngay_nghi.json, cập nhật hằng tuần): không gọi việc trong phiên (NGHI_LE_BO: DNSE, xin OTP, vòng
    bảng, cảnh báo mua + tổng kết, báo cáo danh mục), không báo máy Mac / bảng đứng; 20:05 lịch quá 15 ngày chưa cập nhật → nhắn.
  • Máy Mac (cùng nhịp 5 phút, T2–T6 08:30–15:10): job của repo kín chờ máy self-hosted > 10 phút (Mac ngủ / tắt / mất
    mạng → vòng đồng bộ DNSE, lệnh đứng) → nhắn Telegram NGAY 1 tin / đợt; máy nhận việc lại → 1 tin báo đã ổn.
Chỉ dùng thư viện chuẩn (không cần pip). Log chỉ in tên workflow / giờ.
  python cong_cu/dong_ho.py --phut 340            # trên Actions (GH_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID)
  python cong_cu/dong_ho.py --thu "2026-11-06 06:43"   # in workflow sẽ gọi ở thời điểm đó (không gọi thật)
  python cong_cu/dong_ho.py --gac loc_quy_b.yml --lich "7 23 * * 0-4"   # job gac: in "chay=true|false"
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import ngay_nghi as NN                                              # noqa: E402 – cùng thư mục cong_cu

VN = timezone(timedelta(hours=7))
API = "https://api.github.com"

# (workflow, "phút giờ ngày tháng thứ" giờ VN – thứ 1 = T2 … 7 = CN, inputs, trễ tối đa (phút) vẫn gọi bù).
# Mỗi dòng ứng đúng 1 lịch cron (UTC) trong file workflow – tests/test_dong_ho.py đối chiếu.
LICH = [
    ("loc_quy_b.yml", "7 6 * * 1-5", {}, 180),
    ("tra_cuu_web.yml", "41 6 * * 1-6", {}, 300),
    ("tra_cuu_web.yml", "45 15 * * 1-5", {"sau_phien": "true"}, 120),  # lượt nhẹ sau phiên: ghép nến ngày cho biểu đồ
    ("quant_web.yml", "3 8 * * 1-6", {}, 600),                              # mục Quant trang Tra cứu – sau dữ liệu tra cứu sáng
    ("canh_bao.yml", "43 6 * * 1-5", {"vong": "sang"}, 240),          # vòng sáng tự gọi vòng chiều → danh mục → tổng kết
    ("canh_bao.yml", "53 10 * * 1-5", {"vong": "chieu"}, 200),        # dự phòng: xếp hàng sau vòng sáng
    ("canh_bao.yml", "20 15 * * 1-5", {"che_do": "tong_ket"}, 120),   # dự phòng: đã gửi thì không gửi lặp
    ("canh_bao.yml", "7 9 * * 6", {"che_do": "lich_su"}, 600),
    ("kiem_thu.yml", "41 7 * * 1-5", {}, 600),
    ("danh_muc.yml", "30 8 * * 1-5", {"lich": "30 1 * * 1-5"}, 120),        # chỉ chạy khi nhap.txt có lệnh
    ("danh_muc.yml", "50 14 * * 1-5", {"lich": "50 7 * * 1-5"}, 120),       # dự phòng lượt vòng chiều gọi 15:02
    ("nhip_thi_truong.yml", "45 8 * * 1-5", {}, 150),
    ("nhip_thi_truong.yml", "43 12 * * 1-5", {}, 120),
    ("quet_dinh_ky.yml", "20 14 * * 1-5", {"lich": "20 7 * * 1-5"}, 420),   # tự chờ 15:02
    ("bang_thi_truong.yml", "10 15 * * 1-5", {}, 60),
    ("bang_thi_truong.yml", "7 19 * * 1-5", {"chuan_bi": "true"}, 240),
    ("gia_lap.yml", "30 16 * * 1-5", {}, 50),
    ("gia_lap.yml", "30 17 * * 1-5", {}, 50),
    ("gia_lap.yml", "53 18 * * 1-5", {}, 60),
    ("suc_khoe.yml", "55 19 * * 1-5", {}, 240),
    ("kiem_du_lieu.yml", "17 20 * * *", {}, 200),                          # dữ liệu trang + bản sao lưu còn mới không (tự gọi lại)
    ("kho_quy.yml", "41 20 * * *", {}, 240),                              # NAV quỹ mở (lịch GitHub hay tới 03–05 giờ sáng)
    ("tong_ket_tuan.yml", "17 20 * * 5", {}, 240),
    ("bctc_moi_dem.yml", "13 22 * * *", {}, 300),
    ("doc_bctn.yml", "17 22 * * *", {}, 300),
    ("lenh_tele.yml", "37 * * * *", {}, 40),
    ("nhin_truoc.yml", "23 10 * * 6", {}, 600),                             # test dưới đồng hồ giả ở các mốc sắp tới
    ("tra_cuu.yml", "53 7 * * 6", {"lich": "53 0 * * 6"}, 600),
    ("kho_bctc.yml", "47 0 * * 7", {"lich": "47 17 * * 6"}, 600),
    ("kho_bctc.yml", "37 1 * * *", {"lich": "37 18 * * *"}, 240),         # bổ sung đêm: mã mới HOSE, UPCoM + BCTC dài VNDirect
    ("ke_hoach_dhcd.yml", "23 0 * * *", {"con_lai": "HOSE,HNX,UPCOM"}, 240),  # kế hoạch ĐHCĐ mã còn lại
    ("tai_nen_15p.yml", "43 1 * * 7", {}, 600),
    ("boi_so_nganh.yml", "13 3 * * 7", {}, 600),
    ("vi_mo.yml", "47 5 * * *", {}, 30),                                   # tab Vĩ mô: sau phiên Mỹ (vàng chốt 05:00)
    ("vi_mo.yml", "37 12 * * *", {}, 120),                                 # giữa ngày
    ("vi_mo.yml", "37 19 * * *", {}, 180),                                 # sau phiên VN (SJC, TPCP HNX)
    ("backtest_quy_b.yml", "13 9 1 * *", {}, 1440),
    ("backtest.yml", "17 2 2 * *", {}, 1440),
    # repo kín danh-muc – chạy trên máy Mac (như may_mac/bat_vong.sh): Mac ngủ thì lần chạy chờ, Mac thức là chạy
    # đồng bộ DNSE 10' / lần trong phiên (25/11/2026: mỗi lượt 1 lần ~30 giây – thay vòng suốt buổi chết khi Mac ngủ):
    # 08:35 … 11:45, 12:45 … 15:05 (lượt 14:55 trước danh mục 15:02, 15:05 lượt chốt). Mac ngủ → lượt chờ, không gọi chồng
    ("danh-muc/dnse_dong_bo.yml", "35-55/10 8 * * 1-5", {}, 8),
    ("danh-muc/dnse_dong_bo.yml", "5-55/10 9-10 * * 1-5", {}, 8),
    ("danh-muc/dnse_dong_bo.yml", "5-45/10 11 * * 1-5", {}, 8),
    ("danh-muc/dnse_dong_bo.yml", "45,55 12 * * 1-5", {}, 8),
    ("danh-muc/dnse_dong_bo.yml", "5-55/10 13-14 * * 1-5", {}, 8),
    ("danh-muc/dnse_dong_bo.yml", "5 15 * * 1-5", {}, 8),
    ("danh-muc/dat_lenh.yml", "40 8 * * 1-5", {}, 20),                       # xin mã giao dịch (Smart OTP)
    ("danh-muc/dat_lenh.yml", "5 9 * * 1-5", {}, 20),     # xin lại nếu 08:40 chưa duyệt (có mã thì im) – lịch GitHub 09:05
                                                          # hay trễ / bỏ (12 & 13/11/2026: OTP 08:40 hết hạn, 09:05 không chạy)
    # repo kín gia_vang (25/11/2026): lịch GitHub 16:07 tới trễ 7–12 giờ → gọi đúng giờ (token DANH_MUC_TOKEN_GHI phải có
    # repo gia_vang, quyền Actions: Read and write; thiếu → cảnh báo, lượt lịch trễ vẫn chạy và tự ghi đúng ngày)
    ("gia_vang/gia_vang.yml", "7 16 * * 1-6", {}, 240),
    # repo bang-thi-truong (13/11/2026): vòng bảng thị trường ~30 giây / lượt (bang_rieng/bang.yml) – sáng / chiều. 29/12/2026:
    # gọi 08:35 / 12:35 (trước 08:50 / 12:50) – chừa giờ cho GitHub cấp máy trễ; job tới sớm thì chờ tới 09:00 / 13:00
    # (vong_bang.CUA_SO). Trễ tối đa giữ mốc cuối cũ 11:20 / 14:50. (22 & 25/12/2026 bảng trống tới 13:15 KHÔNG phải do xếp
    # hàng: máy chạy từ 12:50 nhưng Vietcap trả HTTP 400 suốt 10', job thoát rồi chạy lại 13:13–13:15.)
    ("bang-thi-truong/bang.yml", "35 8 * * 1-5", {}, 165),
    ("bang-thi-truong/bang.yml", "35 12 * * 1-5", {}, 135),
]
BO_NEU_DANG_CHAY = {"danh-muc/dnse_dong_bo.yml", "danh-muc/dat_lenh.yml",   # đang chạy / chờ máy Mac → không gọi thêm
                    "bang-thi-truong/bang.yml"}
# lỗi lần đầu → tự chạy lại job lỗi 1 lần (dựng dữ liệu / trang: lỗi hay do nguồn chập chờn, chạy lại không gửi tin trùng)
CHAY_LAI = {"bang_thi_truong.yml", "tra_cuu_web.yml", "bctc_moi_dem.yml", "doc_bctn.yml", "loc_quy_b.yml",
            "kho_bctc.yml", "boi_so_nganh.yml", "ke_hoach_dhcd.yml", "tra_tai_lieu.yml", "tai_nen_15p.yml", "kho_quy.yml",
            "quant_web.yml", "vi_mo.yml", "bang.yml"}                            # repo bang-thi-truong: vòng bảng chết giữa buổi → chạy lại
# 29/12/2026 (chủ quỹ: "làm chữa lỗi trước"): việc chỉ dựng dữ liệu, lần 2 vẫn lỗi (nguồn chết lâu hơn vài phút) → chờ CHO_LAN_2
# phút, chạy lại lần nữa rồi mới nhắn
CHAY_LAI_2 = {"tra_cuu_web.yml", "quant_web.yml", "vi_mo.yml", "kho_bctc.yml", "kho_quy.yml", "bctc_moi_dem.yml", "doc_bctn.yml",
              "boi_so_nganh.yml", "ke_hoach_dhcd.yml", "tra_tai_lieu.yml"}
CHO_LAN_2 = 30
KHONG_BAO = {"dong_ho.yml", "kiem_thu.yml",                       # kiem_thu tự nhắn khi lỗi
             "doc_trang.yml", "chan_doan.yml", "dnse_kiem.yml",     # công cụ bấm tay – người bấm tự xem
             "du_phong_ctck.yml",
             "thu_kenh_tele.yml",
             "trien_khai.yml",                                      # bang-thi-truong Pages (chập chờn – BangTre theo dõi bảng đứng)
             "dat_lenh_thu.yml"}                                    # danh-muc: thử đặt lệnh bấm tay
LOI = ("failure", "timed_out", "startup_failure")
# việc LẶP 10' / lần (máy Mac): 1 lượt lỗi lẻ (Mac ngủ đúng lúc job đang chạy, DNSE chập chờn) mà lượt SAU chạy ổn → tự hồi,
# không nhắn; lượt sau cũng lỗi, hoặc quá TU_HOI_CHO phút chưa có lượt nào xong → nhắn như thường (25/11/2026)
# 29/12/2026 (tin gọn): thêm bang_thi_truong.yml (15–30' / lượt, Vietcap từ chối máy này máy khác) – tự chạy lại trước, vẫn lỗi
# mà lượt sau ổn → không nhắn
TU_HOI = {"dnse_dong_bo.yml", "bang_thi_truong.yml"}
TU_HOI_CHO = 40
GIAM_SAT_GIAY = 300
# 02/01/2027: bảng lỗi gần như chỉ vì Vietcap từ chối ĐÚNG máy GitHub vừa mượn (25/28 lần trong 8 ngày, 1/8 số lượt) – chạy lại là
# sang máy khác. Chờ vòng giám sát 5' thì bảng trễ 3–13' → việc này xét MỖI PHÚT (chỉ lượt lỗi lần đầu, 1 lệnh gọi / phút).
CHAY_LAI_NGAY = {"bang_thi_truong.yml"}
QUAN_TRONG = {"canh_bao.yml", "danh_muc.yml", "dat_lenh.yml", "dnse_dong_bo.yml"}   # ảnh hưởng lệnh / danh mục → tin có chuông;
                                                                    # workflow khác lỗi → tin im lặng (không kêu / rung)
MAC_CHO_PHUT = 10                                                   # job chờ máy Mac quá ngần này → nhắn
# NGÀY NGHỈ LỄ (sở không giao dịch): cong_cu/ngay_nghi.json – job lich_nghi (Tong ket tuan, thứ Sáu) cập nhật hằng tuần
# (ngay_nghi.py: thư viện holidays mới nhất + cau_hinh + phiên thật VNINDEX + quét tin). Ngày lễ: không gọi việc trong
# phiên (NGHI_LE_BO), không báo "Mac chưa nhận việc" / "bảng đứng". 20:05: lịch quá HAN_CU ngày
# chưa cập nhật → nhắn.
NGHI_LE = frozenset(NN.doc())
# 02/01/2027: 01/01 vẫn canh mua cả ngày, gửi lại tổng kết của 31/12, báo cáo danh mục ghi thêm 1 dòng lịch sử cho ngày không có phiên
# → thêm cảnh báo mua, nhịp bảng, báo cáo danh mục. VẪN gọi: danh mục 08:30 (NGHI_LE_GIU – chỉ chạy khi chủ quỹ có nhập lệnh); bộ quét
# 14:20, giả lập, bảng (không gửi tin, tự biết ngày nghỉ) – để bộ đệm GitHub (xoá sau 7 ngày không dùng) sống qua Tết 8 ngày.
NGHI_LE_BO = {"danh-muc/dnse_dong_bo.yml", "danh-muc/dat_lenh.yml", "bang-thi-truong/bang.yml", "canh_bao.yml", "nhip_thi_truong.yml",
              "danh_muc.yml"}
NGHI_LE_GIU = {("danh_muc.yml", "30 8 * * 1-5")}
MAC_GIO = (("08:30", "11:40"), ("12:45", "15:10"))                 # T2–T6 giờ VN: đồng bộ DNSE 10' / lần, lệnh, đo trong
                                                                    # phiên – nghỉ trưa không báo (Mac ngủ trưa; lượt sáng cuối 11:45)
BANG_TRE_PHUT = 15                                                  # bảng thị trường không có lượt mới quá ngần này → nhắn
                                                                    # (29/12/2026: 4 → 15 – 15/22 tin kỹ thuật là bảng đứng)
# TỰ CỨU (29/12/2026): đứng BANG_CUU_PHUT phút → máy đang chạy bị kẹt thì huỷ, gọi máy mới (địa chỉ mạng khác – Vietcap hay từ
# chối riêng 1 máy); máy vừa lên chưa đủ BANG_CUU_CACH phút thì chờ; tối đa BANG_CUU_LAN lần / đợt đứng
BANG_CUU_PHUT, BANG_CUU_CACH, BANG_CUU_LAN = 5, 8, 4
BANG_GIO = (("09:20", "11:30"), ("13:05", "15:03"))                 # T2–T6 giờ VN: vòng bảng phải đang đẩy lượt 30 giây
KIEM_TOKEN = "5 20 * * *"                                           # giờ VN kiểm hạn token
TOKEN_CON_NGAY = 14


# ---------------------------------------------------------------- lịch kiểu cron (giờ VN)
def nghi_le(t):
    """t (datetime) rơi vào ngày nghỉ lễ của sở (giờ VN)? Có thư viện `holidays` thì hợp thêm lễ VN của nó."""
    d = t.astimezone(VN) if t.tzinfo else t
    if f"{d:%Y-%m-%d}" in NGHI_LE:
        return True
    try:
        import holidays
    except ImportError:
        return False
    return d.weekday() < 5 and d.date() in holidays.country_holidays("VN", years=d.year)


def _truong(f, gia_tri, nho, lon):
    if f == "*":
        return True
    for phan in f.split(","):
        buoc = 1
        if "/" in phan:
            phan, b = phan.split("/")
            buoc = int(b)
        if phan == "*":
            a, z = nho, lon
        elif "-" in phan:
            a, z = (int(x) for x in phan.split("-"))
        else:
            a = z = int(phan)
        if a <= gia_tri <= z and (gia_tri - a) % buoc == 0:
            return True
    return False


def _hop_ngay(n, th, thu, t, cron_gh):
    if cron_gh:                                                     # cron GitHub: thứ 0 = CN … 6 = T7 (7 cũng là CN)
        d = t.isoweekday() % 7
        hop_thu = _truong(thu, d, 0, 6) or (d == 0 and _truong(thu, 7, 0, 7))
    else:
        hop_thu = _truong(thu, t.isoweekday(), 1, 7)
    return _truong(n, t.day, 1, 31) and _truong(th, t.month, 1, 12) and hop_thu


def khop(lich, t, cron_gh=False):
    """t khớp lịch 'phút giờ ngày tháng thứ'? Mặc định bảng LICH (giờ VN, thứ 1 = T2 … 7 = CN); cron_gh=True: chuỗi cron
    của GitHub (so với t theo UTC, thứ 0 = CN)."""
    p, g, n, th, thu = lich.split()
    return _truong(p, t.minute, 0, 59) and _truong(g, t.hour, 0, 23) and _hop_ngay(n, th, thu, t, cron_gh)


def moc_gan_nhat(lich, bay_gio, tre, cron_gh=False):
    """Mốc khớp lịch gần nhất trong [bay_gio − tre phút, bay_gio] (làm tròn phút) → datetime hoặc None."""
    t = bay_gio.replace(second=0, microsecond=0)
    for k in range(int(tre) + 1):
        x = t - timedelta(minutes=k)
        if khop(lich, x, cron_gh):
            return x
    return None


def cac_moc(lich, tu, den, cron_gh=False):
    """Mọi mốc khớp lịch trong [tu, den) (tu tròn phút) – lọc theo ngày rồi giờ cho nhanh (kiểm bảng LICH ↔ cron)."""
    p, g, n, th, thu = lich.split()
    ngay = tu.replace(hour=0, minute=0, second=0, microsecond=0)
    while ngay < den:
        if _hop_ngay(n, th, thu, ngay, cron_gh):
            for h in range(24):
                if _truong(g, h, 0, 23):
                    for m in range(60):
                        x = ngay.replace(hour=h, minute=m)
                        if _truong(p, m, 0, 59) and tu <= x < den:
                            yield x
        ngay += timedelta(days=1)


# ---------------------------------------------------------------- GitHub API (thư viện chuẩn)
class GitHub:
    def __init__(self, repo, token):
        self.repo, self.token, self._nho = repo, token, {}

    def _goi(self, duong, du_lieu=None, phuong=None):
        req = urllib.request.Request(f"{API}/repos/{self.repo}/{duong}", method=phuong or ("POST" if du_lieu else "GET"),
                                     data=json.dumps(du_lieu).encode() if du_lieu is not None else None,
                                     headers={**({"Authorization": f"Bearer {self.token}"} if self.token else {}),
                                              "Accept": "application/vnd.github+json",
                                              "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "dong-ho"})
        with urllib.request.urlopen(req, timeout=30) as r:
            nd = r.read()
        return json.loads(nd) if nd else {}

    def lan_chay(self, wf, ttl=55):
        """Lần chạy gần nhất của workflow (đệm ttl giây – mỗi phút 1 lượt gọi / workflow)."""
        x = self._nho.get(wf)
        if x and time.time() - x[0] < ttl:
            return x[1]
        ds = self._goi(f"actions/workflows/{wf}/runs?per_page=30").get("workflow_runs") or []
        self._nho[wf] = (time.time(), ds)
        return ds

    def goi(self, wf, inputs=None, ref="main"):
        self._goi(f"actions/workflows/{wf}/dispatches", {"ref": ref, **({"inputs": inputs} if inputs else {})})
        self._nho.pop(wf, None)


def _thoi_diem(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def _tren_main(r):
    """Lần chạy trên nhánh main (lần chạy thử ở nhánh PR không tính là "đã chạy")."""
    return r.get("head_branch") in (None, "", "main")


def da_chay_tu(ds, moc, bo_id=None):
    """Có lần chạy nào trên main (mọi sự kiện, mọi trạng thái) tạo từ moc − 2 phút?"""
    nguong = moc - timedelta(minutes=2)
    return any(_thoi_diem(r["created_at"]) >= nguong for r in ds
               if r.get("id") != bo_id and r.get("created_at") and _tren_main(r))


def gac(gh, wf, lich_gh, bay_gio, run_id=None):
    """Job gac của lần chạy do LỊCH GitHub: mốc của cron lich_gh (UTC) gần nhất ≤ bay_gio (lùi ≤ 26 giờ – lịch trễ tới 8
    giờ); đã có lần chạy KHÁC (đồng hồ / bấm tay / lịch trùng) tạo từ mốc đó → (False, lý do): bỏ lượt trễ này. Không tìm
    thấy mốc / lỗi API → (True, lý do): thà chạy trùng còn hơn bỏ lượt."""
    try:
        moc = moc_gan_nhat(lich_gh, bay_gio.astimezone(timezone.utc), 26 * 60, cron_gh=True)
    except (ValueError, TypeError) as e:
        return True, f"lịch '{lich_gh}' lỗi ({e}) → chạy"
    if moc is None:
        return True, f"không thấy mốc lịch '{lich_gh}' → chạy"
    tre = int((bay_gio - moc).total_seconds() // 60)
    try:
        ds = gh.lan_chay(wf)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return True, f"không đọc được lần chạy ({str(e)[:60]}) → chạy"
    nguong = moc - timedelta(minutes=2)
    khac = [r for r in ds if str(r.get("id")) != str(run_id) and r.get("created_at") and _tren_main(r)
            and _thoi_diem(r["created_at"]) >= nguong]
    moc_vn = moc.astimezone(VN)
    if khac:
        r = min(khac, key=lambda r: r["created_at"])
        luc = _thoi_diem(r["created_at"]).astimezone(VN)
        return False, (f"lịch {moc_vn:%d/%m %H:%M} giờ VN tới trễ {tre}' – đã chạy lúc {luc:%H:%M} ({r.get('event')})"
                       " → bỏ lượt này")
    return True, f"lịch {moc_vn:%d/%m %H:%M} giờ VN (trễ {tre}') – chưa có lần chạy nào từ mốc → chạy"


# ---------------------------------------------------------------- đồng hồ
class DongHo:
    def __init__(self, gh, lich=None, in_ra=print, thu=False, gh_khac=None):
        self.gh, self.lich, self.in_ra, self.thu = gh, lich or LICH, in_ra, thu
        self.gh_khac = gh_khac or {}                                # "danh-muc" → GitHub(repo kín, token)
        self.xong = set()                                           # (wf, lịch, mốc) đã xét trong lượt chạy này
        self.da_bao = set()

    def _may(self, wf):
        """'danh-muc/x.yml' → (client repo kín | None, 'x.yml'); 'x.yml' → (client repo này, 'x.yml')."""
        if "/" not in wf:
            return self.gh, wf
        repo, ten = wf.split("/", 1)
        return self.gh_khac.get(repo), ten

    def buoc(self, bay_gio):
        """Xét mọi dòng lịch tại bay_gio → [(wf, inputs, mốc)] đã gọi."""
        da_goi = []
        for wf, lich, inputs, tre in self.lich:
            moc = moc_gan_nhat(lich, bay_gio, tre)
            if moc is None or (wf, lich, moc) in self.xong:
                continue
            if wf in NGHI_LE_BO and (wf, lich) not in NGHI_LE_GIU and nghi_le(moc):                   # sở nghỉ: không gọi việc trong phiên
                self.xong.add((wf, lich, moc))
                self.in_ra(f"{bay_gio:%d/%m %H:%M} ngày nghỉ lễ – không gọi {wf} (mốc {moc:%H:%M})")
                continue
            gh, ten = self._may(wf)
            if gh is None:                                          # chưa có token repo kín → bỏ (báo 1 lần)
                self.xong.add((wf, lich, moc))
                if wf not in self.da_bao:
                    self.da_bao.add(wf)
                    self.in_ra(f"::warning::{wf}: thiếu secret DANH_MUC_TOKEN_GHI – không gọi được việc ở repo kín")
                continue
            try:
                ds = gh.lan_chay(ten)
                if wf in BO_NEU_DANG_CHAY and any(r.get("status") != "completed" for r in ds):
                    self.xong.add((wf, lich, moc))                  # đang chạy / đang chờ máy Mac → để yên
                    continue
                if not da_chay_tu(ds, moc):
                    if not self.thu:
                        gh.goi(ten, {k: str(v) for k, v in inputs.items()})
                    da_goi.append((wf, inputs, moc))
                    tre_phut = int((bay_gio - moc).total_seconds() // 60)
                    self.in_ra(f"{bay_gio:%d/%m %H:%M} gọi {wf} {inputs or ''} (mốc {moc:%H:%M}"
                               + (f", bù trễ {tre_phut}'" if tre_phut > 1 else "") + ")")
                self.xong.add((wf, lich, moc))
            except urllib.error.HTTPError as e:
                if "/" in wf and e.code in (401, 403, 404):           # token repo kín thiếu quyền Actions / hết hạn
                    self.xong.add((wf, lich, moc))
                    self.in_ra(f"::warning::{bay_gio:%H:%M} {wf}: GitHub {e.code} – token DANH_MUC_TOKEN_GHI cần quyền "
                               "Actions: Read and write ở repo danh-muc (hoặc đã hết hạn)")
                elif 400 <= e.code < 500 and e.code not in (403, 408, 429):   # 404 / 422 (input sai…): thử lại cũng vậy
                    self.xong.add((wf, lich, moc))
                    self.in_ra(f"::warning::{bay_gio:%H:%M} {wf}: GitHub {e.code} – bỏ mốc {moc:%H:%M}")
                else:
                    self.in_ra(f"{bay_gio:%H:%M} ⚠ {wf}: GitHub {e.code} – phút sau thử lại")
            except Exception as e:                                  # mạng chập chờn… – đồng hồ không được dừng
                self.in_ra(f"{bay_gio:%H:%M} ⚠ {wf}: {type(e).__name__} {str(e)[:80]} – phút sau thử lại")
        return da_goi


class GiamSat:
    """Lần chạy trên main vừa lỗi (cập nhật từ `tu`) → CHAY_LAI lần đầu: chạy lại job lỗi; còn lại → 1 tin Telegram gộp.
    Mỗi (lần chạy, lượt) xét 1 lần. Log chỉ in tên workflow (repo công khai)."""

    def __init__(self, gh, tu, gui=None, in_ra=print, nhan=""):
        self.gh, self.tu, self.gui, self.in_ra, self.nhan = gh, tu, gui or nhan_tele, in_ra, nhan   # nhan: "[repo] "
        self.gui_to = gui or (lambda t: nhan_tele(t, im=False))      # QUAN_TRONG: có chuông
        self.da = set()

    def _ly_do_huy(self, r):
        """Lần chạy bị huỷ → "tay" (người bấm Cancel – "The run was canceled by @…") | "qua_gio" (vượt timeout-minutes –
        "exceeded the maximum execution time") | None (không đọc được chú thích: token thiếu quyền Checks…)."""
        try:
            for j in self.gh._goi(f"actions/runs/{r['id']}/jobs").get("jobs") or []:
                if j.get("conclusion") != "cancelled":
                    continue
                an = self.gh._goi(f"check-runs/{j['id']}/annotations")
                ms = " ".join(str(a.get("message", "")) for a in (an if isinstance(an, list) else []) if isinstance(a, dict))
                if "maximum execution time" in ms:
                    return "qua_gio"
                if "canceled by" in ms:
                    return "tay"
        except Exception:                                           # noqa: BLE001 – không rõ → báo như cũ
            return None
        return None

    def buoc(self, bay_gio=None, chi=None):
        """chi: tập workflow → chỉ xét các việc đó, lần chạy ĐẦU (chạy lại ngay); còn lại để vòng giám sát thường."""
        bay_gio = bay_gio or datetime.now(timezone.utc)
        ds = [r for r in self.gh._goi("actions/runs?branch=main&per_page=60").get("workflow_runs") or [] if _tren_main(r)]
        tin, to = [], False
        for r in sorted(ds, key=lambda r: r.get("updated_at") or ""):
            wf = (r.get("path") or "").split("/")[-1]
            if r.get("status") != "completed" or wf in KHONG_BAO or not r.get("updated_at"):
                continue
            if chi is not None and (wf not in chi or int(r.get("run_attempt") or 1) > 1 or r.get("conclusion") not in LOI):
                continue
            huy = r.get("conclusion") == "cancelled"
            # bị huỷ mà KHÔNG có lần chạy mới hơn thay thế (huỷ vì concurrency luôn có) → quá giờ (timeout) / huỷ tay → coi là lỗi
            if huy and any(x.get("path") == r.get("path") and (x.get("created_at") or "") > (r.get("created_at") or "")
                           for x in ds):
                continue
            if not huy and r.get("conclusion") not in LOI:
                continue
            luc = _thoi_diem(r["updated_at"])
            lan = int(r.get("run_attempt") or 1)
            cho_2 = wf in CHAY_LAI_2 and lan == 2 and not huy
            # đồng hồ đổi lượt đúng lúc đang chờ chạy lại lần 2 → lượt mới xét tiếp (đã chạy lại rồi thì lan = 3)
            if luc < self.tu - timedelta(minutes=CHO_LAN_2 + 10 if cho_2 else 0) or (r.get("id"), lan) in self.da:
                continue
            if cho_2:
                if any(x.get("path") == r.get("path") and x.get("conclusion") == "success"
                       and (x.get("created_at") or "") > (r.get("created_at") or "") for x in ds):
                    self.da.add((r.get("id"), lan))                 # lượt sau đã ổn → dữ liệu đã mới
                    continue
                if bay_gio - luc < timedelta(minutes=CHO_LAN_2):
                    continue
            sau_loi = False
            if wf in TU_HOI and not (wf in CHAY_LAI and lan == 1):      # việc tự chạy lại được: chạy lại ngay, không chờ
                sau = [x for x in ds if x.get("path") == r.get("path") and x.get("status") == "completed"
                       and (x.get("created_at") or "") > (r.get("created_at") or "")]
                if any(x.get("conclusion") == "success" for x in sau):
                    self.da.add((r.get("id"), lan))
                    self.in_ra(f"giám sát: {wf} lỗi lẻ {luc.astimezone(VN):%H:%M} – lượt sau đã ổn → không nhắn")
                    continue
                if not sau and bay_gio - luc < timedelta(minutes=TU_HOI_CHO):
                    continue                                        # chờ lượt sau (không ghi "đã xét")
                sau_loi = bool(sau)
            self.da.add((r.get("id"), lan))
            ly_do = self._ly_do_huy(r) if huy else None
            if ly_do == "tay":                                      # người tự bấm huỷ → không nhắn, không chạy lại
                self.in_ra(f"giám sát: {wf} bị huỷ tay {luc.astimezone(VN):%H:%M} → không nhắn")
                continue
            luc = luc.astimezone(VN)
            them = ((" (quá giờ – vượt thời gian chạy tối đa)" if ly_do == "qua_gio" else " (bị huỷ – quá giờ?)" if huy else "")
                    + (f" – đã tự chạy lại {lan - 1} lần, vẫn lỗi" if lan > 1 else "") + (" – lượt sau cũng lỗi" if sau_loi else ""))
            if wf in CHAY_LAI and lan == 1 or cho_2:
                try:
                    self.gh._goi(f"actions/runs/{r['id']}/{'rerun' if huy else 'rerun-failed-jobs'}", {}, "POST")
                    self.in_ra(f"giám sát: {wf} {'bị huỷ' if huy else 'lỗi'} {luc:%H:%M} → tự chạy lại")
                    continue
                except Exception as e:
                    them = f" – không tự chạy lại được ({type(e).__name__})"
            self.in_ra(f"giám sát: {wf} lỗi {luc:%H:%M}{them} → nhắn Telegram")
            to = to or wf in QUAN_TRONG
            tin.append(f"❌ {self.nhan}{r.get('name') or wf} lỗi lúc {luc:%H:%M}{them}\n{r.get('html_url', '')}")
        if tin:
            (self.gui_to if to else self.gui)(
                "🚨 Workflow lỗi (đồng hồ báo ngay):\n" + "\n".join(tin)
                + "\n→ bấm link xem log · chạy lại: nút Re-run jobs trên trang đó")
        return tin


class MayMac:
    """Trong phiên (T2–T6 MAC_GIO): job ở repo kín chạy trên máy Mac (nhãn self-hosted) đang CHỜ MÁY ≥ MAC_CHO_PHUT phút
    → Mac ngủ / tắt / mất mạng / runner dừng: vòng đồng bộ DNSE, xin mã OTP, lệnh đứng → 1 tin Telegram / đợt (không đợi tin
    🩺 tối). Hết job chờ: có job của đợt đã được máy nhận → 1 tin "đã nhận lại"; job bị huỷ hết → chỉ ghi log. Chờ hàng
    concurrency (lần chạy "pending") không tính – đó không phải lỗi máy. Log công khai: chỉ số job / phút, không tên việc."""

    def __init__(self, gh, gui=None, in_ra=print, cho=MAC_CHO_PHUT):
        self.gh, self.gui, self.in_ra, self.cho = gh, gui or (lambda t: nhan_tele(t, "chinh")), in_ra, cho
        self.dot = None                                             # đợt đang báo: {"tu": datetime, "job": {id: tên}}

    @staticmethod
    def trong_gio(bay_gio):
        t = bay_gio.astimezone(VN)
        return t.isoweekday() <= 5 and not nghi_le(t) and any(a <= f"{t:%H:%M}" < b for a, b in MAC_GIO)

    def _dang_cho(self, bay_gio):
        """[(job, tên việc, phút chờ)] – mọi job self-hosted đang chờ máy (mọi độ dài)."""
        out = []
        for r in self.gh._goi("actions/runs?status=queued&per_page=30").get("workflow_runs") or []:
            for j in self.gh._goi(f"actions/runs/{r['id']}/jobs?per_page=30").get("jobs") or []:
                if j.get("status") != "queued" or "self-hosted" not in (j.get("labels") or []):
                    continue
                tu = _thoi_diem(j.get("created_at") or r.get("created_at"))
                out.append((j, r.get("name") or j.get("name") or "?", (bay_gio - tu).total_seconds() / 60))
        return out

    def buoc(self, bay_gio):
        """→ tin đã gửi (chuỗi) | None."""
        if not self.trong_gio(bay_gio):
            return None
        cho = self._dang_cho(bay_gio)
        lau = [x for x in cho if x[2] >= self.cho]
        if self.dot is not None:
            self.dot["job"].update({j["id"]: ten for j, ten, _ in lau})
            if cho:                                                 # còn job chờ máy → đợt chưa xong, không nhắn lặp
                return None
            dot, self.dot = self.dot, None
            nhan = []
            for jid in dot["job"]:
                j = self.gh._goi(f"actions/jobs/{jid}")
                if j.get("started_at") and j.get("status") != "queued" and j.get("conclusion") != "cancelled":
                    nhan.append(_thoi_diem(j["started_at"]))
            if not nhan:
                self.in_ra(f"máy Mac: việc chờ đã bị huỷ ({len(dot['job'])} job) – chưa thấy máy nhận lại")
                return None
            luc = min(nhan).astimezone(VN)
            tin = (f"✅ Máy Mac đã nhận việc lại lúc {luc:%H:%M} (chờ máy từ {dot['tu']:%H:%M}, "
                   f"{int((luc - dot['tu']).total_seconds() // 60)} phút)")
            self.in_ra(f"máy Mac: đã nhận việc lại {luc:%H:%M} → nhắn Telegram")
            self.gui(tin)
            return tin
        if not lau:
            return None
        tu = min(bay_gio - timedelta(minutes=p) for _, _, p in lau).astimezone(VN)
        self.dot = {"tu": tu, "job": {j["id"]: ten for j, ten, _ in lau}}
        dong = sorted({f"• {ten} – chờ {int(p)}'" for _, ten, p in lau})
        tin = (f"🖥 Máy Mac CHƯA NHẬN VIỆC – {len(lau)} việc chờ máy từ {tu:%H:%M}:\n" + "\n".join(dong)
               + "\n→ Vòng đồng bộ DNSE / lệnh đang đứng: Mac ngủ / tắt / mất mạng? Đánh thức Mac, cắm điện, kiểm Wi-Fi – "
                 "máy thức là runner tự nhận việc (bot báo lại khi đã nhận).")
        self.in_ra(f"máy Mac: {len(lau)} job chờ máy ≥ {self.cho}' → nhắn Telegram")
        self.gui(tin)
        return tin


class BangTre:
    """Trong giờ giao dịch (T2–T6 BANG_GIO): vòng bảng thị trường repo bang-thi-truong (bang.yml – mỗi lượt 30 giây 1 commit
    nhánh "nhanh") không có lượt mới > BANG_TRE_PHUT phút → 1 tin / đợt (kênh hệ thống), có lượt mới lại → chỉ ghi log
    (29/12/2026 – tin gọn: bỏ tin "chạy lại").
    Ngày nghỉ (vòng ghi commit "Nghỉ <ngày>") → im. Log công khai: chỉ phút."""

    def __init__(self, gh, gui=None, in_ra=print, tre=BANG_TRE_PHUT):
        self.gh, self.gui, self.in_ra, self.tre = gh, gui or nhan_tele, in_ra, tre
        self.dot = None                                             # lượt cuối lúc bắt đầu đợt đứng
        self.cuu, self.luc_cuu = 0, None                            # số lần / lúc tự gọi máy mới trong đợt đứng này

    @staticmethod
    def trong_gio(bay_gio):
        t = bay_gio.astimezone(VN)
        return t.isoweekday() <= 5 and not nghi_le(t) and any(a <= f"{t:%H:%M}" < b for a, b in BANG_GIO)

    def _cuu(self, bay_gio):
        """Bảng đang đứng: không máy nào chạy → gọi; máy chạy quá BANG_CUU_CACH phút mà bảng vẫn đứng → huỷ, gọi máy mới."""
        cach = timedelta(minutes=BANG_CUU_CACH)
        if self.cuu >= BANG_CUU_LAN or (self.luc_cuu and bay_gio - self.luc_cuu < cach):
            return
        ds = [r for r in self.gh._goi("actions/workflows/bang.yml/runs?per_page=10").get("workflow_runs") or []
              if r.get("status") != "completed"]
        if any(bay_gio - _thoi_diem(r.get("run_started_at") or r["created_at"]) < cach for r in ds):
            return                                                  # máy vừa lên – chờ
        for r in ds:
            self.gh._goi(f"actions/runs/{r['id']}/cancel", {}, "POST")
        self.gh.goi("bang.yml")
        self.cuu, self.luc_cuu = self.cuu + 1, bay_gio
        self.in_ra(f"bảng thị trường: đứng → {'huỷ máy kẹt, ' if ds else ''}gọi máy mới (lần {self.cuu})")

    def buoc(self, bay_gio):
        """→ tin đã gửi | None."""
        if not self.trong_gio(bay_gio):
            return None
        c = (self.gh._goi("commits/nhanh") or {}).get("commit") or {}
        luc = _thoi_diem((c.get("committer") or {}).get("date"))
        if str(c.get("message") or "").startswith("Nghỉ") and f"{bay_gio.astimezone(VN):%Y-%m-%d}" in c["message"]:
            return None
        tuoi = (bay_gio - luc).total_seconds() / 60
        if tuoi <= 2:
            self.cuu, self.luc_cuu = 0, None
        elif tuoi >= BANG_CUU_PHUT:
            try:
                self._cuu(bay_gio)
            except Exception as e:                                  # noqa: BLE001 – không cứu được vẫn phải nhắn đúng hạn
                self.in_ra(f"bảng thị trường: không tự gọi lại được ({type(e).__name__} {str(e)[:80]})")
        if self.dot is not None:
            if tuoi > 2:
                return None
            self.dot = None
            self.in_ra(f"bảng thị trường: chạy lại {luc.astimezone(VN):%H:%M}")
            return None
        elif tuoi >= self.tre:
            self.dot = luc
            tin = (f"Bảng thị trường ĐỨNG – lượt 30 giây cuối lúc {luc.astimezone(VN):%H:%M} ({int(tuoi)} phút trước)"
                   + (f", đã tự gọi máy mới {self.cuu} lần chưa được" if self.cuu else "")
                   + f". Vòng ở repo {self.gh.repo} không chạy? Trang tạm dùng bản Pages (cũ ≤ 15'). Xem: "
                   f"https://github.com/{self.gh.repo}/actions")
        else:
            return None
        self.in_ra(f"bảng thị trường: đứng {int(tuoi)} phút → nhắn Telegram")
        self.gui(tin)
        return tin


def han_token(token):
    """Ngày hết hạn token (header github-authentication-token-expiration) → datetime | None (không hạn / lỗi)."""
    if not token:
        return None
    req = urllib.request.Request(f"{API}/rate_limit", headers={"Authorization": f"Bearer {token}", "User-Agent": "dong-ho"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            h = r.headers.get("github-authentication-token-expiration")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return datetime.now(timezone.utc)                      # đã hết hạn / bị thu hồi
        return None
    except (urllib.error.URLError, OSError):
        return None
    if not h:
        return None
    return doc_han(h)


def doc_han(h):
    """'2026-12-01 00:00:00 UTC' / '2026-12-01 00:00:00 -0800' → datetime (UTC) | None."""
    h = h.strip().replace(" UTC", " +0000")
    for dd in ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S"):
        try:
            t = datetime.strptime(h, dd)
            return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
        except ValueError:
            pass
    return None


def nhan_tele(noi_dung, kenh="he_thong", im=None):
    """kenh "he_thong" (workflow lỗi, token – kênh hệ thống & giả lập TELEGRAM_*_HE_THONG; chưa đặt → bot chính) · "chinh"
    (bot chính – máy Mac chưa nhận việc: ảnh hưởng lệnh / cắt lỗ trong phiên). im = tin im lặng (vẫn vào Telegram, điện
    thoại không kêu / rung); None → im với kênh hệ thống và tin "✅ đã ổn lại" (29/12/2026)."""
    im = (kenh == "he_thong" or noi_dung.startswith("✅")) if im is None else im
    tk, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if kenh == "he_thong" and os.environ.get("TELEGRAM_TOKEN_HE_THONG") and os.environ.get("TELEGRAM_CHAT_ID_HE_THONG"):
        tk, chat = os.environ["TELEGRAM_TOKEN_HE_THONG"], os.environ["TELEGRAM_CHAT_ID_HE_THONG"]
    if not tk or not chat:
        return False
    du_lieu = urllib.parse.urlencode({"chat_id": chat, "text": noi_dung,
                                      **({"disable_notification": "true"} if im else {})}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{tk}/sendMessage", data=du_lieu, timeout=30).read()
        return True
    except (urllib.error.URLError, OSError):
        return False


REPO_KIN = "mihhle2006-beep/danh-muc"
REPO_VANG = "mihhle2006-beep/gia_vang"
WF_THU_QUYEN = "dnse_dong_bo.yml"


def _ma_http(token, phuong, duong):
    """Mã trạng thái HTTP của 1 lời gọi API GitHub bằng token (không đọc / in nội dung)."""
    req = urllib.request.Request(f"{API}/{duong}", method=phuong, data=b"" if phuong in ("PUT", "POST") else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "dong-ho"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError):
        return None


def kiem_quyen(token, repo=None, goi=None):
    """Token repo kín đủ quyền chưa? → {"doc_code", "doc_actions", "ghi_actions", "ghi_vang": True / False / None (lỗi mạng)}.
    Ghi Actions thử bằng PUT …/enable workflow vòng đồng bộ DNSE ĐANG bật (không đổi gì, cần Actions: Read and write)."""
    repo = repo or os.environ.get("DANH_MUC_REPO") or REPO_KIN
    goi = goi or (lambda ph, d: _ma_http(token, ph, d))
    thu = {"doc_code": ("GET", f"repos/{repo}/commits?per_page=1"),
           "doc_actions": ("GET", f"repos/{repo}/actions/workflows/{WF_THU_QUYEN}/runs?per_page=1"),
           "ghi_actions": ("PUT", f"repos/{repo}/actions/workflows/{WF_THU_QUYEN}/enable"),
           "ghi_vang": ("PUT", f"repos/{REPO_VANG}/actions/workflows/gia_vang.yml/enable")}
    out = {}
    for k, (ph, d) in thu.items():
        m = goi(ph, d)
        out[k] = None if m is None else 200 <= m < 300
    return out


TEN_QUYEN = {"doc_code": "Contents (đọc / ghi danh mục)", "doc_actions": "Actions – đọc (tin 🩺 máy Mac)",
             "ghi_actions": "Actions – ghi (đồng hồ bật vòng DNSE 08:35)",
             "ghi_vang": "Actions – ghi repo gia_vang (đồng hồ gọi 16:07; token phải tích thêm repo này)"}


def kiem_token(bay_gio, in_ra=print):
    """Token repo kín sắp / đã hết hạn hoặc thiếu quyền → Telegram (tên secret + ngày / quyền; không in token)."""
    canh = []
    tk = os.environ.get("DANH_MUC_TOKEN_GHI", "").strip()
    if tk:
        q = kiem_quyen(tk)
        thieu = [TEN_QUYEN[k] for k, v in q.items() if v is False]
        in_ra("Quyền DANH_MUC_TOKEN_GHI: " + " · ".join(f"{TEN_QUYEN[k]} {'OK' if v else 'THIẾU' if v is False else '?'}"
                                                         for k, v in q.items()))
        if thieu:
            canh.append("• DANH_MUC_TOKEN_GHI thiếu quyền: " + ", ".join(thieu)
                        + " → GitHub → Settings → Developer settings → Fine-grained tokens → token này → Edit → Add permissions")
    for ten in ("DANH_MUC_TOKEN_GHI",):
        h = han_token(os.environ.get(ten))
        if h is None:
            continue
        con = (h - bay_gio.astimezone(timezone.utc)).days
        in_ra(f"Token {ten}: hết hạn {h:%d/%m/%Y} (còn {con} ngày)")
        if con < TOKEN_CON_NGAY:
            canh.append(f"• {ten}: {'ĐÃ HẾT HẠN' if con < 0 else f'hết hạn {h:%d/%m/%Y} (còn {con} ngày)'}")
    if canh:
        nhan_tele("⚠ Token GitHub sắp / đã hết hạn – bot, bộ lọc, web sẽ ngừng khi hết:\n" + "\n".join(canh)
                  + "\n→ GitHub → Settings → Developer settings → Personal access tokens: tạo token mới (quyền như cũ), dán vào "
                    "canh-bao-mua → Settings → Secrets and variables → Actions (cùng tên).")
    return canh


def kiem_lich(bay_gio, in_ra=print):
    """Lịch nghỉ (ngay_nghi.json) quá NN.HAN_CU ngày chưa cập nhật / hỏng → Telegram kênh hệ thống. → tin | None."""
    t = NN.tuoi(bay_gio=bay_gio.astimezone(VN))
    in_ra(f"Lịch nghỉ giao dịch: cập nhật {'?' if t is None else f'{t} ngày'} trước")
    if t is not None and t <= NN.HAN_CU:
        return None
    tin = (f"⚠ Lịch nghỉ giao dịch {'không đọc được' if t is None else f'chưa cập nhật {t} ngày'} (cong_cu/ngay_nghi.json) – "
           "job lich_nghi của Tong ket tuan (20:17 thứ Sáu) không chạy / lỗi. Chạy tay: canh-bao-mua → Actions → Tong ket "
           "tuan → Run workflow (tích chi_lich_nghi). Đồng hồ vẫn dùng lịch cũ / dự phòng.")
    nhan_tele(tin)
    return tin


def luot_khac_dang_chay(gh, run_id, cho=180, in_ra=print):
    """Lượt dong_ho CŨ HƠN còn chạy? Chờ ≤ cho giây (lượt cũ vừa gọi lượt này thì sắp xong) → True nếu vẫn còn."""
    het = time.time() + cho
    while True:
        try:
            ds = gh._goi("actions/workflows/dong_ho.yml/runs?status=in_progress&per_page=20").get("workflow_runs") or []
        except Exception as e:                                      # không đọc được → coi như không có (chạy trùng vô hại)
            in_ra(f"Không kiểm được đồng hồ khác ({type(e).__name__}) → chạy")
            return False
        cu = [r for r in ds if r.get("id") and run_id and int(r["id"]) < int(run_id)]
        if not cu:
            return False
        if time.time() >= het:
            in_ra(f"Đã có đồng hồ khác đang chạy (#{cu[0]['id']}) → thoát")
            return True
        time.sleep(15)


def main(argv=None):
    p = argparse.ArgumentParser(description="Đồng hồ gọi workflow đúng giờ VN")
    p.add_argument("--phut", type=float, default=340, help="chạy bao nhiêu phút rồi tự gọi lượt sau")
    p.add_argument("--thu", default="", help="'YYYY-MM-DD HH:MM' giờ VN: chỉ in workflow sẽ gọi (không gọi)")
    p.add_argument("--gac", default="", help="tên file workflow: job gac – in 'chay=true|false' (ghi vào GITHUB_OUTPUT)")
    p.add_argument("--lich", default="", help="với --gac: chuỗi cron GitHub của lần chạy (github.event.schedule)")
    p.add_argument("--kiem_quyen", action="store_true", help="thử quyền + hạn token DANH_MUC_TOKEN_GHI (chỉ in mã / kết quả)")
    p.add_argument("--goi_vang", action="store_true", help="với --kiem_quyen: đủ quyền thì gọi luôn gia_vang.yml (chạy bù)")
    p.add_argument("--nghi_le", action="store_true", help="hôm nay (giờ VN) sở nghỉ lễ → mã thoát 0; ngày thường / T7 / CN → 1")
    a = p.parse_args(argv)
    if a.nghi_le:
        t = datetime.now(VN)
        return 0 if t.isoweekday() <= 5 and nghi_le(t) else 1
    if a.kiem_quyen:
        tk = os.environ.get("DANH_MUC_TOKEN_GHI", "").strip()
        if not tk:
            print("Thiếu secret DANH_MUC_TOKEN_GHI")
            return 1
        q = kiem_quyen(tk)
        for k, v in q.items():
            print(f"{'✔' if v else '✘' if v is False else '?'} {TEN_QUYEN[k]}: {'OK' if v else 'THIẾU QUYỀN' if v is False else 'lỗi mạng'}")
        h = han_token(tk)
        print(f"Hạn token: {f'{h:%d/%m/%Y}' if h else 'không hạn / không đọc được'}")
        if a.goi_vang and q.get("ghi_vang"):
            GitHub(REPO_VANG, tk).goi("gia_vang.yml")
            print("Đã gọi gia_vang.yml")
        return 0 if all(q.values()) else 1
    if a.gac:
        chay, ly_do = True, "không phải lịch → chạy"
        if a.lich:
            try:
                gh = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ.get("GH_TOKEN", ""))
                chay, ly_do = gac(gh, a.gac, a.lich, datetime.now(timezone.utc), os.environ.get("GITHUB_RUN_ID"))
            except Exception as e:                                  # job gac không bao giờ chặn nhầm
                chay, ly_do = True, f"lỗi {type(e).__name__} → chạy"
        print(ly_do, file=sys.stderr)
        print(f"chay={'true' if chay else 'false'}")
        return 0
    if a.thu:
        t = datetime.strptime(a.thu, "%Y-%m-%d %H:%M").replace(tzinfo=VN)
        for wf, lich, inputs, tre in LICH:
            m = moc_gan_nhat(lich, t, tre)
            if m:
                print(f"{wf} {inputs or ''} – mốc {m:%H:%M}")
        return 0
    repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ.get("GITHUB_RUN_ID")
    gh = GitHub(repo, os.environ["GH_TOKEN"])
    if luot_khac_dang_chay(gh, run_id):
        return 0
    tk_dm = os.environ.get("DANH_MUC_TOKEN_GHI", "").strip()
    chu = repo.split("/")[0]
    gh_khac = {"danh-muc": GitHub(os.environ.get("DANH_MUC_REPO") or "mihhle2006-beep/danh-muc", tk_dm),
               "bang-thi-truong": GitHub(os.environ.get("BANG_REPO") or f"{chu}/bang-thi-truong", tk_dm),
               "gia_vang": GitHub(os.environ.get("VANG_REPO") or f"{chu}/gia_vang", tk_dm)} if tk_dm else {}
    dh = DongHo(gh, gh_khac=gh_khac)
    gs = GiamSat(gh, datetime.now(timezone.utc) - timedelta(minutes=10))   # phủ khoảng nối giữa 2 lượt đồng hồ
    mac = MayMac(gh_khac["danh-muc"]) if gh_khac else None
    gs_bang = (GiamSat(gh_khac["bang-thi-truong"], datetime.now(timezone.utc) - timedelta(minutes=10), nhan="[bảng] ")
               if gh_khac else None)                                # repo bang-thi-truong: vòng bảng / kho nến lỗi
    tre = BangTre(gh_khac["bang-thi-truong"]) if gh_khac else None
    gs_dm = (GiamSat(gh_khac["danh-muc"], datetime.now(timezone.utc) - timedelta(minutes=10), nhan="[danh-muc] ")
             if gh_khac else None)                                  # đồng bộ DNSE / đặt lệnh chạy mà lỗi (13/11/2026)
    bat_dau, da_kiem, lan_gs, lan_tre = time.time(), None, 0.0, 0.0
    print(f"Đồng hồ chạy {a.phut:.0f} phút, {len(LICH)} dòng lịch", flush=True)
    while time.time() - bat_dau < a.phut * 60:
        bay_gio = datetime.now(VN)
        viec = [("lịch", lambda: dh.buoc(bay_gio))]
        m = moc_gan_nhat(KIEM_TOKEN, bay_gio, 30)
        if m and m != da_kiem:
            da_kiem = m
            viec.append(("token", lambda: kiem_token(bay_gio)))
            viec.append(("lịch nghỉ", lambda: kiem_lich(bay_gio)))
        if time.time() - lan_gs >= GIAM_SAT_GIAY:
            lan_gs = time.time()
            viec.append(("giám sát", gs.buoc))
            if mac:
                viec.append(("máy Mac", lambda: mac.buoc(bay_gio)))
            if gs_bang:
                viec.append(("giám sát bảng", gs_bang.buoc))
            if gs_dm:
                viec.append(("giám sát danh-muc", gs_dm.buoc))
        else:
            viec.append(("chạy lại ngay", lambda: gs.buoc(chi=CHAY_LAI_NGAY)))
        if tre and time.time() - lan_tre >= 60:                     # bảng đứng: xét mỗi phút
            lan_tre = time.time()
            viec.append(("bảng đứng", lambda: tre.buoc(bay_gio)))
        for ten, f in viec:                                         # mỗi phần 1 try: lịch lỗi không chặn giám sát…
            try:
                f()
            except urllib.error.HTTPError as e:
                print(f"⚠ {ten}: GitHub {e.code} – bỏ lượt" + (" (token thiếu quyền Actions: Read?)" if ten == "máy Mac" else ""))
            except Exception as e:                                  # lỗi lạ: in rồi chạy tiếp phút sau
                print(f"⚠ {ten}: {type(e).__name__}: {str(e)[:100]}")
        sys.stdout.flush()
        time.sleep(max(5, 60 - datetime.now(VN).second + 3))
    for lan in range(4):                                            # gọi lượt sau: thử 4 lần (chuỗi đứt → lịch dự phòng)
        try:
            gh.goi("dong_ho.yml")
            print("Hết lượt → đã gọi lượt đồng hồ tiếp theo")
            break
        except Exception as e:
            print(f"::warning::Không gọi được lượt sau ({type(e).__name__} {str(e)[:80]})"
                  + (" – thử lại" if lan < 3 else " – lịch dự phòng 2 giờ / lần sẽ khởi động lại"))
            time.sleep(20 * (lan + 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
