# -*- coding: utf-8 -*-
"""cong_cu/du_phong.py – dự phòng dữ liệu trang: mất cache, tệp cụt, nguồn trả thiếu, đẩy Release đứt giữa chừng → không lúc nào mất
bản tốt. Kho Release giả trong bộ nhớ, nén / giải nén thật bằng tar + zstd."""
import json
import os
import shutil
import sys
import urllib.error
from datetime import datetime, timedelta, timezone

import pytest

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(GOC, "cong_cu"))
import du_phong as D  # noqa: E402

UTC = timezone.utc
can_zstd = pytest.mark.skipif(not shutil.which("zstd"), reason="máy không có zstd")
REPO = "chu/canh-bao-mua"


class Kho(D.Release):
    """Release giả: {tên: (byte, id, lúc)}; dut = tên bước ném lỗi ("len" / "xoa" / "doi_ten")."""

    def __init__(self, dut=None, co=True):
        super().__init__(REPO)
        self.k, self.co, self.dut, self.id, self.luc = {}, co, dut, 0, "2026-12-29T00:00:00Z"

    def tep(self):
        return {t: {"id": i, "size": len(b), "luc": luc} for t, (b, i, luc) in self.k.items()} if self.co else None

    def tao(self):
        self.co = True

    def _dut(self, buoc):
        if self.dut == buoc:
            raise RuntimeError("mạng đứt")

    def tai(self, ten, dich):
        p = os.path.join(dich, ten)
        with open(p, "wb") as f:
            f.write(self.k[ten][0])
        return p

    def len(self, p):
        self.id += 1
        nd = open(p, "rb").read()
        self.k[os.path.basename(p)] = (nd[:-1] if self.dut == "cut" else nd, self.id, self.luc)
        if self.dut == "len":                                   # đứt lúc tải lên: GitHub không tính tài sản dở ("starter")
            del self.k[os.path.basename(p)]
        self._dut("len")

    def xoa(self, id_):
        self._dut("xoa")
        self.k = {t: v for t, v in self.k.items() if v[1] != id_}

    def doi_ten(self, id_, ten):
        self._dut("doi_ten")
        cu = next(t for t, v in self.k.items() if v[1] == id_)
        assert ten not in self.k, "GitHub từ chối trùng tên tài sản"
        self.k[ten] = self.k.pop(cu)


@pytest.fixture(autouse=True)
def _tam(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setitem(D.KHO, "tra-cuu", {**D.KHO["tra-cuu"], "it": 10, "con": ("ma", "gia")})
    monkeypatch.setitem(D.KHO, "quant", {**D.KHO["quant"], "it": 5})


def _ghi(p, x):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(x if isinstance(x, str) else json.dumps(x))


def _tra_cuu(goc, n=20, nhan="cũ", ngay="2026-12-28"):
    d = os.path.join(goc, "docs/ma/du_lieu")
    ds = [f"M{i:02d}" for i in range(n)]
    _ghi(f"{d}/ds.json", {"cap_nhat": ngay, "ds": [{"ma": m} for m in ds]})
    _ghi(f"{d}/vni.json", {"c": [1]})
    for m in ds:
        _ghi(f"{d}/ma/{m}.json", {"ma": m, "nhan": nhan})
        _ghi(f"{d}/gia/{m}.json", {"c": [1, 2]})
    return d


def _vi_mo(goc):
    d = os.path.join(goc, "docs/vi_mo")
    _ghi(f"{d}/du_lieu.json", {"cap_nhat": "2026-12-29 19:39", "the": list(range(33))})
    _ghi(f"{d}/hang_hoa.json", {"a": 1})
    _ghi(f"{d}/chi_tieu.json", {"a": 1})


def _quant(goc, n=20):
    d = os.path.join(goc, "docs/ma/du_lieu/quant")
    _ghi(f"{d}/ds.json", {"ngay": "2026-12-29", "ma": {f"M{i:02d}": ["dn"] for i in range(n)}})
    for i in range(n):
        _ghi(f"{d}/M{i:02d}.json", {"ma": i})


def test_hong(tmp_path):
    ca = {"a.json": ('{"a":1}', False), "b.json": ('[1,2]\n', False), "c.json": ("", True), "d.json": ('{"a":[1,2', True),
          "e.json": ("<html>502</html>", True), "f.js": ("x", False), "g.js": ("", True)}
    for t, (nd, _) in ca.items():
        (tmp_path / t).write_text(nd)
    (tmp_path / "h.json.gz").write_bytes(b"\x1f\x8b" + b"0" * 30)
    (tmp_path / "i.json.gz").write_bytes(b"404: Not Found")
    assert {t: D.hong(str(tmp_path / t)) for t in ca} == {t: h for t, (_, h) in ca.items()}
    assert not D.hong(str(tmp_path / "h.json.gz")) and D.hong(str(tmp_path / "i.json.gz")) and D.hong(str(tmp_path / "khong"))


@can_zstd
def test_mat_cache_khoi_phuc_va_chi_bu_tep_thieu(tmp_path):
    goc, kho = str(tmp_path / "a"), Kho()
    d = _tra_cuu(goc)
    _quant(goc)
    assert D.sao_luu("tra-cuu", kho, goc) and set(kho.k) == {"du_lieu.tar.zst", "tuan_du_lieu.tar.zst"}
    b = str(tmp_path / "b")                                                            # máy mới, không có cache
    assert D.lay("tra-cuu", kho, b) == [] and len(os.listdir(f"{b}/docs/ma/du_lieu/ma")) == 20
    assert not os.path.exists(f"{b}/docs/ma/du_lieu/quant")                             # quant là kho riêng
    # cache còn nhưng: 1 tệp cụt, mất gần hết gia/ – tệp đang tốt (mới hơn bản sao lưu) giữ nguyên
    _tra_cuu(goc, nhan="mới")
    _ghi(f"{d}/ma/M03.json", '{"ma":"M03","nh')
    for i in range(3, 20):
        os.remove(f"{d}/gia/M{i:02d}.json")
    assert D.lay("tra-cuu", kho, goc) == []
    doc = lambda m: json.load(open(f"{d}/ma/{m}.json", encoding="utf-8"))["nhan"]        # noqa: E731
    assert doc("M03") == "cũ" and doc("M04") == "mới" and len(os.listdir(f"{d}/gia")) == 20


@can_zstd
def test_ban_moi_nhat_hong_thi_dung_doi_truoc(tmp_path):
    goc, kho = str(tmp_path / "a"), Kho()
    _tra_cuu(goc)
    D.sao_luu("tra-cuu", kho, goc)
    kho.k["truoc_du_lieu.tar.zst"] = kho.k["du_lieu.tar.zst"]
    kho.k["du_lieu.tar.zst"] = (b"khong phai zstd", 99, kho.luc)
    noi = []
    assert D.lay("tra-cuu", kho, str(tmp_path / "b"), in_ra=noi.append) == [] and any("không dùng được" in x for x in noi)


@can_zstd
def test_kiem_nguon_tra_thieu_thi_bu_khong_bu_duoc_thi_khong_luu(tmp_path):
    goc, kho = str(tmp_path / "a"), Kho()
    d = _tra_cuu(goc)
    assert D.lay("tra-cuu", kho, goc) == [] and D.kiem("tra-cuu", kho, goc) == []
    _ghi(f"{d}/ds.json", {"cap_nhat": "x", "ds": [{"ma": "M00"}] * 12})                 # nguồn trả 12 / 20 mã
    os.remove(f"{d}/vni.json")
    ly = D.kiem("tra-cuu", kho, goc)
    assert any("ds.json" in x for x in ly) and any("vni.json" in x for x in ly)          # chưa có bản sao lưu → không lưu
    tot = str(tmp_path / "t")
    _tra_cuu(tot)
    D.sao_luu("tra-cuu", kho, tot)                                                      # (mốc: 20 mục lúc đầu lượt)
    assert D.kiem("tra-cuu", kho, goc) == [] and len(json.load(open(f"{d}/ds.json"))["ds"]) == 20


def test_dung_lai_tu_so_0_van_luu_duoc_tung_phan_nhung_khong_de_ban_sao_luu(tmp_path):
    """Mất cả cache lẫn bản sao lưu: lượt đầu chỉ kịp dựng 6 mã – phải lưu được để lượt sau làm tiếp, không kẹt mãi ở số 0."""
    goc, kho = str(tmp_path / "a"), Kho(co=False)
    assert D.lay("tra-cuu", kho, goc) != []
    _tra_cuu(goc, n=6)
    assert D.kiem("tra-cuu", kho, goc) == [] and D.sao_luu("tra-cuu", kho, goc) is False and not kho.k


@can_zstd
def test_sao_luu_nhip_va_giu_3_doi(tmp_path):
    goc, kho, t0 = str(tmp_path / "a"), Kho(), datetime(2026, 12, 29, tzinfo=UTC)
    _tra_cuu(goc)

    def lam(gio, **k):
        kho.luc = (t0 + timedelta(hours=gio)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return D.sao_luu("tra-cuu", kho, goc, bay_gio=t0 + timedelta(hours=gio), **k)
    assert lam(0) and not lam(9) and lam(24)
    assert set(kho.k) == {"du_lieu.tar.zst", "truoc_du_lieu.tar.zst", "tuan_du_lieu.tar.zst"}
    luc = lambda: {t: v[2][:10] for t, v in kho.k.items()}                               # noqa: E731
    assert luc() == {"du_lieu.tar.zst": "2026-12-30", "truoc_du_lieu.tar.zst": "2026-12-29", "tuan_du_lieu.tar.zst": "2026-12-29"}
    assert lam(24 * 8) and luc()["tuan_du_lieu.tar.zst"] == "2027-01-06" and luc()["truoc_du_lieu.tar.zst"] == "2026-12-30"


@pytest.mark.parametrize("dut", ["len", "cut", "xoa", "doi_ten"])
@pytest.mark.parametrize("giu_truoc", [True, False])
def test_day_dut_giua_chung_khong_mat_ban_cu(tmp_path, dut, giu_truoc):
    p = tmp_path / "x.gz"
    kho = Kho()
    for nd in (b"1" * 100, b"2" * 110):
        p.write_bytes(nd)
        D.day(kho, str(p), giu_truoc, in_ra=lambda *_: None)
    p.write_bytes(b"3" * 120)
    kho.dut = dut
    with pytest.raises(RuntimeError):
        D.day(kho, str(p), giu_truoc, in_ra=lambda *_: None)
    con = {t: v[0][:1] for t, v in kho.k.items() if not t.startswith("moi_")}
    het = dut == "xoa" and not giu_truoc                                                 # đứt ở việc cuối (xoá đời trước): bản mới đã vào
    assert b"2" in con.values() or het, f"đứt ở {dut} mà không còn bản cũ: {con}"
    kho.dut = None                                                                       # lần sau tự dọn, đẩy được
    assert D.hoan_tat(kho)["x.gz"]["size"] >= 110                                        # tên thật luôn đọc được sau khi làm nốt
    D.day(kho, str(p), giu_truoc, in_ra=lambda *_: None)
    assert kho.k["x.gz"][0] == b"3" * 120 and not any(t.startswith("moi_") for t in kho.k)


def test_day_dut_giua_hai_lan_doi_ten(tmp_path):
    """Bản cũ đã thành truoc_, bản mới còn tên tạm → lần sau nhận lại bản tạm (đã đủ), không kẹt."""
    kho, p = Kho(), tmp_path / "x.gz"
    kho.k = {"truoc_x.gz": (b"2" * 110, 1, kho.luc), "moi_x.gz": (b"3" * 120, 2, kho.luc)}
    kho.id = 2
    p.write_bytes(b"4" * 130)
    D.day(kho, str(p), in_ra=lambda *_: None)
    assert {t: v[0][:1] for t, v in kho.k.items()} == {"x.gz": b"4", "truoc_x.gz": b"3"}


def test_day_tu_choi_ban_nho_han(tmp_path):
    kho, p = Kho(), tmp_path / "nen.gz"
    p.write_bytes(b"1" * 1000)
    D.day(kho, str(p), in_ra=lambda *_: None)
    p.write_bytes(b"2" * 500)
    with pytest.raises(ValueError):
        D.day(kho, str(p), nguong=0.9, in_ra=lambda *_: None)
    assert kho.k["nen.gz"][0] == b"1" * 1000


def test_chot_khong_dang_trang_trang(tmp_path):
    goc = str(tmp_path / "a")
    _tra_cuu(goc)
    _quant(goc)
    _vi_mo(goc)
    im = lambda *_: None                                                                 # noqa: E731
    song = {"dem.json": {"luc": "x", **{t: D.dem(k, goc) for t, k in D.KHO.items()}}}
    doc = lambda u: song.get(u.split("/canh-bao-mua/")[1])                               # noqa: E731
    assert D.chot(REPO, goc, doc=doc, in_ra=im)
    ghi = json.load(open(f"{goc}/docs/dem.json"))
    assert ghi["tra-cuu"]["so"] == 20 and set(ghi) == {"luc", *D.KHO} and "goc" not in ghi["tra-cuu"]
    os.remove(f"{goc}/docs/dem.json")
    shutil.rmtree(f"{goc}/docs/ma/du_lieu/quant")                                       # mất cache quant
    assert not D.chot(REPO, goc, doc=doc, in_ra=im) and not os.path.exists(f"{goc}/docs/dem.json")
    assert D.chot(REPO, goc, doc=doc, bo_qua=True, in_ra=im)                             # chủ quỹ bấm tay "vẫn đăng"
    _quant(goc, 3)                                                                       # không đọc được trang đang chạy → mức tối thiểu
    assert not D.chot(REPO, goc, doc=lambda u: None, in_ra=im)
    _quant(goc, 6)
    assert D.chot(REPO, goc, doc=lambda u: None, in_ra=im)


def test_moc_trang_lan_dau_chua_co_dem_json():
    song = {"ma/du_lieu/ds.json": {"ds": [1] * 1509}, "vi_mo/du_lieu.json": {"the": [1] * 33}}
    m = D.moc_trang(REPO, lambda u: song.get(u.split("github.io/canh-bao-mua/")[1]))
    assert m == {"tra-cuu": {"so": 1509, "tep": {}}, "vi-mo": {"so": 33, "tep": {}}}


def test_tuoi_tu_goi_lai_khi_cu_va_bao_khi_qua_han():
    kho, goi, bg = Kho(), [], datetime(2026, 12, 29, 20, 17, tzinfo=D.VN)
    kho.luc = "2026-12-29T01:00:00Z"
    for t in D.KHO.values():
        kho.k[f"{t['nen']}.tar.zst"] = (b"x", 1, kho.luc)
    tr = {"ma/du_lieu/ds.json": {"cap_nhat": "2026-12-28", "ds": [1], "kiem_so": {"n": 100, "loi": {"P/E": ["A"] * 3}}}, "ma/du_lieu/quant/ds.json": {"ngay": "2026-12-29", "ma": {"A": 1}},
          "vi_mo/du_lieu.json": {"cap_nhat": "2026-12-29 19:39", "the": [1]}}
    chay = lambda b=bg: D.tuoi(REPO, kho, b, lambda u: tr.get(u.split("canh-bao-mua/")[1]), goi.append, lambda *_: None)   # noqa: E731
    assert chay() == [] and goi == []
    assert chay(datetime(2027, 1, 3, 20, 17, tzinfo=D.VN)) and set(goi) == {k["wf"] for k in D.KHO.values()}
    goi.clear()
    tr["ma/du_lieu/ds.json"]["cap_nhat"] = "2026-12-25"                                  # lượt sáng thứ Bảy (ngày ghi theo UTC) …
    kho.k["quant.tar.zst"] = (b"x", 1, "2026-12-15T00:00:00Z")
    tr["ma/du_lieu/quant/ds.json"] = tr["vi_mo/du_lieu.json"] = None
    loi = chay(datetime(2026, 12, 27, 20, 17, tzinfo=D.VN))                              # … tối Chủ nhật chưa phải cũ
    assert goi == ["quant_web.yml", "vi_mo.yml"] and any("quant: bản sao lưu" in x for x in loi) and not any("tra-cuu" in x for x in loi)
    del kho.k["vi_mo.tar.zst"]
    assert any("chưa có bản sao lưu" in x for x in chay())


def test_soi_so_nhieu_ma_lech_thi_bao():
    soi = lambda s: D.soi_so(s, lambda *_: None)                                           # noqa: E731
    assert soi({"n": 100, "loi": {"P/E": ["A"] * 3, "P/B": []}}) == []                      # vài mã lẻ: không nhắn
    assert len(soi({"n": 100, "loi": {"P/E": ["A"] * 4, "P/B": [], "nước ngoài": ["B"] * 90}})) == 2
    assert soi(None) and soi({"n": 0})                                                      # không soi được cũng phải báo


@can_zstd
def test_dien_tap_khoi_phuc(tmp_path):
    goc, kho = str(tmp_path / "a"), Kho()
    _tra_cuu(goc)
    _quant(goc)
    _vi_mo(goc)
    for t in D.KHO:
        assert D.sao_luu(t, kho, goc)
    song = {"dem.json": {t: D.dem(k, goc) for t, k in D.KHO.items()}}
    doc = lambda u: song.get(u.split("canh-bao-mua/")[1])                                # noqa: E731
    assert D.dien_tap(REPO, kho, doc, lambda *_: None) == []
    kho.k = {t: v for t, v in kho.k.items() if "vi_mo" not in t}
    assert len(D.dien_tap(REPO, kho, doc, lambda *_: None)) == 1


def test_doc_release_loi_mang_khong_coi_la_trong(monkeypatch):
    class KQ:
        def __init__(self, ma, ra="", loi=""):
            self.returncode, self.stdout, self.stderr = ma, ra, loi
    tra = []
    monkeypatch.setattr(D.subprocess, "run", lambda *a, **k: tra.pop(0))
    monkeypatch.setattr(D.time, "sleep", lambda *_: None)
    tra[:] = [KQ(1, loi="HTTP 404: Not Found")]
    assert D.Release(REPO).tep() is None                                                  # chắc chắn chưa có
    tra[:] = [KQ(1, loi="connection reset")] * 3
    with pytest.raises(RuntimeError):
        D.Release(REPO).tep()                                                            # mạng lỗi ≠ kho trống
    tra[:] = [KQ(1, loi="HTTP 502"), KQ(0, json.dumps({"assets": [{"name": "a", "id": 1, "size": 2, "created_at": "x", "state": "uploaded"},
                                                                  {"name": "b", "id": 2, "size": 0, "created_at": "x", "state": "starter"}]}))]
    assert set(D.Release(REPO).tep()) == {"a"}


def test_trang_thai_rieng_chi_gui_ban_ma_hoa(tmp_path):
    kho, refs = {}, {}

    def goi(repo, token, duong, du_lieu=None, phuong=None):
        assert repo == "chu/kin"
        if duong.startswith("git/ref/heads") or duong.startswith("contents/"):
            if not refs:
                raise urllib.error.HTTPError(duong, 404, "", None, None)
            return {"object": {"sha": refs["c"]}} if "ref/heads" in duong else {"sha": "b1"}
        if duong == "git/blobs":
            kho["b1"] = du_lieu["content"]
            return {"sha": "b1"}
        if duong == "git/blobs/b1":
            return {"content": kho["b1"]}
        if duong == "git/trees":
            assert [x["path"] for x in du_lieu["tree"]] == [D.TEP_RIENG] and "base_tree" not in du_lieu
            return {"sha": "t"}
        if duong == "git/commits":
            return {"sha": f"c{len(du_lieu['parents'])}"}
        refs["c"] = du_lieu["sha"]
        return {}
    p, q = tmp_path / "rieng.enc", tmp_path / "moi" / "rieng.enc"
    assert D.rieng_lay("chu/kin", "t", str(q), goi) is False and not q.exists()
    p.write_text("ngay,ma\n")
    with pytest.raises(ValueError):
        D.rieng_luu("chu/kin", "t", str(p), goi)
    p.write_bytes(b"Salted__" + bytes(range(256)))
    D.rieng_luu("chu/kin", "t", str(p), goi)
    D.rieng_luu("chu/kin", "t", str(p), goi)
    assert refs["c"] == "c1" and D.rieng_lay("chu/kin", "t", str(q), goi) and q.read_bytes() == p.read_bytes()


def test_tai_hai_duong(tmp_path, monkeypatch):
    """Liên kết công khai trước; lỗi / thiếu byte → gh."""
    import io
    goi = []

    class R(io.BytesIO):
        headers = {"Content-Length": "5"}
    kho = D.Release(REPO)
    monkeypatch.setattr(kho, "_gh", lambda *a, **k: goi.append(a[1]))
    monkeypatch.setattr(D.urllib.request, "urlopen", lambda *a, **k: R(b"12345"))
    assert open(kho.tai("x", str(tmp_path)), "rb").read() == b"12345" and goi == []
    monkeypatch.setattr(D.urllib.request, "urlopen", lambda *a, **k: R(b"123"))                      # đứt giữa chừng
    kho.tai("x", str(tmp_path))

    def loi(*a, **k):
        raise urllib.error.URLError("chặn")
    monkeypatch.setattr(D.urllib.request, "urlopen", loi)
    kho.tai("x", str(tmp_path))
    assert goi == ["download", "download"]
