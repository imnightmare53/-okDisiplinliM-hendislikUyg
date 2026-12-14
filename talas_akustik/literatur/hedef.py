"""Hedef panel tahmini: iki katmanlı Monte Carlo + maliyet (iş akışı Aşama 8–10).

Katman 1 — parametre belirsizliği (fiziksel tutarlı):
    (K, ρ_p) LOSO çiftlerinden BİRLİKTE çekilir (birbirine bağlıdırlar).
    Yoğunluk ±%10, kalınlık ±%5 (proje toleransları), tane boyutu 1–2 mm log-düzgün.
    Gözeneklilik rastgele çekilmez; her denemede yoğunluk ve ρ_p'den HESAPLANIR.
    Aynı yoğunluk/kalınlık çekilişi maliyet hesabına da girer.

Katman 2 — model belirsizliği:
    Seçilen modelin sınama numunelerindeki 500–2000 Hz ortalama hatası (tahmin − ölçüm)
    örneklenir ve tahminden çıkarılır. Öncelik dış sınamadadır (aktarım hatası);
    yoksa iç sınama kullanılır ve bu durum raporda belirtilir.

Hata türleri AYRI raporlanır:
    iç sınama hatası | aktarım (dış sınama) hatası | parametre belirsizliği | toplam aralık

Ortalama α tanımı (maliyet raporu §5.1 ve sabitler.py): 500, 630, 800, 1000, 1250,
1600, 2000 Hz'deki değerlerin eşit ağırlıklı aritmetik ortalaması.

Kalıcı model (veri/model.json):
    Analiz (rapor.calistir) seçilen modeli KayitliModel olarak bu dosyaya yazar.
    Simülasyon ve teknik föy dosyayı okur; sayfa her açıldığında analizi yeniden
    çalıştırmaz. hedef_tahmini hem SecimSonucu hem KayitliModel kabul eder.
"""

import itertools
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from talas_akustik import sabitler
from talas_akustik.literatur import maliyet as ML
from talas_akustik.literatur import modeller as M

HEDEF_FREKANSLAR = np.array([500, 630, 800, 1000, 1250, 1600, 2000], dtype=float)

SENARYO_IZGARASI = {
    "yogunluk": (240.0, 320.0, 400.0),
    "kalinlik": (0.020, 0.030),
    "tane_boyutu": (0.0010, 0.0015, 0.0020),
    "hava_boslugu": (0.0, 0.030),             # montaj koşulu (panel özelliği değil)
    "baglayici_orani": (0.20, 0.25, 0.30),    # üretim seçeneği: akustik etkisi modelde zayıf
}


MODEL_DOSYASI = Path(__file__).resolve().parents[2] / "veri" / "model.json"

# model.json yokken kullanılan kuramsal model (iş akışı: analiz çalıştırılmadan önce).
KURAMSAL_MODEL = "M3"
KURAMSAL_PARAMETRELER = {"K": sabitler.K_BASLANGIC, "rho_p": 500.0}


def _bant_hatalari(secim, model_kodu):
    """(hata dizisi, kaynak rolü). Hata = 500–2000 Hz ort. (tahmin − ölçüm)."""
    ms = secim.sonuclar[model_kodu]
    for roller, ad in ((("dis_sinama",), "dış sınama (aktarım)"), (("ic_sinama_1", "ic_sinama_2"), "iç sınama")):
        hatalar = []
        for h in ms.hatalar:
            if h.rol in roller and np.isfinite(h.mae):
                s = (h.frekanslar >= 500) & (h.frekanslar <= 2000)
                if np.any(s):
                    hatalar.append(float(np.mean(h.tahmin[s] - h.olcum[s])))
        if hatalar:
            return np.array(hatalar), ad
    return np.array([0.0]), "yok (model hatası eklenmedi)"


@dataclass(frozen=True)
class KayitliModel:
    """Analizde seçilen model: hedef tahmini için gereken her şey (model.json)."""
    kod: str
    params: dict                         # ayarlanmış {"K", "rho_p"}
    loso: list                           # seri dışarıda bırakma (K, ρ_p) çiftleri
    iliskiler: M.JcaIliskileri | None    # yalnızca M4
    hata_ornekleri: list                 # 500–2000 Hz ort. (tahmin − ölçüm), sınama numuneleri
    hata_kaynagi: str
    ic_mae: float | None
    dis_mae: float | None
    numune_sayisi: int
    tarih: str
    kuramsal: bool = False

    @property
    def ad(self) -> str:
        return M.MODELLER[self.kod].ad

    @property
    def hata_payi(self) -> tuple[float | None, str]:
        """(± hata payı, kaynağı): dış sınama MAE; yoksa iç sınama MAE."""
        if self.dis_mae is not None:
            return self.dis_mae, "dış sınama"
        if self.ic_mae is not None:
            return self.ic_mae, "iç sınama"
        return None, "yok"

    @classmethod
    def secimden(cls, secim, model_kodu: str | None = None, numune_sayisi: int = 0,
                 tarih: str | None = None) -> "KayitliModel":
        kod = model_kodu or secim.secilen
        if kod is None or kod == "M0":
            raise ValueError("hedef tahmini için seçilmiş fiziksel bir model gerekli")
        ms = secim.sonuclar[kod]
        hata, kaynak = _bant_hatalari(secim, kod)
        dis = ms.ozetler.get("dis_sinama")
        return cls(
            kod=kod,
            params={k: float(v) for k, v in ms.kalibrasyon.params.items() if k in ("K", "rho_p")},
            loso=[{k: float(v) for k, v in c.items() if k in ("K", "rho_p")} for c in ms.loso],
            iliskiler=ms.kalibrasyon.iliskiler,
            hata_ornekleri=[float(x) for x in hata],
            hata_kaynagi=kaynak,
            ic_mae=None if ms.ic_mae is None else float(ms.ic_mae),
            dis_mae=None if dis is None else float(dis.mae),
            numune_sayisi=numune_sayisi,
            tarih=tarih or datetime.now().isoformat(timespec="seconds"),
        )

    @classmethod
    def kuramsal_model(cls) -> "KayitliModel":
        """Literatürle ayarlanmamış model: M3, K = 180, ρ_p = 500 kg/m³, model hatası yok."""
        return cls(KURAMSAL_MODEL, dict(KURAMSAL_PARAMETRELER), [], None, [0.0],
                   "yok (model literatürle ayarlanmadı)", None, None, 0, "", kuramsal=True)

    def json_yaz(self, dosya: Path = MODEL_DOSYASI) -> Path:
        veri = asdict(self)
        veri = {"model_kodu": self.kod, "model_adi": self.ad, **{k: v for k, v in veri.items() if k != "kod"}}
        dosya = Path(dosya)
        dosya.parent.mkdir(parents=True, exist_ok=True)
        dosya.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return dosya

    @classmethod
    def json_oku(cls, dosya: Path = MODEL_DOSYASI) -> "KayitliModel":
        v = json.loads(Path(dosya).read_text(encoding="utf-8"))
        il = v.get("iliskiler")
        if il:
            il = M.JcaIliskileri(il["c_t"], il["s"], il["r"], il["n"], tuple(il["phi_araligi"]),
                                 tuple(il["sigma_araligi"]), {k: tuple(x) for k, x in il.get("yayilim", {}).items()})
        return cls(v["model_kodu"], v["params"], v["loso"], il, v["hata_ornekleri"], v["hata_kaynagi"],
                   v["ic_mae"], v["dis_mae"], v["numune_sayisi"], v["tarih"], v.get("kuramsal", False))


def model_yukle(dosya: Path = MODEL_DOSYASI) -> KayitliModel:
    """model.json varsa onu, yoksa kuramsal modeli döndürür."""
    return KayitliModel.json_oku(dosya) if Path(dosya).exists() else KayitliModel.kuramsal_model()


@dataclass(frozen=True)
class HedefSonucu:
    girdi: M.PanelGirdisi
    model: str
    alfa_medyan: np.ndarray
    alfa_p5: np.ndarray
    alfa_p95: np.ndarray
    ort_p5_p50_p95_parametre: tuple      # yalnızca katman 1
    ort_p5_p50_p95_toplam: tuple         # katman 1 + 2
    p_akustik: float                     # P(ᾱ ≥ 0,50), toplam belirsizlikle
    maliyet_p5_p50_p95: tuple | None
    p_maliyet: float | None              # P(C ≤ hedef)
    p_birlikte: float | None             # P(ᾱ ≥ 0,50 ve C ≤ hedef)
    indeks: float | None                 # 0,01 α başına medyan maliyet
    model_hatasi_kaynagi: str
    n: int
    frekanslar: np.ndarray = field(default_factory=lambda: HEDEF_FREKANSLAR)   # alfa_* dizilerinin frekansları


def hedef_tahmini(girdi: M.PanelGirdisi, secim, model_kodu: str | None = None, n: int = 400,
                  tohum: int = 2026, maliyet_girdileri: ML.MaliyetGirdileri | None = None,
                  yogunluk_tol=0.10, kalinlik_tol=0.05, tane_araligi=(0.001, 0.002),
                  frekanslar=HEDEF_FREKANSLAR) -> HedefSonucu:
    """secim: analizin SecimSonucu'su veya model.json'dan yüklenen KayitliModel.

    frekanslar: eğrilerin hesaplanacağı bantlar (ör. 250–2000 Hz). Ortalama α ve
    olasılıklar her zaman yalnızca 500–2000 Hz bantlarından hesaplanır.
    """
    model = secim if isinstance(secim, KayitliModel) else KayitliModel.secimden(secim, model_kodu)
    kod = model.kod
    f = np.asarray(frekanslar, dtype=float)
    hedef_bantlari = np.isin(f, HEDEF_FREKANSLAR)
    if hedef_bantlari.sum() != len(HEDEF_FREKANSLAR):
        raise ValueError("frekanslar 500–2000 Hz hedef bantlarının hepsini içermeli")
    rng = np.random.default_rng(tohum)

    ciftler = model.loso or [model.params]
    secilen_cift = [ciftler[i] for i in rng.integers(0, len(ciftler), n)]
    rho = girdi.yogunluk * rng.uniform(1 - yogunluk_tol, 1 + yogunluk_tol, n)
    t = girdi.kalinlik * rng.uniform(1 - kalinlik_tol, 1 + kalinlik_tol, n)
    d = np.exp(rng.uniform(np.log(tane_araligi[0]), np.log(tane_araligi[1]), n)) * (girdi.tane_boyutu / 0.0015)

    egriler, gecerli = [], []
    for i in range(n):
        g = M.PanelGirdisi(float(rho[i]), float(t[i]), float(d[i]), girdi.hava_boslugu,
                           girdi.baglayici, girdi.baglayici_orani)
        params = {k: v for k, v in secilen_cift[i].items() if k in ("K", "rho_p")}
        a = M.tahmin(g, kod, params, f, model.iliskiler)
        if np.all(np.isfinite(a)):
            egriler.append(a)
            gecerli.append(i)
    if len(egriler) < n // 2:
        raise ValueError(f"{girdi}: denemelerin çoğu fiziksel olarak geçersiz (φ ≈ 0); yoğunluk çok yüksek olabilir")
    A = np.array(egriler)
    gecerli = np.array(gecerli)
    ort_param = A[:, hedef_bantlari].mean(axis=1)

    hata, kaynak = np.array(model.hata_ornekleri, dtype=float), model.hata_kaynagi
    ort_toplam = np.clip(ort_param - hata[rng.integers(0, len(hata), len(ort_param))], 0, 1)
    p_ak = float(np.mean(ort_toplam >= sabitler.HEDEF_ALFA))

    c_q = p_m = p_b = indeks = None
    if maliyet_girdileri is not None:
        C = ML.maliyet_ornekle(maliyet_girdileri, girdi.baglayici, rho[gecerli], t[gecerli],
                               girdi.baglayici_orani, rng)
        c_q = tuple(float(x) for x in np.percentile(C, [5, 50, 95]))
        p_m = float(np.mean(C <= maliyet_girdileri.hedef_tl_m2))
        p_b = float(np.mean((ort_toplam >= sabitler.HEDEF_ALFA) & (C <= maliyet_girdileri.hedef_tl_m2)))
        med_a = float(np.median(ort_toplam))
        indeks = 0.01 * c_q[1] / med_a if med_a > 0 else None

    q = lambda x: tuple(float(v) for v in np.percentile(x, [5, 50, 95]))  # noqa: E731
    return HedefSonucu(girdi, kod, np.median(A, axis=0), np.percentile(A, 5, axis=0), np.percentile(A, 95, axis=0),
                       q(ort_param), q(ort_toplam), p_ak, c_q, p_m, p_b, indeks, kaynak, len(A), f)


def senaryolar(secim, model_kodu=None, baglayici="sitrik_asit", n=300, maliyet_girdileri=None,
               izgara=SENARYO_IZGARASI) -> list[HedefSonucu]:
    if not isinstance(secim, KayitliModel):
        secim = KayitliModel.secimden(secim, model_kodu)
    sonuc = []
    for rho, t, dd, D, b in itertools.product(*izgara.values()):
        try:
            sonuc.append(hedef_tahmini(M.PanelGirdisi(rho, t, dd, D, baglayici, b), secim, model_kodu, n,
                                       maliyet_girdileri=maliyet_girdileri))
        except ValueError:
            continue
    return sonuc


def sirala(sonuclar: list[HedefSonucu], kabul_orani: float = 0.90) -> list[HedefSonucu]:
    """Maliyet raporu §5.1, belirsizlikle: önce birlikte sağlama olasılığı, sonra indeks."""
    def anahtar(s):
        return (-(s.p_birlikte if s.p_birlikte is not None else s.p_akustik),
                s.indeks if s.indeks is not None else float("inf"))
    return sorted(sonuclar, key=anahtar)
