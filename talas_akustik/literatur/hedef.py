"""Hedef panel tahmini: iki katmanlı Monte Carlo + maliyet (iş akışı Aşama 8–10).

Katman 1 — parametre belirsizliği (fiziksel tutarlı):
    (K, ρ_p) LOSO çiftlerinden BİRLİKTE çekilir (birbirine bağlıdırlar).
    Yoğunluk ±%10, kalınlık ±%5 (proje toleransları), tane boyutu 1–2 mm log-düzgün.
    Gözeneklilik rastgele çekilmez; her denemede yoğunluk ve ρ_p'den HESAPLANIR.
    Aynı yoğunluk/kalınlık çekilişi maliyet hesabına da girer.

Katman 2 — model belirsizliği (15.12.2026'dan beri üç kip; dış sınama teşhisinden SONRA değişti):
    Hata örneği = sınama numunesinin 500–2000 Hz ortalama hatası (tahmin − ölçüm).
    Örnekleme seri ağırlıklıdır: önce seri eşit olasılıkla, sonra o serinin bir numunesi.
      "ic"       (ANA SONUÇ): iç sınama hataları, işaretli, tahminden çıkarılır.
      "temkinli" : dış sınama hatalarının MUTLAK değeri, rastgele işaretle (+/− eşit olasılık)
                   çıkarılır; merkezi kaydırmaz, yalnızca genişletir (aktarım belirsizliği).
      "dis"      : dış sınama hataları, işaretli (önceki davranış); yalnızca duyarlılık için.
    Bir kipin verisi yoksa önceki mantık geçerlidir: dış sınama yoksa iç sınama, o da yoksa hata yok.
    ᾱ [0, 1] aralığına kırpılır; kırpılan oran ve kırpmadan önceki ᾱ ayrıca raporlanır.

Hata türleri AYRI raporlanır:
    iç sınama hatası | aktarım (dış sınama) hatası | parametre belirsizliği | toplam aralık

Ortalama α tanımı (maliyet raporu §5.1 ve sabitler.py): 500, 630, 800, 1000, 1250,
1600, 2000 Hz'deki değerlerin eşit ağırlıklı aritmetik ortalaması.

Kapsam etiketi (15.12.2026, senaryo sonuçları görüldükten SONRA eklendi; hesabı değiştirmez):
    Reçete kapsamı (bütün modeller): kalibrasyon numunelerinin kuru yoğunluk, kalınlık, tane boyu
        ve hava boşluğu min–maks aralığı; dördü de içindeyse reçete içi.
    Model kapsamı (yalnızca M4): kalibrasyon numunelerinin reçetelerinden, seçilen modelin ANA
        parametreleriyle (K, ρ_p) HESAPLANAN φ ve σ'nın min–maks aralığı (ölçülen φ/σ değil:
        KC ile hesaplanan σ, ölçülen σ ile karşılaştırılamaz).
    Durum: kapsam_ici | recete_disi | model_disi | ikisi_disi. Pay yok; aralık birebir.

Kalıcı model (veri/model.json):
    Analiz (rapor.calistir) seçilen modeli KayitliModel olarak bu dosyaya yazar.
    Simülasyon ve teknik föy dosyayı okur; sayfa her açıldığında analizi yeniden
    çalıştırmaz. hedef_tahmini hem SecimSonucu hem KayitliModel kabul eder.
"""

import copy
import dataclasses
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


HATA_KIPLERI = ("ic", "temkinli", "dis")
ANA_KIP = "ic"
KAYNAK_ADLARI = {"ic_sinama": "iç sınama", "dis_sinama": "dış sınama (aktarım)", "yok": "yok (model hatası eklenmedi)"}


def _rol_hatalari(secim, model_kodu, roller) -> list[dict]:
    """[{seri, numune_id, hata}]. Hata = 500–2000 Hz ort. (tahmin − ölçüm). Sıra: analizdeki sıra."""
    ornekler = []
    for h in secim.sonuclar[model_kodu].hatalar:
        if h.rol in roller and np.isfinite(h.mae):
            s = (h.frekanslar >= 500) & (h.frekanslar <= 2000)
            if np.any(s):
                ornekler.append({"seri": h.seri or h.numune_id, "numune_id": h.numune_id,
                                 "hata": float(np.mean(h.tahmin[s] - h.olcum[s]))})
    return ornekler


def hata_kiplerini_cikar(secim, model_kodu) -> dict:
    """Her kip için {kaynak, uygulama, ornekler}. Verisi olmayan kip önceki mantığa düşer:
    dış sınama yoksa iç sınama (işaretli), o da yoksa hata yok."""
    ic = _rol_hatalari(secim, model_kodu, ("ic_sinama_1", "ic_sinama_2"))
    dis = _rol_hatalari(secim, model_kodu, ("dis_sinama",))
    yok = {"kaynak": "yok", "uygulama": "yok", "ornekler": [{"seri": "-", "numune_id": "-", "hata": 0.0}]}
    isaretli = lambda o, k: {"kaynak": k, "uygulama": "isaretli", "ornekler": o}  # noqa: E731
    yedek = isaretli(ic, "ic_sinama") if ic else yok
    return {
        "ic": isaretli(ic, "ic_sinama") if ic else (isaretli(dis, "dis_sinama") if dis else yok),
        "temkinli": {"kaynak": "dis_sinama", "uygulama": "simetrik", "ornekler": dis} if dis else yedek,
        "dis": isaretli(dis, "dis_sinama") if dis else yedek,
    }


KAPSAM_DURUMLARI = ("kapsam_ici", "recete_disi", "model_disi", "ikisi_disi")
KAPSAM_ADLARI = {"kapsam_ici": "kapsam içi", "recete_disi": "reçete dışı", "model_disi": "model dışı",
                 "ikisi_disi": "reçete ve model dışı"}
# (anahtar, etiket, girdiden değer); değerler SI (kg/m³, m)
RECETE_DEGISKENLERI = (("yogunluk", "yoğunluk"), ("kalinlik", "kalınlık"),
                       ("tane_boyutu", "tane boyu"), ("hava_boslugu", "hava boşluğu"))
MODEL_KAPSAMLI = ("M4",)


def kapsam_araliklari(kalibrasyon_numuneleri, model_kodu: str, params: dict) -> dict:
    """{"recete": {değişken: [min, maks]}, "model": {"phi": [..], "sigma": [..]} | None, "numuneler": [...]}"""
    kal = list(kalibrasyon_numuneleri)
    if not kal:
        return {}
    recete = {a: [float(min(getattr(n, a) for n in kal)), float(max(getattr(n, a) for n in kal))]
              for a, _ in RECETE_DEGISKENLERI}
    model = None
    if model_kodu in MODEL_KAPSAMLI:
        tanim = M.MODELLER[model_kodu]
        ara = [M.ara_degerler(n, tanim, params, "recete") for n in kal]
        ara = [(p, s) for p, s in ara if np.isfinite(p) and np.isfinite(s)]
        if ara:
            model = {"phi": [float(min(p for p, _ in ara)), float(max(p for p, _ in ara))],
                     "sigma": [float(min(s for _, s in ara)), float(max(s for _, s in ara))],
                     "kaynak": f"kalibrasyon reçeteleri, K = {params['K']:.0f}, ρ_p = {params.get('rho_p', 0):.1f} ile hesaplandı"}
    return {"recete": recete, "model": model, "numuneler": [n.numune_id for n in kal]}


def kapsam_metni(kapsam: dict | None) -> str:
    """"kapsam içi" / "reçete dışı: yoğunluk" …; kapsam kaydı yoksa "—"."""
    if not kapsam:
        return "—"
    ad = KAPSAM_ADLARI[kapsam["durum"]]
    return ad if not kapsam["disarida"] else f"{ad}: {', '.join(kapsam['disarida'])}"


def kapsam_kontrolu(girdi, model) -> dict | None:
    """Nominal reçete için kapsam durumu. Modelde kapsam kaydı yoksa (eski model.json, kuramsal) None."""
    k = getattr(model, "kapsam", None)
    if not k or not k.get("recete"):
        return None
    disarida = [etiket for a, etiket in RECETE_DEGISKENLERI
                if not k["recete"][a][0] <= getattr(girdi, a) <= k["recete"][a][1]]
    recete_ici = not disarida
    phi, sigma = M.ara_degerler(girdi, M.MODELLER[model.kod], model.params)
    model_ici = None
    if model.kod in MODEL_KAPSAMLI and k.get("model"):
        m = k["model"]
        phi_ici = bool(np.isfinite(phi)) and m["phi"][0] <= phi <= m["phi"][1]
        sig_ici = bool(np.isfinite(sigma)) and m["sigma"][0] <= sigma <= m["sigma"][1]
        disarida += [ad for ad, ici in (("φ", phi_ici), ("σ", sig_ici)) if not ici]
        model_ici = phi_ici and sig_ici
    if model_ici is None or model_ici:
        durum = "kapsam_ici" if recete_ici else "recete_disi"
    else:
        durum = "model_disi" if recete_ici else "ikisi_disi"
    return {"durum": durum, "disarida": disarida, "phi": float(phi), "sigma": float(sigma),
            "recete_ici": recete_ici, "model_ici": model_ici}


def _bant_hatalari(secim, model_kodu):
    """Ana kipin (hata dizisi, kaynak adı); geriye dönük uyumluluk için."""
    k = hata_kiplerini_cikar(secim, model_kodu)[ANA_KIP]
    return np.array([o["hata"] for o in k["ornekler"]]), KAYNAK_ADLARI[k["kaynak"]]


def hata_ornekle(kip: dict, m: int, rng, rng_ek) -> np.ndarray:
    """Seri ağırlıklı m hata örneği (tahminden ÇIKARILACAK değerler).

    Seri dizini ana rng ile tek çağrıda çekilir: her seride tek numune varsa bu, önceki
    `hata[rng.integers(0, len(hata), m)]` ile birebir aynıdır. Seri içi seçim ve işaret ek rng'den.
    """
    gruplar: dict[str, list[float]] = {}
    for o in kip["ornekler"]:
        gruplar.setdefault(o["seri"], []).append(float(o["hata"]))
    seriler = list(gruplar.values())
    s = rng.integers(0, len(seriler), m)
    boy = np.array([len(g) for g in seriler])
    if boy.max() > 1:
        ic_sira = np.minimum((rng_ek.random(m) * boy[s]).astype(int), boy[s] - 1)
    else:
        ic_sira = np.zeros(m, dtype=int)
    h = np.array([seriler[a][b] for a, b in zip(s, ic_sira)], dtype=float)
    if kip["uygulama"] == "simetrik":
        h = np.abs(h) * np.where(rng_ek.random(m) < 0.5, -1.0, 1.0)
    return h


@dataclass(frozen=True)
class KayitliModel:
    """Analizde seçilen model: hedef tahmini için gereken her şey (model.json)."""
    kod: str
    params: dict                         # ayarlanmış {"K", "rho_p"}
    loso: list                           # seri dışarıda bırakma (K, ρ_p) çiftleri
    iliskiler: M.JcaIliskileri | None    # yalnızca M4
    hata_ornekleri: list                 # ANA kipin 500–2000 Hz ort. (tahmin − ölçüm) örnekleri
    hata_kaynagi: str                    # ana kipin kaynağı: "ic_sinama" | "dis_sinama" | "yok ..."
    ic_mae: float | None
    dis_mae: float | None
    numune_sayisi: int
    tarih: str
    kuramsal: bool = False
    hata_kipleri: dict = field(default_factory=dict)   # {kip: {kaynak, uygulama, ornekler: [{seri, numune_id, hata}]}}
    ana_hata_kipi: str = ANA_KIP
    kapsam: dict = field(default_factory=dict)         # kapsam_araliklari(); boşsa etiket yok

    def hata_kipi(self, kip: str) -> dict:
        """Kipin hata verisi. Kip kaydı yoksa (eski model.json, elle ayarlanmış model):
        hata_ornekleri işaretli, her örnek ayrı seri sayılır (önceki davranış)."""
        if kip not in HATA_KIPLERI:
            raise ValueError(f"bilinmeyen hata kipi: {kip} (geçerli: {', '.join(HATA_KIPLERI)})")
        if self.hata_kipleri and kip in self.hata_kipleri:
            return self.hata_kipleri[kip]
        # Eski model.json'da kaynak serbest metindi ("dış sınama (aktarım)", "iç sınama").
        eski = {"dış sınama": "dis_sinama", "iç sınama": "ic_sinama"}
        kaynak = next((v for k, v in eski.items() if self.hata_kaynagi.startswith(k)), self.hata_kaynagi)
        return {"kaynak": kaynak, "uygulama": "isaretli",
                "ornekler": [{"seri": str(i), "numune_id": "", "hata": float(h)}
                             for i, h in enumerate(self.hata_ornekleri)]}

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
        kipler = hata_kiplerini_cikar(secim, kod)
        ana = kipler[ANA_KIP]
        dis = ms.ozetler.get("dis_sinama")
        params = {k: float(v) for k, v in ms.kalibrasyon.params.items() if k in ("K", "rho_p")}
        return cls(
            kod=kod,
            params=params,
            loso=[{k: float(v) for k, v in c.items() if k in ("K", "rho_p")} for c in ms.loso],
            iliskiler=ms.kalibrasyon.iliskiler,
            hata_ornekleri=[o["hata"] for o in ana["ornekler"]],
            hata_kaynagi=ana["kaynak"],
            ic_mae=None if ms.ic_mae is None else float(ms.ic_mae),
            dis_mae=None if dis is None else float(dis.mae),
            numune_sayisi=numune_sayisi,
            tarih=tarih or datetime.now().isoformat(timespec="seconds"),
            hata_kipleri=kipler,
            ana_hata_kipi=ANA_KIP,
            kapsam=kapsam_araliklari(getattr(secim, "kalibrasyon_numuneleri", []), kod, params),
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
                   v["ic_mae"], v["dis_mae"], v["numune_sayisi"], v["tarih"], v.get("kuramsal", False),
                   v.get("hata_kipleri", {}), v.get("ana_hata_kipi", ANA_KIP), v.get("kapsam", {}))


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
    hata_kipi: str = ANA_KIP
    kirpilan_oran: float = 0.0           # kırpmadan önce ᾱ > 1 olan (1'e kırpılan) simülasyon oranı
    ort_ham_p50_p95: tuple = ()          # kırpmadan önceki ᾱ: (P50, P95)
    kapsam: dict | None = None           # kapsam_kontrolu() (nominal reçete); yalnızca etiket


def katman2_uygula(ort_param: np.ndarray, hata: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """(kırpılmış ᾱ, kırpmadan önceki ᾱ, 1'e kırpılan oran). Hata ÇIKARILIR, sonra [0, 1]'e kırpılır."""
    ham = np.asarray(ort_param, dtype=float) - np.asarray(hata, dtype=float)
    return np.clip(ham, 0, 1), ham, float(np.mean(ham > 1))


def _kaynak_metni(kip: dict) -> str:
    ad = KAYNAK_ADLARI.get(kip["kaynak"], kip["kaynak"])
    if kip["uygulama"] == "simetrik":
        ad += ", mutlak değer, rastgele işaret"
    if kip["uygulama"] != "yok" and kip["kaynak"] in KAYNAK_ADLARI:
        ad += f"; {len({o['seri'] for o in kip['ornekler']})} seri, seri ağırlıklı"
    return ad


def hedef_tahmini(girdi: M.PanelGirdisi, secim, model_kodu: str | None = None, n: int = 400,
                  tohum: int = 2026, maliyet_girdileri: ML.MaliyetGirdileri | None = None,
                  yogunluk_tol=0.10, kalinlik_tol=0.05, tane_araligi=(0.001, 0.002),
                  frekanslar=HEDEF_FREKANSLAR, hata_kipi: str = ANA_KIP) -> HedefSonucu:
    """secim: analizin SecimSonucu'su veya model.json'dan yüklenen KayitliModel.

    frekanslar: eğrilerin hesaplanacağı bantlar (ör. 250–2000 Hz). Ortalama α ve
    olasılıklar her zaman yalnızca 500–2000 Hz bantlarından hesaplanır.
    hata_kipi: "ic" (ana sonuç), "temkinli" veya "dis" (yalnızca duyarlılık).
    """
    return hedef_tahminleri(girdi, secim, model_kodu, n, tohum, maliyet_girdileri, yogunluk_tol,
                            kalinlik_tol, tane_araligi, frekanslar, kipler=(hata_kipi,))[hata_kipi]


def hedef_tahminleri(girdi: M.PanelGirdisi, secim, model_kodu: str | None = None, n: int = 400,
                     tohum: int = 2026, maliyet_girdileri: ML.MaliyetGirdileri | None = None,
                     yogunluk_tol=0.10, kalinlik_tol=0.05, tane_araligi=(0.001, 0.002),
                     frekanslar=HEDEF_FREKANSLAR, kipler=HATA_KIPLERI) -> dict[str, HedefSonucu]:
    """Katman 1 bir kez hesaplanır; her kip için katman 2, rng durumunun bir kopyasıyla uygulanır.
    Böylece her kipin sonucu, o kiple ayrı çağrılmış hedef_tahmini ile birebir aynıdır."""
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
    q = lambda x: tuple(float(v) for v in np.percentile(x, [5, 50, 95]))  # noqa: E731
    kapsam = kapsam_kontrolu(girdi, model)        # yalnızca etiket; hesaba girmez
    sonuc = {}
    for kip_adi in kipler:
        sonuc[kip_adi] = dataclasses.replace(
            _katman2(model.hata_kipi(kip_adi), kip_adi, copy.deepcopy(rng), tohum, girdi, kod,
                     A, gecerli, rho, t, ort_param, maliyet_girdileri, f, q), kapsam=kapsam)
    return sonuc


def _katman2(kip, kip_adi, rng, tohum, girdi, kod, A, gecerli, rho, t, ort_param, maliyet_girdileri, f, q):
    hata = hata_ornekle(kip, len(ort_param), rng, np.random.default_rng([tohum, 7]))
    ort_toplam, ham, kirpilan = katman2_uygula(ort_param, hata)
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

    return HedefSonucu(girdi, kod, np.median(A, axis=0), np.percentile(A, 5, axis=0), np.percentile(A, 95, axis=0),
                       q(ort_param), q(ort_toplam), p_ak, c_q, p_m, p_b, indeks, _kaynak_metni(kip), len(A), f,
                       kip_adi, kirpilan, (float(np.median(ham)), float(np.percentile(ham, 95))))


def senaryo_kipleri(secim, model_kodu=None, baglayici="sitrik_asit", n=300, maliyet_girdileri=None,
                    izgara=SENARYO_IZGARASI, kipler=HATA_KIPLERI) -> list[dict[str, HedefSonucu]]:
    """Her senaryo için {kip: HedefSonucu}; geçersiz (φ ≈ 0) senaryolar atlanır."""
    if not isinstance(secim, KayitliModel):
        secim = KayitliModel.secimden(secim, model_kodu)
    sonuc = []
    for rho, t, dd, D, b in itertools.product(*izgara.values()):
        try:
            sonuc.append(hedef_tahminleri(M.PanelGirdisi(rho, t, dd, D, baglayici, b), secim, model_kodu, n,
                                          maliyet_girdileri=maliyet_girdileri, kipler=kipler))
        except ValueError:
            continue
    return sonuc


def senaryolar(secim, model_kodu=None, baglayici="sitrik_asit", n=300, maliyet_girdileri=None,
               izgara=SENARYO_IZGARASI, hata_kipi: str = ANA_KIP) -> list[HedefSonucu]:
    return [s[hata_kipi] for s in senaryo_kipleri(secim, model_kodu, baglayici, n, maliyet_girdileri,
                                                   izgara, kipler=(hata_kipi,))]


def sirala(sonuclar: list[HedefSonucu], kabul_orani: float = 0.90) -> list[HedefSonucu]:
    """Maliyet raporu §5.1, belirsizlikle: önce birlikte sağlama olasılığı, sonra indeks."""
    def anahtar(s):
        return (-(s.p_birlikte if s.p_birlikte is not None else s.p_akustik),
                s.indeks if s.indeks is not None else float("inf"))
    return sorted(sonuclar, key=anahtar)
