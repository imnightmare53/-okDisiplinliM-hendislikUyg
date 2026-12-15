"""Aday modeller M0–M4 (iş akışı Aşama 4).

| Kod | Akustik | Gözeneklilik (Kozeny-Carman'a giren)              | Serbest parametre |
|-----|---------|---------------------------------------------------|-------------------|
| M0  | —       | — (kalibrasyon eğrilerinin ortalaması; alt çıta)  | yok               |
| M1  | Miki    | toplam: 1 − ρ(w_t/ρ_hücre + w_b/ρ_b), ρ_hücre=1500 | K                 |
| M2  | Miki    | taneler arası: 1 − ρ(w_t/ρ_p + w_b/ρ_b)            | K, ρ_p            |
| M3  | JCA     | M2 ile aynı; α∞, Λ, Λ' kapanış bağıntılarıyla      | K, ρ_p            |
| M4  | JCA     | M2 ile aynı; α∞, Λ, Λ' kalibrasyon setinden        | K, ρ_p            |
|     |         | çıkarılan İLİŞKİLERLE (değerler kopyalanmaz)       |                   |

Yoğunluk tanımları (karıştırılmamalı):
    ρ       : yığın (panel) yoğunluğu — levhanın kütlesi / dış hacmi
    ρ_p     : parçacık (zarf) yoğunluğu — talaş tanesinin kütlesi / kendi dış hacmi
              (hücre boşluklarını İÇERİR). Odun türüne ve preslemeye bağlı, ~400–900 kg/m³
    ρ_hücre : hücre çeperi yoğunluğu ≈ 1500 kg/m³ (boşluksuz odun maddesi)
Kozeny-Carman, havanın AKABİLDİĞİ boşluğu ister. Talaşta bu, taneler arası
boşluktur; hücre içi boşluklar (lümenler) akışa pek katılmaz. Bu yüzden fiziksel
olarak doğru tanım M2'dekidir; M1 raporun orijinal tanımıdır ve karşılaştırma
için tutulur. d, elek boyutundan türetilen temsilî tane boyutudur.

İki girdi kipi:
    "recete"  : φ ve σ reçeteden hesaplanır (hedef panel için tek seçenek)
    "olculen" : katalogda ölçülmüş/dolaylı φ ve σ varsa onlar kullanılır.
                Akustik modelin hatasını Kozeny-Carman hatasından ayırmaya yarar (tanı amaçlı).
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from talas_akustik import sabitler
from talas_akustik.akustik.jca import jca_karakteristik, kapanis_parametreleri
from talas_akustik.akustik.miki import miki_karakteristik, yutma_katsayisi
from talas_akustik.akustik.montaj import montajli_yuzey_empedansi
from talas_akustik.girdiler.recete import baglayicilari_yukle

ETA = sabitler.HAVA_VISKOZITESI
PHI_MIN = 0.02   # bunun altı fiziksel olarak anlamsız (neredeyse katı)

# Sertleşmiş bağlayıcı yoğunluğu [kg/m³]. Projede tanımlılar baglayicilar.json'dan;
# diğerleri literatür numuneleri için yaklaşık değerlerdir.
_DIGER_BAGLAYICILAR = {"uf": 1300.0, "muf": 1300.0, "pu": 1200.0, "nisasta": 1500.0, "yok": 1500.0}


def baglayici_yogunlugu(ad: str) -> float:
    ad = (ad or "yok").strip().lower()
    proje = baglayicilari_yukle()
    if ad in proje:
        return float(proje[ad]["yogunluk"])
    return _DIGER_BAGLAYICILAR.get(ad, 1300.0)


@dataclass(frozen=True)
class ModelTanimi:
    kod: str
    ad: str
    akustik: str | None              # "miki" | "jca" | None (M0)
    gozeneklilik: str | None         # "toplam" | "parcacik" | None
    serbest: tuple                   # ayarlanan parametre adları
    karmasiklik: int                 # eşitlikte basit olan seçilir


MODELLER = {
    "M0": ModelTanimi("M0", "Ortalama eğri (alt çıta)", None, None, (), 0),
    "M1": ModelTanimi("M1", "Miki + KC (toplam φ)", "miki", "toplam", ("K",), 1),
    "M2": ModelTanimi("M2", "Miki + KC (taneler arası φ)", "miki", "parcacik", ("K", "rho_p"), 2),
    "M3": ModelTanimi("M3", "JCA kapanış + KC (taneler arası φ)", "jca", "parcacik", ("K", "rho_p"), 3),
    "M4": ModelTanimi("M4", "JCA ilişkiler + KC (taneler arası φ)", "jca", "parcacik", ("K", "rho_p"), 4),
}


@dataclass(frozen=True)
class PanelGirdisi:
    """Hedef panel (veya herhangi bir reçete) için LitNumune ile aynı alan adları."""
    yogunluk: float
    kalinlik: float
    tane_boyutu: float
    hava_boslugu: float = 0.0
    baglayici: str = "sitrik_asit"
    baglayici_orani: float = 0.20
    numune_id: str = "hedef"


@dataclass(frozen=True)
class JcaIliskileri:
    """M4: kalibrasyon setinden çıkarılan boyutsuz ilişkiler ve geçerlilik aralığı.

    α∞ = 1 + c_t·(1−φ)/(2φ)       (c_t = 1 → Berryman kapanışı)
    Λ  = s·√(8ηα∞/(σφ))           (s = 1 → Johnson kapanışı)
    Λ' = r·Λ                      (r = 2 → tipik)
    """
    c_t: float
    s: float
    r: float
    n: int                              # kaç numuneden çıkarıldı
    phi_araligi: tuple
    sigma_araligi: tuple
    yayilim: dict = field(default_factory=dict)   # her katsayının min–max'ı


def jca_iliskilerini_cikar(numuneler) -> JcaIliskileri | None:
    """α∞, Λ, Λ' ve φ, σ'sı katalogda bulunan kalibrasyon numunelerinden ilişki çıkarır.

    Uydurulmuş parametreler burada KULLANILABİLİR: bunlar kalibrasyon verisidir.
    Sınama numunelerine yalnızca ilişkiler (c_t, s, r) taşınır, değerler değil.

    Birleştirme (15.12.2026 düzeltmesi; önceden numune değerlerinin medyanıydı):
      1. Numuneler (kaynak, seri) çiftine göre gruplanır; her seri her katsayıya bir kez katılır
         (seri içinde farklı değerler varsa geometrik ortalamaları). Böylece hava boşluklu
         satırlar gibi aynı numunenin kopyaları ağırlığı çoğaltmaz.
      2. Seri değerleri geometrik ortalamayla birleştirilir. Medyan, değerler iki kümeye
         ayrıldığında kümeler arasındaki boşluğa düşüp bir seri çıkınca sıçrayabiliyordu.
    Geometrik ortalama yalnızca pozitif değerlerle tanımlıdır; pozitif olmayan bir katsayı
    (ör. α∞ ≤ 1 → c_t ≤ 0) birleştirmeye katılmaz.
    """
    ct, s, r, phis, sigs = defaultdict(list), defaultdict(list), defaultdict(list), [], []
    for n in numuneler:
        if None in (n.gozeneklilik.deger, n.sigma.deger, n.tortuosite.deger, n.viskoz_uzunluk.deger):
            continue
        seri = (n.kaynak, n.seri)
        phi, sig, a = n.gozeneklilik.deger, n.sigma.deger, n.tortuosite.deger
        if phi < 1 and (1 - phi) > 1e-6:
            ct[seri].append((a - 1) / ((1 - phi) / (2 * phi)))
        s[seri].append(n.viskoz_uzunluk.deger / math.sqrt(8 * ETA * a / (sig * phi)))
        if n.isil_uzunluk.deger is not None:
            r[seri].append(n.isil_uzunluk.deger / n.viskoz_uzunluk.deger)
        phis.append(phi)
        sigs.append(sig)
    numune_sayisi = sum(len(v) for v in s.values())
    if len(s) < 2:              # en az 2 SERİ (tek serinin kopyaları eşiği geçirmez)
        return None

    def birlestir(gruplar: dict, varsayilan: float) -> float:
        seri_degerleri = [_geometrik_ortalama(v) for v in gruplar.values()]
        seri_degerleri = [x for x in seri_degerleri if x is not None]
        return _geometrik_ortalama(seri_degerleri) or varsayilan

    hepsi = lambda g: [x for v in g.values() for x in v]  # noqa: E731
    ct_l, s_l, r_l = hepsi(ct), hepsi(s), hepsi(r)
    return JcaIliskileri(
        c_t=max(birlestir(ct, 1.0), 0.0), s=birlestir(s, 1.0), r=birlestir(r, 2.0), n=numune_sayisi,
        phi_araligi=(min(phis), max(phis)), sigma_araligi=(min(sigs), max(sigs)),
        yayilim={"c_t": (min(ct_l), max(ct_l)) if ct_l else None, "s": (min(s_l), max(s_l)),
                 "r": (min(r_l), max(r_l)) if r_l else None},
    )


def _geometrik_ortalama(degerler) -> float | None:
    """Pozitif değerlerin geometrik ortalaması; pozitif değer yoksa None."""
    x = [v for v in degerler if v is not None and v > 0 and math.isfinite(v)]
    return float(math.exp(sum(math.log(v) for v in x) / len(x))) if x else None


def gozeneklilik_hesapla(girdi, tur: str, rho_p: float | None) -> float:
    w_t = 1 / (1 + girdi.baglayici_orani)
    w_b = girdi.baglayici_orani / (1 + girdi.baglayici_orani)
    rho_kati = sabitler.ODUN_HUCRE_CEPERI_YOGUNLUGU if tur == "toplam" else rho_p
    return 1 - girdi.yogunluk * (w_t / rho_kati + w_b / baglayici_yogunlugu(girdi.baglayici))


def kozeny_carman(phi: float, d: float, K: float) -> float:
    return K * ETA * (1 - phi) ** 2 / (phi ** 3 * d ** 2)


def ara_degerler(girdi, model: ModelTanimi, params: dict, kip: str = "recete") -> tuple[float, float]:
    """(φ, σ) — modele, parametrelere ve kipe göre."""
    phi = sigma = None
    if kip == "olculen":
        if getattr(girdi, "gozeneklilik", None) is not None and girdi.gozeneklilik.tahminde_kullanilabilir:
            phi = girdi.gozeneklilik.deger
        if getattr(girdi, "sigma", None) is not None and girdi.sigma.tahminde_kullanilabilir:
            sigma = girdi.sigma.deger
    if phi is None:
        phi = gozeneklilik_hesapla(girdi, model.gozeneklilik, params.get("rho_p"))
    if phi <= PHI_MIN or phi >= 1:
        return float(phi), float("nan")
    if sigma is None:
        sigma = kozeny_carman(phi, girdi.tane_boyutu, params["K"])
    return float(phi), float(sigma)


def tahmin(girdi, model_kodu: str, params: dict, frekanslar, iliskiler: JcaIliskileri | None = None,
           kip: str = "recete", ortalama_egri: tuple | None = None) -> np.ndarray:
    """α(f). Fiziksel olarak geçersiz durumda NaN dizisi döner."""
    model = MODELLER[model_kodu]
    f = np.asarray(frekanslar, dtype=float)
    if model.akustik is None:
        if ortalama_egri is None:
            raise ValueError("M0 için kalibrasyon ortalama eğrisi gerekli")
        return np.interp(np.log(f), np.log(ortalama_egri[0]), ortalama_egri[1])

    phi, sigma = ara_degerler(girdi, model, params, kip)
    if not math.isfinite(sigma) or sigma <= 0:
        return np.full(f.shape, np.nan)

    if model.akustik == "miki":
        Zc, kc = miki_karakteristik(f, sigma)
    else:
        if model_kodu == "M4":
            if iliskiler is None:
                raise ValueError("M4 için kalibrasyondan çıkarılmış JCA ilişkileri gerekli")
            tort = 1 + iliskiler.c_t * (1 - phi) / (2 * phi)
            lam = iliskiler.s * math.sqrt(8 * ETA * tort / (sigma * phi))
            Zc, kc = jca_karakteristik(f, phi, sigma, tort, lam, iliskiler.r * lam)
        else:
            Zc, kc = jca_karakteristik(f, phi, sigma)
    Zs = montajli_yuzey_empedansi(f, Zc, kc, girdi.kalinlik, girdi.hava_boslugu)
    return yutma_katsayisi(Zs)


def uygulama_testi(numune) -> float | None:
    """Kod testi (Aşama 2): makalenin KENDİ JCA parametreleriyle makaledeki JCA MODEL eğrisini
    yeniden üretir. Ölçümle değil, yazarların model eğrisiyle karşılaştırılır; aynı denklem +
    aynı parametre → aynı eğri olmalı. Döndürür: MAE (veri yoksa None)."""
    if numune.model_egrisi is None:
        return None
    gerekli = (numune.gozeneklilik, numune.sigma, numune.tortuosite, numune.viskoz_uzunluk, numune.isil_uzunluk)
    if any(p.deger is None for p in gerekli):
        return None
    f, a_model = numune.model_egrisi
    Zc, kc = jca_karakteristik(f, numune.gozeneklilik.deger, numune.sigma.deger, numune.tortuosite.deger,
                               numune.viskoz_uzunluk.deger, numune.isil_uzunluk.deger)
    a = yutma_katsayisi(montajli_yuzey_empedansi(f, Zc, kc, numune.kalinlik, numune.hava_boslugu))
    return float(np.mean(np.abs(a - a_model)))


def kapanis_karsilastirmasi(phi: float, sigma: float) -> dict:
    """Bilgi: kapanış bağıntılarının verdiği α∞, Λ, Λ'."""
    t, l, lp = kapanis_parametreleri(phi, sigma)
    return {"tortuosite": t, "viskoz_uzunluk": l, "isil_uzunluk": lp}
