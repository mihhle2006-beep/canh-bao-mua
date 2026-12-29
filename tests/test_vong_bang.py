# -*- coding: utf-8 -*-
"""Vòng bảng thị trường (thi_truong/vong_bang.py – chạy ở repo bang-thi-truong): ô 30 giây, khung giờ, dọn file, vòng với
giờ giả, đẩy git (repo cục bộ) – không gọi mạng."""
import json
import os
import subprocess

import pandas as pd
import yaml

from thi_truong import vong_bang as V

T = pd.Timestamp


def test_o_va_ten_file():
    assert V.o_cua(T("2026-11-16 09:00:00")) == 1080 and V.o_cua(T("2026-11-16 09:00:29")) == 1080
    assert V.o_cua(T("2026-11-16 09:00:30")) == 1081
    assert V.ten_o(T("2026-11-16 09:00:31")) == "p/20261116/1081.json"
    assert V.ten_o(T("2026-11-16 00:00:05")) == "p/20261116/0000.json"
    assert round(V.cho_toi_o_sau(T("2026-11-16 09:00:12.5")), 3) == 18.5        # tới 09:00:30 + 1 giây


def test_khung_gio():
    assert V.cua_so(T("2026-11-16 08:34")) is None and V.cua_so(T("2026-11-16 08:35")) is not None   # 29/12/2026: sớm 15'
    assert V.cua_so(T("2026-11-16 11:36")) is None and V.cua_so(T("2026-11-16 12:34")) is None
    assert V.cua_so(T("2026-11-16 12:35")) is not None
    assert V.cua_so(T("2026-11-16 15:12")) is None and V.cua_so(T("2026-11-14 10:00")) is None   # thứ Bảy
    assert not V.dang_gd(T("2026-11-16 08:59")) and V.dang_gd(T("2026-11-16 09:00")) and V.dang_gd(T("2026-11-16 11:30"))
    assert not V.dang_gd(T("2026-11-16 11:31")) and not V.dang_gd(T("2026-11-16 12:59")) and V.dang_gd(T("2026-11-16 15:04"))
    assert not V.dang_gd(T("2026-11-16 15:05"))


def test_don_o(tmp_path):
    for ngay, n in (("20261113", 3), ("20261116", 14)):
        os.makedirs(tmp_path / "p" / ngay)
        for i in range(n):
            (tmp_path / "p" / ngay / f"{1000 + i:04d}.json").write_text("{}")
    V.don_o(str(tmp_path), giu=12)
    assert not (tmp_path / "p" / "20261113").exists()                      # ngày cũ hết file → xoá thư mục
    assert sorted(os.listdir(tmp_path / "p" / "20261116")) == [f"{1000 + i:04d}.json" for i in range(2, 14)]


def test_ma_giu():
    assert V.ma_giu(json.dumps({"danh_muc": ["AAA", "BBB", 3]})) == ["AAA", "BBB"]
    assert V.ma_giu(None) == [] and V.ma_giu("hỏng") == [] and V.ma_giu("{}") == []


class Xuat:
    def __init__(self):
        self.o, self.nen_ds, self.lm = [], [], 0

    def lam_moi(self):
        self.lm += 1
        return 2

    def nhanh(self, ten, du_lieu, nen=None):
        self.o.append((ten, json.loads(du_lieu)["cap_nhat"]))
        self.nen_phut = getattr(self, "nen_phut", []) + [nen]

    def nen(self, f):
        self.nen_ds.append(f)

    def nghi(self, ngay):
        self.ngay_nghi = ngay


class DongHo:
    def __init__(self, bat_dau):
        self.t = T(bat_dau)

    def luc(self):
        return self.t

    def ngu(self, giay):
        self.t += pd.Timedelta(seconds=giay)


def _chup(ra, loi_luc=()):
    def chup(cb, f, luc=None, in_tien_do=None):
        if f"{luc:%H:%M}" in loi_luc:
            raise ValueError("nguồn chập chờn")
        luc += pd.Timedelta(seconds=12)                                     # chụp mất ~12 giây
        with open(f, "w") as fh:
            fh.write("{}")
        return {"cap_nhat": f"{luc:%Y-%m-%d %H:%M:%S}"}
    return chup


def test_vong_buoi_sang(tmp_path):
    """Job 08:50: chờ tới 09:00, chụp mỗi ô 30 giây tới 11:31 (tên file mới mỗi lượt, không trùng / không sót ô), bản nền
    Pages 10' / lần + cuối buổi, 1 lượt lỗi không dừng vòng, thoát khi hết khung 11:36."""
    dh, x, log = DongHo("2026-11-16 08:50:10"), Xuat(), []
    ra = str(tmp_path / "du_lieu.json")

    def chup(cb, f, luc=None, in_tien_do=None):
        dh.t += pd.Timedelta(seconds=12)
        return _chup(ra, loi_luc=("10:15",))(cb, f, luc=luc, in_tien_do=in_tien_do)
    luot, loi = V.vong({}, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=chup, in_ra=log.append, nen_fn=lambda ds, luc: {"AAA": {"t0": 1}})
    ten = [t for t, _ in x.o]
    assert ten[0] == "p/20261116/1080.json" and ten[-1] == "p/20261116/1381.json"   # 09:00:01 → 11:30:31
    assert len(ten) == len(set(ten)) == luot == 302 - 2 and loi == 2               # 10:15:00 & 10:15:30 lỗi
    o = [int(t[-9:-5]) for t in ten]
    assert all(b - a in (1, 3) for a, b in zip(o, o[1:]))                          # liền ô (trừ 2 ô lỗi)
    assert 15 <= len(x.nen_ds) <= 17 and dh.t >= T("2026-11-16 11:36")              # 10' / lần + cuối buổi
    assert any("10:15:01" in d and "nguồn chập chờn" in d for d in log)
    assert all(n == {"AAA": {"t0": 1}} for n in x.nen_phut)                            # nến phút đi cùng mỗi lượt


def test_vong_chot_phien_va_chay_thu(tmp_path):
    dh, x = DongHo("2026-11-16 15:04:40"), Xuat()
    ra = str(tmp_path / "du_lieu.json")
    luot, loi = V.vong({}, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=_chup(ra), nen_fn=lambda ds, luc: {})
    assert (luot, loi) == (2, 0) and [t for t, _ in x.o] == ["p/20261116/1809.json", "p/20261116/1810.json"]  # 15:05:01 chốt
    assert len(x.nen_ds) == 2
    dh, x = DongHo("2026-11-14 20:00:00"), Xuat()                                 # thứ Bảy, chạy thử 3 lượt
    assert V.vong({}, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=_chup(ra), so_luot=3, nen_fn=lambda ds, luc: {}) == (3, 0)
    assert len(x.o) == 3
    dh, x = DongHo("2026-11-14 20:00:00"), Xuat()                                 # ngoài khung, không chạy thử → thoát
    assert V.vong({}, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=_chup(ra), nen_fn=lambda ds, luc: {}) == (0, 0)
    assert x.nen_ds == []


def test_git_day_ghi_de_1_commit(tmp_path):
    goc = tmp_path / "goc.git"
    subprocess.run(["git", "init", "-q", "--bare", str(goc)], check=True)
    g = V.Git(str(tmp_path / "lam"), "chu/bang-thi-truong", "tk", url=str(goc))
    d = g.thu_muc("nhanh")
    for i in range(3):
        (tmp_path / "lam" / "nhanh" / "a.json").write_text(json.dumps({"i": i}))
        g.day("nhanh", f"lượt {i}")
    so = subprocess.run(["git", "-C", str(goc), "rev-list", "--count", "nhanh"], capture_output=True, text=True).stdout
    assert so.strip() == "1" and json.loads(g.doc("nhanh", "a.json")) == {"i": 2} and os.path.isdir(d)
    assert g.doc("nhanh", "khong.json") is None and g.doc("khong-co", "a.json") is None


def test_workflow_bang_rieng():
    """Workflow vòng ở repo bang-thi-truong: checkout canh-bao-mua (công khai, không token), quyền tối thiểu, không đụng repo
    kín; đồng hồ gọi sáng / chiều; canh-bao-mua đồng bộ mọi bang_rieng/*.yml sang repo đó."""
    d = yaml.safe_load(open("bang_rieng/bang.yml", encoding="utf-8"))
    assert d["permissions"] == {"contents": "write", "actions": "write"}
    t = json.dumps(d, ensure_ascii=False)
    assert "DANH_MUC" not in t and "danh-muc" not in t and "secrets." not in t
    job = d["jobs"]["vong"]
    co = job["steps"][0]
    assert "checkout" in co["uses"] and co["with"]["persist-credentials"] is False and "token" not in co["with"]
    assert "thi_truong.vong_bang" in t and job["timeout-minutes"] <= 360
    tren = d.get("on") or d.get(True)
    assert tren["push"]["paths"] == [".github/workflows/bang.yml"] and "push' && '3'" in t    # đồng bộ xong → chạy thử 3 lượt
    import sys
    sys.path.insert(0, "cong_cu")
    import dong_ho
    bang = [x for x in dong_ho.LICH if x[0] == "bang-thi-truong/bang.yml"]
    assert [x[1] for x in bang] == ["35 8 * * 1-5", "35 12 * * 1-5"]                 # 29/12/2026: gọi sớm 08:35 / 12:35
    assert [x[3] for x in bang] == [165, 135]                                         # trễ tối đa vẫn tới 11:20 / 14:50
    for x in bang:                                                                    # mốc gọi nằm trong khung chạy của vòng
        h, m = int(x[1].split()[1]), int(x[1].split()[0])
        assert V.cua_so(T(f"2026-11-16 {h:02d}:{m:02d}")) is not None
    b = yaml.safe_load(open(".github/workflows/bang_thi_truong.yml", encoding="utf-8"))
    tb = json.dumps(b, ensure_ascii=False)
    assert "bang_rieng/*.yml" in tb and "chuan-bi" in tb and "du-lieu-nhanh" not in tb and "nhanh" not in b["jobs"]


def test_nen_phut_hom_nay(tmp_path, monkeypatch):
    """Nến 1' hôm nay (trang Tra cứu khung phút): mã = top GTGD lượt trước + mã đang giữ / bot / bộ lọc; tải từ 09:00 giờ VN;
    ghi n/<ngày>/<ô>/<MÃ>.json cùng commit lượt bảng, giữ 3 ô gần nhất."""
    from thi_truong import phut_web
    monkeypatch.chdir(tmp_path)
    (tmp_path / "giu.txt").write_text("ZZZ")
    monkeypatch.setenv("MA_GIU_FILE", str(tmp_path / "giu.txt"))
    monkeypatch.setattr("thi_truong.ma_them", lambda: [])
    out = {"loc": {"cot": ["ma", "san", "nganh", "gia", "pt", "gt"],
                   "dong": [["AAA", "HSX", 0, 10, 1, 50.0], ["BBB", "HSX", 0, 10, 1, 90.0], ["CCC", "HSX", 0, 10, 1, None]]}}
    assert V.ma_nen(out, so_ma=1) == ["BBB", "ZZZ"] and V.ma_nen(None) == ["ZZZ"]
    goi = []

    def tai(m, tu, den):
        goi.append((m, tu, den))
        if m == "LOI":
            raise ValueError("x")
        return [[tu, tu + 60], [10.0, 10.1], [10.2, 10.2], [9.9, 10.0], [10.1, 10.2], [100, 200]] if m != "RONG" else [[]] * 6
    nen = V.nen_hom_nay(["AAA", "LOI", "RONG"], T("2026-11-16 10:00:05"), tai=tai)
    assert list(nen) == ["AAA"] and phut_web.giai_ma(nen["AAA"])[4] == [10.1, 10.2]
    assert goi[0][1] == int(T("2026-11-16 02:00", tz="UTC").timestamp())         # 09:00 giờ VN
    x = V.XuatGit("chu/bang", "tk", str(tmp_path / "g"))
    x.git.day = lambda nhanh, td: None
    for i in range(5):
        x.nhanh(f"p/20261116/{1200 + i:04d}.json", "{}", {"AAA": nen["AAA"], "BBB": nen["AAA"]})
    d = tmp_path / "g" / "nhanh"
    assert sorted(os.listdir(d / "n" / "20261116")) == ["1202", "1203", "1204"]
    assert sorted(os.listdir(d / "n" / "20261116" / "1204")) == ["AAA.json", "BBB.json"]
    assert json.loads((d / "n" / "20261116" / "1204" / "AAA.json").read_text()) == nen["AAA"]


def test_vong_ngay_le_dung_va_ghi_nghi(tmp_path):
    """Ngày lễ (T2–T6 nhưng sở nghỉ): sau 09:20 bảng giá vẫn là phiên trước → dừng vòng, ghi "Nghỉ <ngày>" (đồng hồ không
    báo bảng đứng), không đẩy ô của ngày đó."""
    dh, x = DongHo("2026-11-16 09:19:00"), Xuat()
    ra = str(tmp_path / "du_lieu.json")

    def chup(cb, f, luc=None, in_tien_do=None):
        with open(f, "w") as fh:
            fh.write("{}")
        return {"cap_nhat": f"{luc:%Y-%m-%d %H:%M:%S}", "phien": "2026-11-13"}
    luot, loi = V.vong({}, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=chup, nen_fn=lambda ds, luc: {})
    assert x.ngay_nghi == "2026-11-16" and dh.t < T("2026-11-16 09:21")
    assert [t for t, _ in x.o] == ["p/20261116/1118.json", "p/20261116/1119.json"]        # 09:19:00 / 09:19:31 – trước 09:20


def test_vong_loi_lien_tuc_lam_moi_ket_noi_roi_thoat(tmp_path, monkeypatch):
    """17/12/2026: 1 máy chạy bị Vietcap trả HTTP 400 cả buổi (77 lượt) – vòng cứ thử, bảng đứng. Lỗi liên tục: mỗi
    LOI_LAM_MOI lượt mở kết nối mới; 29/12/2026: HAN_THOAT giây (10') không có lượt Vietcap nào thành công → LoiLienTuc
    (đồng hồ chạy lại job trên máy khác) – theo THỜI GIAN, không theo số lượt (lượt lỗi chậm 3,5' làm 20 lượt thành 70')."""
    import pytest
    dh, x, log, moi = DongHo("2026-11-16 08:59:50"), Xuat(), [], []
    monkeypatch.setattr(V.nguon, "lam_moi_phien", lambda: moi.append(dh.t))

    def chup(cb, f, luc=None, in_tien_do=None):
        raise ValueError("https://trading.vietcap.com.vn/api/price/marketIndex/getList: HTTP 400")
    with pytest.raises(V.LoiLienTuc, match="10 phút không có lượt Vietcap nào thành công, 22 lượt lỗi liên tục"):
        V.vong({}, x, str(tmp_path / "du_lieu.json"), luc_fn=dh.luc, ngu=dh.ngu, chup=chup, in_ra=log.append,
               nen_fn=lambda ds, luc: {})
    assert len(moi) == 4 and x.o == []                                         # mở lại ở lượt 5 · 10 · 15 · 20
    assert sum("mở kết nối mới" in d for d in log) == len(moi)                 # lượt đầu 09:00:50 → thoát lượt 09:11:01
    assert T("2026-11-16 09:10:50") <= dh.t < T("2026-11-16 09:11:30")
    dh, x, log = DongHo("2026-11-16 08:59:50"), Xuat(), []                      # lượt lỗi CHẬM (3,5'): vẫn thoát sau ~10'

    def cham(cb, f, luc=None, in_tien_do=None):
        dh.t += pd.Timedelta(seconds=185)
        raise ValueError("Read timed out")
    with pytest.raises(V.LoiLienTuc, match="4 lượt lỗi liên tục"):
        V.vong({}, x, str(tmp_path / "du_lieu.json"), luc_fn=dh.luc, ngu=dh.ngu, chup=cham, in_ra=log.append,
               nen_fn=lambda ds, luc: {})
    assert dh.t < T("2026-11-16 09:15")                                         # trước: 20 lượt × 3,5' = 70'


def test_vong_lan_chay_lai_khong_thoat(tmp_path):
    """Lần chạy lại (GITHUB_RUN_ATTEMPT ≥ 2 – đồng hồ đã đổi máy 1 lần): Vietcap vẫn lỗi → không thoát, thử tới hết buổi
    (29/12/2026 mọi máy GitHub cùng chậm); báo 1 lần."""
    dh, x, log = DongHo("2026-11-16 10:50:00"), Xuat(), []

    def chup(cb, f, luc=None, in_tien_do=None):
        raise ValueError("Read timed out")
    luot, loi = V.vong({}, x, str(tmp_path / "du_lieu.json"), luc_fn=dh.luc, ngu=dh.ngu, chup=chup, in_ra=log.append,
                       nen_fn=lambda ds, luc: {}, lan_chay=2)
    assert luot == 0 and loi == 82 and dh.t >= T("2026-11-16 11:36")            # 10:50 … 11:30:30 – mọi lượt
    assert sum("lần chạy lại thứ 2: không thoát" in d for d in log) == 1


def test_vong_loi_xen_ke_khong_thoat(tmp_path, monkeypatch):
    """Lỗi lẻ xen lượt tốt (nguồn chập chờn) → đếm lại từ 0: không mở lại kết nối, không thoát; chạy thử không thoát."""
    dh, x, moi = DongHo("2026-11-16 08:59:50"), Xuat(), []
    monkeypatch.setattr(V.nguon, "lam_moi_phien", lambda: moi.append(dh.t))
    ra = str(tmp_path / "du_lieu.json")
    tot = _chup(ra)

    def chup(cb, f, luc=None, in_tien_do=None):
        if luc.second < 30 and luc.minute % 5:                              # 4 / 5 phút đầu ô lỗi, ô :30 luôn tốt
            raise ValueError("chập chờn")
        return tot(cb, f, luc=luc, in_tien_do=in_tien_do)
    luot, loi = V.vong({}, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=chup, nen_fn=lambda ds, luc: {})
    assert luot > 0 and loi > 0 and moi == []
    dh, x = DongHo("2026-11-14 20:00:00"), Xuat()                             # chạy thử: lỗi hết vẫn chạy đủ N lượt
    hong = lambda cb, f, luc=None, in_tien_do=None: (_ for _ in ()).throw(ValueError("hỏng"))   # noqa: E731
    assert V.vong({}, x, ra, luc_fn=dh.luc, ngu=dh.ngu, chup=hong, so_luot=25, nen_fn=lambda ds, luc: {}) == (0, 25)


def test_main_loi_lien_tuc_thoat_ma_1(tmp_path, monkeypatch, capsys):
    import types
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GH_TOKEN", "x")
    monkeypatch.setattr(V.tinh, "gio_vn", lambda: T("2026-11-16 09:30"))
    monkeypatch.setattr(V, "XuatGit", lambda *a, **k: types.SimpleNamespace(git=types.SimpleNamespace(doc=lambda *a: None)))
    monkeypatch.setattr(V.dung, "doc_chuan_bi", lambda *a: {"tao_luc": "x", "vu": []})

    def vong(*a, **k):
        raise V.LoiLienTuc("20 lượt lỗi liên tục (lượt cuối 09:10:31)")
    monkeypatch.setattr(V, "vong", vong)
    assert V.main(["--repo", "o/bang", "--goc", str(tmp_path / "g")]) == 1
    assert "thoát lỗi để đồng hồ chạy lại" in capsys.readouterr().out


def test_lam_moi_phien_moi_luong():
    import threading
    from thi_truong import nguon
    s1 = nguon._phien()
    assert nguon._phien() is s1
    khac = []
    t = threading.Thread(target=lambda: khac.append(nguon._phien()))
    t.start()
    t.join()
    nguon.lam_moi_phien()
    s2 = nguon._phien()
    assert s2 is not s1 and nguon._phien() is s2 and khac[0] is not s1
