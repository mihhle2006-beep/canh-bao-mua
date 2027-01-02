# -*- coding: utf-8 -*-
"""Đồng hồ (cong_cu/dong_ho.py + dong_ho.yml) và job gác lịch trễ (gac.yml) – không gọi mạng."""
import glob
import io
import os
import sys
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

import yaml

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(GOC, "cong_cu"))
import dong_ho  # noqa: E402

VN = dong_ho.VN
UTC = timezone.utc
WF = os.path.join(GOC, ".github", "workflows")
KHONG_GAC = {"canh_bao.yml",        # vòng lặp: lượt trùng xếp hàng rồi tự thoát (hết giờ); tổng kết: cờ đã gửi + lịch trễ
                                    # sang hôm sau / cuối tuần tự thoát (test_canh_bao_tong_ket_lich_tre_thoat)
             "danh_muc.yml",        # job kiem tự chặn chạy trùng (lịch 14:50 chờ 15:03 xem đã chạy chưa)
             "nhip_thi_truong.yml",  # tự chặn khi có máy nhịp khác đang chạy
             "lenh_tele.yml"}       # đọc tin bot – chạy thêm vô hại
# workflow phân biệt lịch / bấm tay bằng input riêng (đồng hồ truyền input đó) thay vì input "lich"
INPUT_RIENG = {"canh_bao.yml": {"vong", "che_do"}, "bang_thi_truong.yml": {"chuan_bi"}, "ke_hoach_dhcd.yml": {"con_lai"},
               "tra_cuu_web.yml": {"sau_phien"}}


def _yml(ten):
    with open(os.path.join(WF, ten), encoding="utf-8") as f:
        return yaml.safe_load(f)


def _on(d):
    return d.get(True) or d.get("on") or {}


def _cron(d):
    return [x["cron"] for x in (_on(d).get("schedule") or [])]


def _inputs(d):
    wd = _on(d).get("workflow_dispatch") or {}
    return set((wd.get("inputs") or {}).keys())


class GiaGH:
    """GitHub giả: lần chạy theo workflow (created_at ISO UTC) + ghi lại các lần gọi."""

    def __init__(self, runs=None, loi=None):
        self.runs, self.loi, self.goi_ds = runs or {}, loi, []

    def lan_chay(self, wf):
        if self.loi:
            raise self.loi
        return self.runs.get(wf, [])

    def goi(self, wf, inputs=None, ref="main"):
        self.goi_ds.append((wf, inputs))
        self.runs.setdefault(wf, []).append({"id": 999, "created_at": datetime.now(UTC).isoformat(), "event": "workflow_dispatch"})


def _run(id_, luc_vn, event="workflow_dispatch"):
    return {"id": id_, "created_at": luc_vn.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event,
            "status": "completed"}


# ---------------------------------------------------------------- lịch
def test_khop_gio_vn_va_cron_github():
    thu5 = datetime(2026, 11, 5, 6, 50, tzinfo=VN)                      # thứ Năm
    assert dong_ho.moc_gan_nhat("43 6 * * 1-5", thu5, 240) == datetime(2026, 11, 5, 6, 43, tzinfo=VN)
    assert dong_ho.moc_gan_nhat("43 6 * * 1-5", thu5, 5) is None        # quá hạn gọi bù
    assert dong_ho.moc_gan_nhat("43 6 * * 1-5", datetime(2026, 11, 7, 6, 50, tzinfo=VN), 240) is None   # thứ Bảy
    assert dong_ho.khop("7 9 * * 6", datetime(2026, 11, 7, 9, 7, tzinfo=VN))
    assert dong_ho.khop("47 0 * * 7", datetime(2026, 11, 8, 0, 47, tzinfo=VN))                          # CN = 7
    # cron GitHub: thứ 0 = CN (UTC) – "43 23 * * 0-4" = 06:43 giờ VN T2–T6
    assert dong_ho.khop("43 23 * * 0-4", datetime(2026, 11, 8, 23, 43, tzinfo=UTC), cron_gh=True)       # CN UTC
    assert not dong_ho.khop("43 23 * * 0-4", datetime(2026, 11, 6, 23, 43, tzinfo=UTC), cron_gh=True)   # T6 UTC
    assert dong_ho.khop("11 */2 * * *", datetime(2026, 11, 6, 4, 11, tzinfo=UTC), cron_gh=True)
    assert not dong_ho.khop("11 */2 * * *", datetime(2026, 11, 6, 5, 11, tzinfo=UTC), cron_gh=True)
    assert dong_ho.khop("5,35 2-7 * * 1-5", datetime(2026, 11, 6, 7, 35, tzinfo=UTC), cron_gh=True)


def test_lich_dong_ho_khop_dung_cron_trong_workflow():
    """Mỗi dòng LICH (giờ VN) = đúng 1 lịch cron (UTC) của workflow; input gửi đi workflow phải nhận; workflow phân biệt
    lịch / bấm tay thì đồng hồ truyền "lich" = đúng chuỗi cron đó (hoặc input riêng)."""
    tu, den = datetime(2026, 10, 26, tzinfo=VN), datetime(2026, 12, 8, tzinfo=VN)    # qua 2 lần đầu tháng (lịch tháng)
    sai = []
    for wf, lich, inputs, tre in dong_ho.LICH:
        if "/" in wf:                                                   # repo kín danh-muc – test riêng
            continue
        d = _yml(wf)
        assert "workflow_dispatch" in _on(d), wf
        assert set(inputs) <= _inputs(d), f"{wf}: input {set(inputs) - _inputs(d)} không có trong workflow_dispatch"
        assert 0 < tre <= 1440, wf
        vn = {x.astimezone(UTC) for x in dong_ho.cac_moc(lich, tu, den)}
        assert vn, f"{wf} {lich}: không mốc nào"
        hop = [c for c in _cron(d) if set(dong_ho.cac_moc(c, tu.astimezone(UTC), den.astimezone(UTC), cron_gh=True)) == vn]
        if not hop:
            sai.append(f"{wf} '{lich}' không trùng lịch nào {_cron(d)}")
        elif "lich" in inputs:
            assert inputs["lich"] in hop, f"{wf}: lich={inputs['lich']} phải là {hop}"
    assert not sai, sai


def test_workflow_phan_biet_lich_thi_dong_ho_truyen_input():
    for ten in sorted({x[0] for x in dong_ho.LICH if "/" not in x[0]}):
        d = _yml(ten)
        jobs = {k: v for k, v in (d.get("jobs") or {}).items() if k != "gac"}
        nd = yaml.safe_dump(jobs, allow_unicode=True)
        if "github.event.schedule" not in nd and "event_name == 'schedule'" not in nd and 'event_name }}" = "schedule"' not in nd:
            continue
        can = INPUT_RIENG.get(ten, {"lich"})
        assert can & _inputs(d), f"{ten} xử lý lịch khác bấm tay nhưng không có input {can}"
        dong = [x for x in dong_ho.LICH if x[0] == ten]
        dat = [bool(can & set(x[2])) for x in dong]
        assert (any(dat) if ten in INPUT_RIENG else all(dat)), f"{ten}: đồng hồ phải truyền {can} ({dong})"


# ---------------------------------------------------------------- đồng hồ
def test_dong_ho_goi_dung_luc_va_khong_goi_lap():
    luc = datetime(2026, 11, 6, 6, 45, tzinfo=VN)                      # thứ Sáu 06:45
    gh = GiaGH({"loc_quy_b.yml": [_run(1, datetime(2026, 11, 6, 6, 7, 40, tzinfo=VN), "schedule")],
                "lenh_tele.yml": [_run(2, datetime(2026, 11, 6, 6, 36, tzinfo=VN))]})
    dh = dong_ho.DongHo(gh, in_ra=lambda *_: None)
    da = dh.buoc(luc)
    assert sorted(w for w, _ in gh.goi_ds) == ["canh_bao.yml", "tra_cuu_web.yml"]     # Lọc quỹ đã chạy đúng giờ → không gọi
    assert ("canh_bao.yml", {"vong": "sang"}) in gh.goi_ds
    assert all(isinstance(v, str) for _, i in gh.goi_ds for v in (i or {}).values())
    assert len(da) == 2
    assert dh.buoc(luc + timedelta(minutes=1)) == []                  # mốc đã xét → không gọi lặp
    # mốc mới (lenh_tele :37 mỗi giờ) – lần chạy cũ trước mốc không tính
    assert [w for w, _, _ in dh.buoc(datetime(2026, 11, 6, 7, 37, tzinfo=VN))] == ["lenh_tele.yml"]


def test_dong_ho_bu_tre_va_loi_api_thu_lai():
    log = []
    gh = GiaGH(loi=OSError("mạng"))
    dh = dong_ho.DongHo(gh, lich=[("kiem_thu.yml", "41 7 * * 1-5", {}, 600)], in_ra=log.append)
    assert dh.buoc(datetime(2026, 11, 6, 12, 0, tzinfo=VN)) == []
    assert "thử lại" in log[-1]
    gh.loi = None
    da = dh.buoc(datetime(2026, 11, 6, 12, 1, tzinfo=VN))            # phút sau: gọi bù (trễ 260')
    assert [w for w, _, _ in da] == ["kiem_thu.yml"] and "bù trễ 260'" in log[-1]
    thu = dong_ho.DongHo(GiaGH(), lich=[("kiem_thu.yml", "41 7 * * 1-5", {}, 600)], in_ra=lambda *_: None, thu=True)
    assert len(thu.buoc(datetime(2026, 11, 6, 7, 41, tzinfo=VN))) == 1 and thu.gh.goi_ds == []   # chạy thử: không gọi thật


def test_dong_ho_loi_4xx_bo_moc_loi_khac_thu_lai():
    import urllib.error

    class Loi(GiaGH):
        def goi(self, wf, inputs=None, ref="main"):
            raise urllib.error.HTTPError("u", self.ma, "x", {}, None)

    log = []
    gh = Loi()
    gh.ma = 422
    dh = dong_ho.DongHo(gh, lich=[("kiem_thu.yml", "41 7 * * 1-5", {}, 600)], in_ra=log.append)
    dh.buoc(datetime(2026, 11, 6, 7, 41, tzinfo=VN))
    assert "bỏ mốc" in log[-1] and len(dh.xong) == 1
    gh2 = Loi()
    gh2.ma = 502
    dh2 = dong_ho.DongHo(gh2, lich=[("kiem_thu.yml", "41 7 * * 1-5", {}, 600)], in_ra=log.append)
    dh2.buoc(datetime(2026, 11, 6, 7, 41, tzinfo=VN))
    assert "thử lại" in log[-1] and not dh2.xong
    # lần chạy ở nhánh PR không tính là đã chạy
    gh3 = GiaGH({"kiem_thu.yml": [{**_run(3, datetime(2026, 11, 6, 7, 42, tzinfo=VN)), "head_branch": "claude/x"}]})
    assert len(dong_ho.DongHo(gh3, lich=[("kiem_thu.yml", "41 7 * * 1-5", {}, 600)], in_ra=log.append)
               .buoc(datetime(2026, 11, 6, 7, 45, tzinfo=VN))) == 1


def test_doc_han_token():
    assert dong_ho.doc_han("2026-12-01 00:00:00 UTC") == datetime(2026, 12, 1, tzinfo=UTC)
    assert dong_ho.doc_han("2026-12-01 00:00:00 -0800") == datetime(2026, 12, 1, 8, tzinfo=UTC)
    assert dong_ho.doc_han("xx") is None


def test_dong_ho_viec_repo_kin_danh_muc():
    """Vòng đồng bộ DNSE / xin OTP ở danh-muc (máy Mac): gọi bằng token repo kín; đang chạy / chờ Mac → không gọi; token
    thiếu quyền (403) → bỏ mốc, cảnh báo; chưa có token → bỏ, cảnh báo 1 lần."""
    import urllib.error
    lich = [("danh-muc/dnse_dong_bo.yml", "35 8 * * 1-5", {"vong": "true"}, 360)]
    luc = datetime(2026, 11, 6, 9, 10, tzinfo=VN)
    dm = GiaGH({"dnse_dong_bo.yml": [_run(1, datetime(2026, 11, 6, 5, 35, tzinfo=VN))]})
    cb = GiaGH()
    da = dong_ho.DongHo(cb, lich=lich, in_ra=lambda *_: None, gh_khac={"danh-muc": dm}).buoc(luc)
    assert len(da) == 1 and dm.goi_ds == [("dnse_dong_bo.yml", {"vong": "true"})] and cb.goi_ds == []
    dang = GiaGH({"dnse_dong_bo.yml": [{**_run(2, datetime(2026, 11, 6, 6, 0, tzinfo=VN)), "status": "queued"}]})
    assert dong_ho.DongHo(cb, lich=lich, in_ra=lambda *_: None, gh_khac={"danh-muc": dang}).buoc(luc) == []
    assert dang.goi_ds == []

    class Cam(GiaGH):
        def goi(self, wf, inputs=None, ref="main"):
            raise urllib.error.HTTPError("u", 403, "Resource not accessible", {}, None)

    log = []
    dh = dong_ho.DongHo(cb, lich=lich, in_ra=log.append, gh_khac={"danh-muc": Cam()})
    dh.buoc(luc)
    assert "Actions: Read and write" in log[-1] and len(dh.xong) == 1
    log = []
    dh = dong_ho.DongHo(cb, lich=lich, in_ra=log.append)
    dh.buoc(luc)
    dh.buoc(luc + timedelta(minutes=1))
    assert len(log) == 1 and "DANH_MUC_TOKEN_GHI" in log[0]
    assert all(x[0] in ("danh-muc/dnse_dong_bo.yml", "danh-muc/dat_lenh.yml", "bang-thi-truong/bang.yml", "gia_vang/gia_vang.yml")
               for x in dong_ho.LICH if "/" in x[0])
    otp = [x[1] for x in dong_ho.LICH if x[0] == "danh-muc/dat_lenh.yml"]
    assert otp == ["40 8 * * 1-5", "5 9 * * 1-5"]                      # 09:05 xin lại OTP (lịch GitHub hay trễ / bỏ)


def test_dong_bo_dnse_10_phut_mot_luot_ngan():
    """25/11/2026: đồng bộ DNSE = lượt ngắn 10' / lần (vòng suốt buổi chết khi Mac ngủ) – đủ mốc 08:35 … 11:45 và
    12:45 … 15:05, không mốc nào giờ nghỉ trưa, không truyền "vong", trễ tối đa < 10' (không gọi bù chồng mốc sau)."""
    dong = [x for x in dong_ho.LICH if x[0] == "danh-muc/dnse_dong_bo.yml"]
    assert all(not x[2] and x[3] < 10 for x in dong)
    ngay = datetime(2026, 11, 25, tzinfo=VN)                                  # thứ Tư
    moc = sorted({m for x in dong for m in dong_ho.cac_moc(x[1], ngay, ngay + timedelta(days=1))})
    gio = [f"{m:%H:%M}" for m in moc]
    sang = [f"{h:02d}:{p:02d}" for h in range(8, 12) for p in range(5, 60, 10) if "08:35" <= f"{h:02d}:{p:02d}" <= "11:45"]
    chieu = [f"{h:02d}:{p:02d}" for h in range(12, 16) for p in range(5, 60, 10) if "12:45" <= f"{h:02d}:{p:02d}" <= "15:05"]
    assert gio == sang + chieu
    t7 = datetime(2026, 11, 28, tzinfo=VN)
    assert not any(list(dong_ho.cac_moc(x[1], t7, t7 + timedelta(days=1))) for x in dong)    # cuối tuần không gọi


def test_dong_ho_thu_in_ra():
    out = io.StringIO()
    with redirect_stdout(out):
        assert dong_ho.main(["--thu", "2026-11-06 14:52"]) == 0
    s = out.getvalue()
    assert "quet_dinh_ky.yml" in s and "danh_muc.yml" in s and "mốc 14:50" in s


# ---------------------------------------------------------------- gác lịch trễ
def test_gac_bo_lich_tre_khi_da_chay_tu_moc():
    lich = "7 23 * * 0-4"                                             # 06:07 giờ VN T2–T6
    tre = datetime(2026, 11, 6, 10, 24, tzinfo=VN)                    # GitHub chạy trễ 4 giờ
    dong_ho_goi = _run(5, datetime(2026, 11, 6, 6, 7, 20, tzinfo=VN))
    hom_qua = _run(4, datetime(2026, 11, 5, 6, 8, tzinfo=VN))
    chay, ly_do = dong_ho.gac(GiaGH({"loc_quy_b.yml": [hom_qua, dong_ho_goi, _run(9, tre, "schedule")]}),
                              "loc_quy_b.yml", lich, tre, run_id=9)
    assert chay is False and "06:07" in ly_do and "trễ 257'" in ly_do
    # chỉ có lần chạy hôm qua + chính nó → chạy
    chay, _ = dong_ho.gac(GiaGH({"loc_quy_b.yml": [hom_qua, _run(9, tre, "schedule")]}), "loc_quy_b.yml", lich, tre, 9)
    assert chay is True
    # lần chạy thử ở nhánh PR không tính
    nhanh = {**dong_ho_goi, "head_branch": "claude/thu"}
    assert dong_ho.gac(GiaGH({"loc_quy_b.yml": [nhanh]}), "loc_quy_b.yml", lich, tre, 9)[0] is True
    assert dong_ho.gac(GiaGH({"loc_quy_b.yml": [{**dong_ho_goi, "head_branch": "main"}]}), "loc_quy_b.yml", lich, tre, 9)[0] is False
    # lỗi API / lịch lạ → vẫn chạy (không bỏ lượt nhầm)
    assert dong_ho.gac(GiaGH(loi=OSError("x")), "loc_quy_b.yml", lich, tre, 9)[0] is True
    assert dong_ho.gac(GiaGH(), "loc_quy_b.yml", "61 99 * * *", tre, 9)[0] is True
    # lịch tháng (mùng 1 19:17 UTC) chạy trễ sang mùng 2
    t = datetime(2026, 12, 2, 4, 0, tzinfo=VN)
    assert dong_ho.gac(GiaGH({"backtest.yml": [_run(7, datetime(2026, 12, 2, 2, 18, tzinfo=VN))]}),
                       "backtest.yml", "17 19 1 * *", t, 9)[0] is False


def test_gac_main_khong_phai_lich_thi_chay():
    out = io.StringIO()
    with redirect_stdout(out):
        dong_ho.main(["--gac", "loc_quy_b.yml", "--lich", ""])
    assert out.getvalue().strip().splitlines()[-1] == "chay=true"


def test_workflow_co_gac_dung_cach():
    """Workflow có lịch mà đồng hồ gọi (trừ KHONG_GAC): job gac (chỉ khi lịch) + mọi job gốc needs gac, vẫn chạy khi gac
    bỏ qua / lỗi; job sau không bị bỏ theo vì gac bị bỏ qua."""
    can = {x[0] for x in dong_ho.LICH if "/" not in x[0]} - KHONG_GAC
    co = set()
    for f in sorted(glob.glob(os.path.join(WF, "*.yml"))):
        ten = os.path.basename(f)
        d = _yml(ten)
        jobs = d.get("jobs") or {}
        if "gac" not in jobs or ten == "gac.yml":
            continue
        co.add(ten)
        g = jobs["gac"]
        assert g["uses"] == "./.github/workflows/gac.yml" and g["with"]["wf"] == ten, ten
        assert g["if"] == "github.event_name == 'schedule'", ten
        assert g["permissions"].get("actions") in ("read", "write"), ten
        for k, j in jobs.items():
            if k == "gac":
                continue
            needs = j.get("needs") or []
            needs = [needs] if isinstance(needs, str) else needs
            assert needs, f"{ten}:{k} phải needs gac"
            dk = str(j.get("if", ""))
            assert "!cancelled()" in dk or "always()" in dk, f"{ten}:{k} bị bỏ theo khi gac bỏ qua: if={dk!r}"
            if "gac" in needs:
                assert "needs.gac.outputs.chay != 'false'" in dk, ten
    assert can <= co, f"thiếu job gac: {can - co}"
    gac = _yml("gac.yml")
    assert "workflow_call" in _on(gac)
    run = " ".join(s.get("run", "") for s in gac["jobs"]["gac"]["steps"])
    assert "dong_ho.py --gac" in run and "chay=true" in run                 # lỗi → chạy


def test_giam_sat_loi_tu_chay_lai_hoac_bao_ngay():
    tu = datetime(2026, 11, 6, 8, 0, tzinfo=UTC)

    def r(id_, wf, phut, kq="failure", lan=1, nhanh="main", tt="completed"):
        luc = (tu + timedelta(minutes=phut)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"id": id_, "path": f".github/workflows/{wf}", "name": wf.split(".")[0], "conclusion": kq, "run_attempt": lan,
                "head_branch": nhanh, "updated_at": luc, "created_at": luc, "status": tt, "html_url": f"https://x/{id_}"}

    class GH:
        def __init__(self):
            self.runs, self.post = [], []

        def _goi(self, duong, du_lieu=None, phuong=None):
            if phuong == "POST":
                self.post.append(duong)
                return {}
            return {"workflow_runs": self.runs}

    gh, gui, log = GH(), [], []
    gs = dong_ho.GiamSat(gh, tu, gui=gui.append, in_ra=log.append)
    gh.runs = [r(1, "tra_cuu_web.yml", 5),                     # dữ liệu → tự chạy lại, không nhắn
               r(2, "danh_muc.yml", 6),                        # → nhắn ngay
               r(3, "quet_dinh_ky.yml", 7, "success"),
               r(4, "canh_bao.yml", 8, "cancelled"),           # hủy (concurrency – có lần mới hơn) → bỏ qua
               r(8, "canh_bao.yml", 12, None, tt="queued"),     # lần mới hơn đang chờ
               r(5, "kiem_thu.yml", 9),                        # tự nhắn
               r(6, "canh_bao.yml", 9, nhanh="claude/x"),      # nhánh thử
               r(7, "gia_lap.yml", -30)]                       # trước lúc đồng hồ chạy
    tin = gs.buoc()
    assert gh.post == ["actions/runs/1/rerun-failed-jobs"]
    assert len(tin) == 1 and "danh_muc lỗi lúc 15:06" in tin[0] and len(gui) == 1
    assert all("tra_cuu_web" not in x for x in gui)
    assert gs.buoc() == [] and len(gui) == 1                  # đã xét → không nhắn / chạy lại lặp
    gh.runs = [r(1, "tra_cuu_web.yml", 30, lan=2)]            # chạy lại vẫn lỗi (nguồn chết lâu) → chờ 30' chạy lại lần nữa, chưa nhắn
    assert gs.buoc(tu + timedelta(minutes=59)) == [] and len(gh.post) == 1
    assert gs.buoc(tu + timedelta(minutes=61)) == [] and gh.post == ["actions/runs/1/rerun-failed-jobs"] * 2
    gh.runs = [r(1, "tra_cuu_web.yml", 80, lan=3)]            # vẫn lỗi → nhắn
    tin = gs.buoc()
    assert len(tin) == 1 and "đã tự chạy lại 2 lần, vẫn lỗi" in tin[0] and len(gh.post) == 2
    gh.runs = [r(9, "vi_mo.yml", 30, lan=2), r(10, "vi_mo.yml", 45, "success")]   # lượt sau đã ổn → thôi
    assert gs.buoc(tu + timedelta(minutes=90)) == [] and len(gh.post) == 2
    # đồng hồ đổi lượt đúng lúc đang chờ: lượt mới (bắt đầu 25' sau khi lỗi) vẫn chạy lại lần 2
    gs2 = dong_ho.GiamSat(gh, tu + timedelta(minutes=55), gui=gui.append, in_ra=log.append)
    gh.runs = [r(11, "quant_web.yml", 30, lan=2)]
    assert gs2.buoc(tu + timedelta(minutes=62)) == [] and gh.post[-1] == "actions/runs/11/rerun-failed-jobs"
    assert dong_ho.CHAY_LAI_2 <= dong_ho.CHAY_LAI
    # bảng bị Vietcap từ chối máy: vòng mỗi phút chỉ chạy lại lượt bảng lỗi LẦN ĐẦU, việc khác để vòng 5' (không mất tin)
    n, g = len(gh.post), len(gui)
    gs3 = dong_ho.GiamSat(gh, tu, gui=gui.append, in_ra=log.append)
    gh.runs = [r(20, "bang_thi_truong.yml", 31), r(21, "danh_muc.yml", 32), r(22, "bang_thi_truong.yml", 33, lan=2),
               r(23, "bang_thi_truong.yml", 20, "cancelled")]
    assert gs3.buoc(tu + timedelta(minutes=34), chi=dong_ho.CHAY_LAI_NGAY) == [] and len(gui) == g
    assert gh.post[n:] == ["actions/runs/20/rerun-failed-jobs"]
    assert gs3.buoc(tu + timedelta(minutes=35), chi=dong_ho.CHAY_LAI_NGAY) == [] and len(gh.post) == n + 1   # không gọi lặp
    assert len(gs3.buoc(tu + timedelta(minutes=36))) == 1 and "danh_muc" in gui[-1]
    assert dong_ho.CHAY_LAI_NGAY <= dong_ho.CHAY_LAI
    assert not any("http" in x for x in log)                  # log công khai: chỉ tên workflow
    # bị huỷ KHÔNG có lần mới hơn (deploy Pages quá 10' – 05/11/2026) → coi là lỗi: CHAY_LAI chạy lại cả lần chạy
    gh.runs = [r(20, "bang_thi_truong.yml", 40, "cancelled")]
    assert gs.buoc() == [] and gh.post[-1] == "actions/runs/20/rerun"
    gh.runs = [r(21, "danh_muc.yml", 41, "cancelled")]
    tin = gs.buoc()
    assert len(tin) == 1 and "bị huỷ" in tin[0]


def test_dong_ho_yml():
    d = _yml("dong_ho.yml")
    assert d["permissions"]["actions"] == "write"
    assert _cron(d), "cần lịch dự phòng khởi động lại chuỗi"
    j = d["jobs"]["dong_ho"]
    assert "refs/heads/main" in j["if"]
    run = " ".join(s.get("run", "") for s in j["steps"])
    phut = float(run.split("--phut")[1].split()[0])
    assert phut + 10 <= j["timeout-minutes"] <= 360
    env = {k for s in j["steps"] for k in (s.get("env") or {})}
    assert {"GH_TOKEN", "TELEGRAM_TOKEN", "DANH_MUC_TOKEN_GHI"} <= env
    assert "print(os.environ" not in open(os.path.join(GOC, "cong_cu", "dong_ho.py"), encoding="utf-8").read()


def test_kiem_quyen_token():
    """Thử quyền token repo kín bằng mã HTTP: đọc commit, đọc lần chạy Actions, PUT enable (ghi Actions, không đổi gì)."""
    goi_ds = []

    def gia(ma_ghi):
        def goi(ph, d):
            goi_ds.append((ph, d))
            return ma_ghi if ph == "PUT" else 200
        return goi
    assert dong_ho.kiem_quyen("x", "o/r", gia(204)) == {"doc_code": True, "doc_actions": True, "ghi_actions": True,
                                                              "ghi_vang": True}
    assert goi_ds[-2:] == [("PUT", "repos/o/r/actions/workflows/dnse_dong_bo.yml/enable"),
                           ("PUT", "repos/mihhle2006-beep/gia_vang/actions/workflows/gia_vang.yml/enable")]
    # token chưa tích repo gia_vang → GitHub 404 (29/12/2026: lượt 16:07 không gọi được) → THIẾU đúng dòng đó
    q = dong_ho.kiem_quyen("x", "o/r", lambda ph, d: 404 if "gia_vang" in d else 204)
    assert q["ghi_vang"] is False and q["ghi_actions"] is True and set(q) == set(dong_ho.TEN_QUYEN)
    assert dong_ho.kiem_quyen("x", "o/r", gia(403))["ghi_actions"] is False
    assert dong_ho.kiem_quyen("x", "o/r", lambda ph, d: None) == {"doc_code": None, "doc_actions": None, "ghi_actions": None,
                                                                         "ghi_vang": None}


def test_kiem_token_canh_bao(monkeypatch):
    het = datetime(2026, 11, 15, tzinfo=UTC)
    monkeypatch.setattr(dong_ho, "han_token", lambda tk: het if tk == "a" else None)
    gui = []
    monkeypatch.setattr(dong_ho, "nhan_tele", gui.append)
    monkeypatch.setenv("DANH_MUC_TOKEN_GHI", "a")
    monkeypatch.setattr(dong_ho, "kiem_quyen", lambda tk: {"doc_code": True, "doc_actions": True, "ghi_actions": True})
    monkeypatch.delenv("DANH_MUC_TOKEN_DOC", raising=False)
    log = []
    canh = dong_ho.kiem_token(datetime(2026, 11, 6, 20, 5, tzinfo=VN), in_ra=log.append)
    assert len(canh) == 1 and "còn 8 ngày" in canh[0] and len(gui) == 1 and "DANH_MUC_TOKEN_GHI" in gui[0]
    assert all("a" != x for x in log)
    gui.clear()
    assert dong_ho.kiem_token(datetime(2026, 10, 1, tzinfo=VN), in_ra=log.append) == [] and gui == []


def test_may_mac_khong_nhan_viec_bao_ngay_1_lan_va_bao_khi_nhan_lai():
    """Job self-hosted chờ máy ≥ 10' trong phiên → 1 tin / đợt; máy nhận → 1 tin "đã nhận lại"; ngoài phiên / chờ hàng
    concurrency / job GitHub-hosted → im."""
    T = datetime(2026, 11, 13, 9, 30, tzinfo=VN)                       # thứ Sáu

    def iso(t):
        return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    class GH:
        def __init__(self):
            self.runs, self.jobs, self.job1 = [], {}, {}

        def _goi(self, duong, du_lieu=None, phuong=None):
            if duong.startswith("actions/runs?"):
                assert "status=queued" in duong
                return {"workflow_runs": self.runs}
            if duong.startswith("actions/runs/"):
                return {"jobs": self.jobs.get(int(duong.split("/")[2]), [])}
            return self.job1[int(duong.split("/")[2])]

    gh, gui, log = GH(), [], []
    mac = dong_ho.MayMac(gh, gui=gui.append, in_ra=log.append)
    gh.runs = [{"id": 1, "name": "DNSE dong bo", "created_at": iso(T - timedelta(minutes=12))},
               {"id": 2, "name": "Kiem thu", "created_at": iso(T - timedelta(minutes=30))}]
    gh.jobs = {1: [{"id": 11, "status": "queued", "labels": ["self-hosted", "vn"], "created_at": iso(T - timedelta(minutes=12))}],
               2: [{"id": 21, "status": "queued", "labels": ["ubuntu-24.04"], "created_at": iso(T - timedelta(minutes=30))}]}
    assert mac.buoc(T - timedelta(minutes=5)) is None                  # mới chờ 7' → chưa báo
    tin = mac.buoc(T)
    assert tin and "Máy Mac CHƯA NHẬN VIỆC" in tin and "DNSE dong bo – chờ 12'" in tin and "09:18" in tin
    assert "Kiem thu" not in tin and len(gui) == 1                     # job GitHub-hosted chờ lâu: không phải lỗi Mac
    assert mac.buoc(T + timedelta(minutes=5)) is None and len(gui) == 1   # cùng đợt → không nhắn lặp
    gh.runs, gh.job1 = [], {11: {"id": 11, "status": "in_progress", "started_at": iso(T + timedelta(minutes=7))}}
    tin = mac.buoc(T + timedelta(minutes=10))
    assert tin and "đã nhận việc lại lúc 09:37" in tin and "19 phút" in tin and len(gui) == 2
    assert mac.buoc(T + timedelta(minutes=15)) is None and len(gui) == 2
    # đợt mới: job bị huỷ (không phải máy nhận) → chỉ ghi log
    gh.runs = [{"id": 3, "name": "Dat lenh", "created_at": iso(T)}]
    gh.jobs = {3: [{"id": 31, "status": "queued", "labels": ["self-hosted", "vn"], "created_at": iso(T)}]}
    assert mac.buoc(T + timedelta(minutes=20)) and len(gui) == 3
    gh.runs, gh.job1 = [], {31: {"id": 31, "status": "completed", "conclusion": "cancelled", "started_at": None}}
    assert mac.buoc(T + timedelta(minutes=25)) is None and len(gui) == 3 and "bị huỷ" in log[-1]
    # ngoài phiên / cuối tuần → không đọc API, không nhắn
    gh.runs = [{"id": 4, "name": "DNSE dong bo", "created_at": iso(T - timedelta(hours=3))}]
    gh.jobs = {4: [{"id": 41, "status": "queued", "labels": ["self-hosted", "vn"], "created_at": iso(T - timedelta(hours=3))}]}
    assert mac.buoc(T.replace(hour=16)) is None and mac.buoc(T + timedelta(days=1)) is None and len(gui) == 3
    assert mac.buoc(T.replace(hour=8, minute=29)) is None and mac.buoc(T.replace(hour=8, minute=30)) and len(gui) == 4
    # nghỉ trưa 11:40–12:45 (Mac ngủ trưa, vòng DNSE sáng đã dừng 11:45) → không nhắn; 12:45 còn chờ máy → nhắn
    mac.dot = None
    assert mac.buoc(T.replace(hour=11, minute=40)) is None and mac.buoc(T.replace(hour=12, minute=44)) is None
    assert mac.buoc(T.replace(hour=12, minute=45)) and len(gui) == 5
    assert not any("http" in x or "DNSE" in x or "Dat lenh" in x for x in log)   # log công khai: không tên việc / link


def test_kenh_telegram_he_thong_va_chinh(monkeypatch):
    """Workflow lỗi / token → kênh hệ thống (bot giả lập); máy Mac chưa nhận việc → bot chính (ảnh hưởng lệnh trong phiên).
    Chưa đặt kênh hệ thống → bot chính như cũ."""
    import urllib.parse
    gui = []

    class R:
        def read(self):
            return b"{}"
    monkeypatch.setattr(dong_ho.urllib.request, "urlopen",
                        lambda url, data=None, timeout=None: gui.append((url, urllib.parse.parse_qs(data.decode()))) or R())
    for k, v in {"TELEGRAM_TOKEN": "CHINH", "TELEGRAM_CHAT_ID": "1", "TELEGRAM_TOKEN_HE_THONG": "HT",
                 "TELEGRAM_CHAT_ID_HE_THONG": "2"}.items():
        monkeypatch.setenv(k, v)
    dong_ho.nhan_tele("lỗi")
    dong_ho.nhan_tele("mac", "chinh")
    dong_ho.MayMac(None).gui("mac 2")
    assert [("botHT" in u, c["chat_id"][0]) for u, c in gui] == [(True, "2"), (False, "1"), (False, "1")]
    monkeypatch.delenv("TELEGRAM_TOKEN_HE_THONG")
    dong_ho.nhan_tele("lỗi")
    assert "botCHINH" in gui[-1][0] and gui[-1][1]["chat_id"] == ["1"]
    # tin gọn 29/12/2026: tin kỹ thuật im lặng; máy Mac chưa nhận việc / workflow lệnh lỗi vẫn có chuông
    im = lambda: "disable_notification" in gui[-1][1]                                  # noqa: E731
    assert im()
    dong_ho.nhan_tele("🖥 Máy Mac CHƯA NHẬN VIỆC", "chinh")
    assert not im()
    dong_ho.nhan_tele("✅ Máy Mac đã nhận việc lại", "chinh")
    assert im()
    gs = dong_ho.GiamSat(None, None)
    gs.gui_to("danh_muc.yml lỗi")
    assert not im()
    gs.gui("vi_mo.yml lỗi")
    assert im()


def _bt(expr, sec):
    """Tính biểu thức ${{ … }} của GitHub (|| && ngoặc, secrets.X) bằng Python – secret thiếu = ''."""
    import re
    py = re.sub(r"!contains\((secrets\.\w+), ':'\)", r"(':' not in \1)", expr)
    py = py.replace("&&", " and ").replace("||", " or ")
    py = re.sub(r"secrets\.(\w+)", lambda m: repr(sec.get(m.group(1), "")), py)
    return eval(py)  # noqa: S307 – chỉ chuỗi hằng + and / or


def test_workflow_kenh_nghien_cuu_co_du_phong():
    """Báo cáo nghiên cứu: bot nghiên cứu riêng (TELEGRAM_TOKEN_NGHIEN_CUU → chat riêng của chủ quỹ) hoặc nhóm
    (TELEGRAM_CHAT_ID_NGHIEN_CUU, bot danh mục); chưa đặt gì → bot / chat cũ y như trước (không mất tin)."""
    import re
    goc = {"TELEGRAM_TOKEN": "CHINH", "TELEGRAM_CHAT_ID": "toi", "TELEGRAM_TOKEN_DANH_MUC": "DM",
           "TELEGRAM_CHAT_ID_DANH_MUC": "toi_dm"}
    so = 0
    for f in glob.glob(os.path.join(WF, "*.yml")):
        dong = open(f, encoding="utf-8").read().splitlines()
        for i, d in enumerate(dong):
            if "TELEGRAM_TOKEN:" not in d or "NGHIEN_CUU" not in d:
                continue
            tk = re.search(r"\$\{\{(.*?)\}\}", d).group(1)
            ch = re.search(r"\$\{\{(.*?)\}\}", dong[i + 1]).group(1)
            assert "TELEGRAM_CHAT_ID:" in dong[i + 1], (f, i)
            cu_tk = "DM" if tk.strip().startswith("secrets.TELEGRAM_TOKEN_NGHIEN_CUU || secrets.TELEGRAM_TOKEN_DANH_MUC") else "CHINH"
            cu_ch = "toi_dm" if "CHAT_ID_DANH_MUC" in ch else "toi"
            assert (_bt(tk, goc), _bt(ch, goc)) == (cu_tk, cu_ch), (f, "chưa đặt gì phải như cũ")
            assert (_bt(tk, {**goc, "TELEGRAM_TOKEN_NGHIEN_CUU": "NC"}), _bt(ch, {**goc, "TELEGRAM_TOKEN_NGHIEN_CUU": "NC"})) \
                == ("NC", "toi"), (f, "bot nghiên cứu → chat riêng chủ quỹ")
            assert (_bt(tk, {**goc, "TELEGRAM_CHAT_ID_NGHIEN_CUU": "-4"}), _bt(ch, {**goc, "TELEGRAM_CHAT_ID_NGHIEN_CUU": "-4"})) \
                == ("DM", "-4"), (f, "nhóm nghiên cứu → bot danh mục")
            sai = {**goc, "TELEGRAM_TOKEN_NGHIEN_CUU": "NC", "TELEGRAM_CHAT_ID_NGHIEN_CUU": "911:AA"}   # token để nhầm chỗ chat id
            assert (_bt(tk, sai), _bt(ch, sai)) == ("NC", "toi"), (f, "secret nhóm chứa token → bỏ qua")
            so += 1
    assert so >= 15


def test_bang_tre_bao_dung_va_chay_lai():
    """Vòng bảng thị trường (repo bang-thi-truong) không có lượt mới ≥ 15 phút trong giờ giao dịch → 1 tin / đợt; lượt mới lại →
    chỉ ghi log (29/12/2026 – tin gọn: trước 4 phút + tin "chạy lại"); ngoài giờ / ngày nghỉ (commit "Nghỉ <ngày>") im."""
    class Gh:
        repo = "chu/bang-thi-truong"

        def __init__(self):
            self.c = {"commit": {"committer": {"date": "2026-11-16T03:00:00Z"}, "message": "Bảng p/20261116/1200.json"}}

        def _goi(self, duong):
            assert duong == "commits/nhanh"
            return self.c
    gh, tin = Gh(), []
    bt = dong_ho.BangTre(gh, gui=tin.append, in_ra=lambda *_: None)
    t = lambda s: datetime.fromisoformat(s).replace(tzinfo=VN)                         # noqa: E731
    assert bt.buoc(t("2026-11-16 10:14")) is None                                     # 14 phút – chưa
    assert "ĐỨNG" in bt.buoc(t("2026-11-16 10:15")) and "10:00" in tin[0]
    assert bt.buoc(t("2026-11-16 10:20")) is None and len(tin) == 1                   # 1 tin / đợt
    gh.c["commit"]["committer"]["date"] = "2026-11-16T03:21:00Z"
    assert bt.buoc(t("2026-11-16 10:22")) is None and len(tin) == 1 and bt.dot is None    # chạy lại: không nhắn
    assert "10:21" in bt.buoc(t("2026-11-16 10:40")) and len(tin) == 2                # đứng đợt mới → báo lại
    assert bt.buoc(t("2026-11-16 12:00")) is None and bt.buoc(t("2026-11-14 10:30")) is None   # trưa / thứ Bảy
    gh.c["commit"] = {"committer": {"date": "2026-11-16T02:20:00Z"}, "message": "Nghỉ 2026-11-16"}
    assert bt.buoc(t("2026-11-16 10:30")) is None and len(tin) == 2


def test_bang_tre_tu_goi_may_moi():
    """29/12/2026: bảng đứng ≥ 5 phút → tự gọi máy mới (huỷ máy kẹt), không đợi người; máy vừa lên thì chờ; tối đa 4 lần / đợt; tin nhắn
    15 phút ghi rõ đã thử mấy lần; bảng chạy lại → đếm lại từ đầu."""
    class Gh:
        repo = "chu/bang-thi-truong"

        def __init__(self):
            self.cuoi, self.runs, self.post = "2026-11-16T03:00:00Z", [], []

        def _goi(self, duong, du_lieu=None, phuong=None):
            if phuong == "POST":
                self.post.append(duong)
                return {}
            if duong.startswith("actions/workflows/bang.yml/runs"):
                return {"workflow_runs": self.runs}
            return {"commit": {"committer": {"date": self.cuoi}, "message": "Bảng"}}

        def goi(self, wf):
            self.post.append(wf)
    gh, tin = Gh(), []
    bt = dong_ho.BangTre(gh, gui=tin.append, in_ra=lambda *_: None)
    t = lambda s: datetime.fromisoformat("2026-11-16 " + s).replace(tzinfo=VN)         # noqa: E731
    chay = lambda id_, luc: {"id": id_, "status": "in_progress", "created_at": luc, "run_started_at": luc}   # noqa: E731
    gh.runs = [chay(7, "2026-11-16T01:35:00Z"), {"id": 6, "status": "completed", "created_at": "2026-11-13T01:35:00Z"}]
    bt.buoc(t("10:04"))
    assert gh.post == []                                                              # mới đứng 4 phút
    bt.buoc(t("10:05"))
    assert gh.post == ["actions/runs/7/cancel", "bang.yml"]                           # máy kẹt → huỷ, gọi máy mới
    gh.runs = [chay(8, "2026-11-16T03:05:30Z")]
    bt.buoc(t("10:08"))
    bt.buoc(t("10:13"))
    assert len(gh.post) == 2                                                          # máy mới chưa đủ 8 phút → chờ
    gh.runs = []
    bt.buoc(t("10:14"))
    assert gh.post[2:] == ["bang.yml"]                                                # không máy nào chạy → gọi luôn
    assert "đã tự gọi máy mới 2 lần" in bt.buoc(t("10:15")) and len(tin) == 1
    bt.buoc(t("10:23")), bt.buoc(t("10:32")), bt.buoc(t("10:41")), bt.buoc(t("10:50"))
    assert gh.post.count("bang.yml") == 4                                             # tối đa 4 lần / đợt
    gh.cuoi = "2026-11-16T03:51:00Z"
    bt.buoc(t("10:52"))
    bt.buoc(t("10:56"))
    assert gh.post.count("bang.yml") == 5 and len(tin) == 1                           # đợt mới → đếm lại
    gh.cuoi = "2026-11-16T03:00:00Z"
    gh.goi = lambda wf: 1 / 0                                                         # không gọi được → vẫn nhắn đúng hạn
    bt2 = dong_ho.BangTre(gh, gui=tin.append, in_ra=lambda *_: None)
    assert "ĐỨNG" in bt2.buoc(t("10:20"))


def test_giam_sat_ghi_ten_repo():
    class Gh:
        def _goi(self, duong, *a):
            return {"workflow_runs": [{"id": 5, "path": ".github/workflows/kho.yml", "name": "Bang thi truong",
                                       "status": "completed", "conclusion": "failure", "head_branch": "main",
                                       "event": "workflow_dispatch", "updated_at": "2026-11-16T03:00:00Z",
                                       "created_at": "2026-11-16T02:00:00Z", "html_url": "u"}]}
    tin = []
    gs = dong_ho.GiamSat(Gh(), datetime(2026, 11, 16, tzinfo=UTC), gui=tin.append, in_ra=lambda *_: None, nhan="[bảng] ")
    gs.buoc()
    assert "❌ [bảng] Bang thi truong lỗi" in tin[0]
    assert "bang.yml" in dong_ho.CHAY_LAI and "trien_khai.yml" in dong_ho.KHONG_BAO


def test_giam_sat_danh_muc():
    """13/11/2026: đồng bộ DNSE / đặt lệnh ở repo danh-muc chạy mà lỗi → tin "[danh-muc]" (trước chỉ báo khi máy Mac không
    nhận việc); thử đặt lệnh bấm tay không báo."""
    class Gh:
        def _goi(self, duong, *a):
            return {"workflow_runs": [
                {"id": 7, "path": ".github/workflows/dnse_dong_bo.yml", "name": "Dong bo DNSE (may o Viet Nam)",
                 "status": "completed", "conclusion": "failure", "head_branch": "main", "event": "schedule",
                 "updated_at": "2026-11-16T03:00:00Z", "created_at": "2026-11-16T02:00:00Z", "html_url": "u"},
                {"id": 8, "path": ".github/workflows/dat_lenh_thu.yml", "name": "Thu dat lenh", "status": "completed",
                 "conclusion": "failure", "head_branch": "main", "event": "workflow_dispatch",
                 "updated_at": "2026-11-16T03:01:00Z", "created_at": "2026-11-16T03:00:00Z", "html_url": "v"}]}
    tin = []
    dong_ho.GiamSat(Gh(), datetime(2026, 11, 16, tzinfo=UTC), gui=tin.append, in_ra=lambda *_: None,
                    nhan="[danh-muc] ").buoc()
    assert len(tin) == 1 and "❌ [danh-muc] Dong bo DNSE" in tin[0] and "Thu dat lenh" not in tin[0]
    src = open(os.path.join(GOC, "cong_cu", "dong_ho.py"), encoding="utf-8").read()
    assert 'GiamSat(gh_khac["danh-muc"]' in src and '("giám sát danh-muc", gs_dm.buoc)' in src


def test_giam_sat_viec_lap_loi_le_tu_hoi_khong_nhan():
    """25/11/2026: đồng bộ DNSE 10' / lần – 1 lượt lỗi (Mac ngủ đúng lúc job chạy) mà lượt sau ổn → không nhắn; chưa có lượt
    sau → chờ (tối đa TU_HOI_CHO phút) rồi nhắn; lượt sau cũng lỗi → nhắn."""
    def r(id_, phut, kq):
        luc = (datetime(2026, 11, 25, 3, 0, tzinfo=UTC) + timedelta(minutes=phut)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"id": id_, "path": ".github/workflows/dnse_dong_bo.yml", "name": "Dong bo DNSE", "status": "completed",
                "conclusion": kq, "head_branch": "main", "updated_at": luc, "created_at": luc, "html_url": "u"}

    class Gh:
        runs = []

        def _goi(self, duong, *a):
            return {"workflow_runs": self.runs}

    gh, tin = Gh(), []
    gs = dong_ho.GiamSat(gh, datetime(2026, 11, 25, tzinfo=UTC), gui=tin.append, in_ra=lambda *_: None, nhan="[danh-muc] ")
    luc = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)
    gh.runs = [r(1, 0, "failure")]
    assert gs.buoc(luc + timedelta(minutes=5)) == []                                   # chờ lượt sau
    gh.runs = [r(1, 0, "failure"), r(2, 10, "success")]
    assert gs.buoc(luc + timedelta(minutes=11)) == [] and tin == []                    # lượt sau ổn → không nhắn
    gh.runs = [r(3, 20, "failure")]
    assert len(gs.buoc(luc + timedelta(minutes=20 + dong_ho.TU_HOI_CHO))) == 1        # quá lâu không lượt nào xong → nhắn
    gh.runs = [r(4, 30, "failure"), r(5, 40, "failure")]
    out = gs.buoc(luc + timedelta(minutes=41))
    assert len(out) == 1 and "lượt sau cũng lỗi" in out[0]


def test_giam_sat_bang_chay_lai_ngay_lan_2_loi_ma_luot_sau_on_thi_im():
    """29/12/2026 (tin gọn): bang_thi_truong lỗi → chạy lại ngay; lần 2 vẫn lỗi mà lượt kế tiếp ổn → không nhắn."""
    moc = datetime(2026, 12, 29, 12, 39, tzinfo=UTC)

    def r(id_, phut, kq, lan=1):
        luc = (moc + timedelta(minutes=phut)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"id": id_, "path": ".github/workflows/bang_thi_truong.yml", "name": "Bang", "status": "completed",
                "conclusion": kq, "head_branch": "main", "updated_at": luc, "created_at": luc, "html_url": "u",
                "run_attempt": lan}

    class Gh:
        runs, goi = [], []

        def _goi(self, duong, *a):
            if "rerun" in duong:
                self.goi.append(duong)
            return {"workflow_runs": self.runs}
    gh, tin = Gh(), []
    gs = dong_ho.GiamSat(gh, moc - timedelta(hours=1), gui=tin.append, in_ra=lambda *_: None)
    gh.runs = [r(1, 0, "failure")]
    assert gs.buoc(moc + timedelta(minutes=1)) == [] and gh.goi == ["actions/runs/1/rerun-failed-jobs"]   # chạy lại ngay
    gh.runs = [r(1, 2, "failure", 2)]
    assert gs.buoc(moc + timedelta(minutes=7)) == [] and tin == []                     # chờ lượt sau
    gh.runs = [r(1, 2, "failure", 2), r(2, 20, "success")]
    assert gs.buoc(moc + timedelta(minutes=25)) == [] and tin == [] and len(gh.goi) == 1


def test_giam_sat_huy_tay_khong_nhan_qua_gio_ghi_ro():
    """25/11/2026: lần chạy bị huỷ không có lần mới thay → đọc chú thích job: "canceled by @…" (bấm Cancel) → không nhắn,
    không tự chạy lại; "exceeded the maximum execution time" → nhắn "quá giờ"; không đọc được (thiếu quyền) → như cũ."""
    import urllib.error

    def r(id_, wf, phut):
        luc = (datetime(2026, 11, 25, 3, 0, tzinfo=UTC) + timedelta(minutes=phut)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"id": id_, "path": f".github/workflows/{wf}", "name": wf.split(".")[0], "status": "completed",
                "conclusion": "cancelled", "head_branch": "main", "updated_at": luc, "created_at": luc, "html_url": "u"}

    AN = {11: [{"message": "The run was canceled by @ai-do."}, {"message": "The operation was canceled."}],
          12: [{"message": "The job has exceeded the maximum execution time of 4h50m0s"}]}

    class Gh:
        post = []

        def _goi(self, duong, du_lieu=None, phuong=None):
            if phuong == "POST":
                self.post.append(duong)
                return {}
            if duong.startswith("actions/runs/") and duong.endswith("/jobs"):
                id_ = int(duong.split("/")[2])
                return {"jobs": [{"id": id_ + 10, "conclusion": "cancelled"}]}
            if duong.startswith("check-runs/"):
                id_ = int(duong.split("/")[1])
                if id_ not in AN:
                    raise urllib.error.HTTPError("u", 403, "Resource not accessible", {}, None)
                return AN[id_]
            return {"workflow_runs": [r(1, "tra_cuu_web.yml", 1), r(2, "nhip_thi_truong.yml", 2), r(3, "quet.yml", 3)]}

    gh, tin, log = Gh(), [], []
    out = dong_ho.GiamSat(gh, datetime(2026, 11, 25, tzinfo=UTC), gui=tin.append, in_ra=log.append).buoc(
        datetime(2026, 11, 25, 4, 0, tzinfo=UTC))
    assert gh.post == []                                                             # huỷ tay → không tự chạy lại
    assert any("tra_cuu_web.yml bị huỷ tay" in x for x in log) and not any("tra_cuu" in x for x in out)
    assert len(out) == 2 and "nhip_thi_truong lỗi" in out[0] and "quá giờ – vượt thời gian chạy tối đa" in out[0]
    assert "quet lỗi" in out[1] and "(bị huỷ – quá giờ?)" in out[1]                  # không đọc được chú thích → như cũ
    d = yaml.safe_load(open(os.path.join(WF, "dong_ho.yml"), encoding="utf-8"))
    assert d["permissions"].get("checks") == "read"


def test_ngay_nghi_le_khong_goi_viec_phien_khong_bao_mac_bang():
    """24/11/2026 (Ngày Văn hoá VN – sở nghỉ, thứ Ba): không gọi vòng DNSE / xin OTP / vòng bảng; vẫn gọi việc khác;
    không báo máy Mac / bảng đứng. Ngày thường kế tiếp: như cũ."""
    le = datetime(2026, 11, 24, 8, 41, tzinfo=VN)
    assert dong_ho.nghi_le(le) and not dong_ho.nghi_le(datetime(2026, 11, 25, 9, 0, tzinfo=VN))
    lich = [("danh-muc/dat_lenh.yml", "40 8 * * 1-5", {}, 20), ("bang-thi-truong/bang.yml", "50 8 * * 1-5", {}, 150),
            ("nhip_thi_truong.yml", "45 8 * * 1-5", {}, 150)]
    dm, bang, cb, log = GiaGH(), GiaGH(), GiaGH(), []
    dh = dong_ho.DongHo(cb, lich=lich, in_ra=log.append, gh_khac={"danh-muc": dm, "bang-thi-truong": bang})
    dh.buoc(datetime(2026, 11, 24, 8, 50, tzinfo=VN))
    assert dm.goi_ds == [] and bang.goi_ds == [] and cb.goi_ds == []
    assert sum("ngày nghỉ lễ" in x for x in log) == 3
    dh2 = dong_ho.DongHo(GiaGH(), lich=lich, in_ra=lambda *_: None, gh_khac={"danh-muc": dm, "bang-thi-truong": bang})
    dh2.buoc(datetime(2026, 11, 25, 8, 50, tzinfo=VN))
    assert len(dm.goi_ds) == 1 and len(bang.goi_ds) == 1
    for cls in (dong_ho.MayMac, dong_ho.BangTre):
        assert not cls.trong_gio(datetime(2026, 11, 24, 10, 0, tzinfo=VN))
        assert cls.trong_gio(datetime(2026, 11, 25, 10, 0, tzinfo=VN))
    assert dong_ho.MayMac(None, gui=lambda t: 1 / 0).buoc(datetime(2026, 11, 24, 10, 0, tzinfo=VN)) is None


def test_nghi_le_doc_tu_file_lich_chung():
    """Đồng hồ đọc lịch nghỉ cập nhật hằng tuần (cong_cu/ngay_nghi.json – tests/test_ngay_nghi.py)."""
    import ngay_nghi
    assert dong_ho.NGHI_LE == frozenset(ngay_nghi.doc()) and "2026-11-24" in dong_ho.NGHI_LE


def test_canh_bao_tong_ket_lich_tre_thoat():
    """09/12/2026: lịch tổng kết 15:20 (cron 20 8 * * 1-5) tới trễ sang sáng hôm sau (00:07 · 03:34 · 04:58) gửi lại cả bản
    vì cờ "đã gửi" theo ngày → workflow phải thoát khi lượt lịch tới cuối tuần hoặc trước 15:00 giờ VN."""
    import re
    s = open(os.path.join(WF, "canh_bao.yml"), encoding="utf-8").read()
    m = re.search(r'if \[ "\$\{\{ github\.event\.schedule \}\}" = "20 8 \* \* 1-5" \] && \{(.+?)\}; then\s*\n\s*echo "Lịch tổng kết tới trễ.*?exit 0',
                  s, re.S)
    assert m and "%u)\" -ge 6" in m.group(1) and "%H%M)\" -lt 1500" in m.group(1)
    assert s.index("Lịch tổng kết tới trễ") < s.index("python chay.py ${GIO:+--gio")    # trước lệnh chạy tổng kết


def _chay_ca_ngay(ngay):
    """Mọi việc đồng hồ thật (LICH) gọi trong 1 ngày → [(wf, inputs)] theo giờ."""
    t, gio = datetime.fromisoformat(ngay).replace(tzinfo=VN), {}

    class Gh(GiaGH):                                                 # giờ gọi = giờ đang giả (giờ máy thật: tới 28/01/2027 test tự hỏng)
        def goi(self, wf, inputs=None, ref="main"):
            super().goi(wf, inputs, ref)
            self.runs[wf][-1].update(created_at=gio["nay"].astimezone(UTC).isoformat(), status="completed")
    cb, khac = Gh(), {"danh-muc": Gh(), "bang-thi-truong": Gh(), "gia_vang": Gh()}
    dh = dong_ho.DongHo(cb, in_ra=lambda *_: None, gh_khac=khac)
    for p in range(0, 24 * 60, 5):
        gio["nay"] = t + timedelta(minutes=p)
        dh.buoc(gio["nay"])
    return cb.goi_ds, [x for g in khac.values() for x in g.goi_ds]


def test_ngay_le_nghi_viec_phien_van_cap_nhat_du_lieu():
    """01/01/2027: canh mua cả ngày, gửi lại tổng kết 31/12, ghi thêm dòng lịch sử danh mục. Thứ Năm 04/02 (Tết) so thứ Năm 28/01."""
    le, le_kin = _chay_ca_ngay("2027-02-04")
    thuong, thuong_kin = _chay_ca_ngay("2027-01-28")
    ten = {w for w, _ in le}
    assert not ten & {"canh_bao.yml", "nhip_thi_truong.yml"} and [w for w, _ in le_kin] == ["gia_vang.yml"]
    assert [i for w, i in le if w == "danh_muc.yml"] == [{"lich": "30 1 * * 1-5"}]         # lệnh chủ quỹ nhập vẫn được áp
    assert {"tra_cuu_web.yml", "bctc_moi_dem.yml", "loc_quy_b.yml", "vi_mo.yml", "suc_khoe.yml", "lenh_tele.yml", "quet_dinh_ky.yml",
            "gia_lap.yml"} <= ten
    assert {w for w, _ in thuong} - ten == {"canh_bao.yml", "nhip_thi_truong.yml"}
    assert {w for w, _ in thuong_kin} == {"dnse_dong_bo.yml", "dat_lenh.yml", "bang.yml", "gia_vang.yml"}
    assert sum(w == "danh_muc.yml" for w, _ in thuong) == 2
    t7, _ = _chay_ca_ngay("2027-02-06")                                                    # mùng 1 là thứ Bảy: vẫn chấm lịch sử tuần (giữ bộ đệm)
    assert ("canh_bao.yml", {"che_do": "lich_su"}) in t7


def test_lenh_nghi_le_va_workflow_dung_no(monkeypatch):
    class Gio(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.t.astimezone(tz)
    monkeypatch.setattr(dong_ho, "datetime", Gio)
    for t, ma in (("2027-02-04T09:00+07:00", 0), ("2027-01-01T00:10+07:00", 0), ("2026-12-31T23:50+07:00", 1), ("2027-02-06T09:00+07:00", 1),
                  ("2027-02-11T07:00+07:00", 1)):
        Gio.t = datetime.fromisoformat(t)
        assert dong_ho.main(["--nghi_le"]) == ma, t
    cb = open(os.path.join(WF, "canh_bao.yml"), encoding="utf-8").read()
    dk = cb[cb.index("# 02/01/2027: ngày nghỉ lễ"):cb.index("Ngày nghỉ lễ – sở không giao dịch")]
    assert all(x in dk for x in ("--nghi_le", "CHI_THU", "$MA", "$THU_NUT", "$HET", "github-actions[bot]", "schedule"))
    assert cb.index("Ngày nghỉ lễ – sở không giao dịch") < cb.index('if [ "$THU_NUT" = true ]; then')
    dm = yaml.safe_load(open(os.path.join(WF, "danh_muc.yml"), encoding="utf-8"))["jobs"]["kiem"]["steps"]
    assert dm[0]["with"]["sparse-checkout"] == "cong_cu" and "--nghi_le" in dm[1]["run"]
    assert dm[1]["run"].index("--nghi_le") < dm[1]["run"].index('!= "30 1 * * 1-5"')
