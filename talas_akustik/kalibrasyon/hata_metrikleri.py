"""Tahmin–ölçüm hata ölçütleri (Rapor §4.5).

OMF (ortalama mutlak fark) = (1/n) Σ |α_tahmin,i − α_ölçüm,i|
    < 0,10 → "iyi"
    < 0,20 → "kabul edilebilir"
    aksi   → "yetersiz"
Bu sınırlar proje ölçütüdür, evrensel standart değildir.

OMF tek başına "ne kadar yanlış"ı söyler, "hangi yönde"yi söylemez.
Bu yüzden yanlılık (ortalama işaretli fark) da raporlanır:
    yanlılık > 0 → model sistematik olarak FAZLA tahmin ediyor
    yanlılık < 0 → model sistematik olarak AZ tahmin ediyor
"""

from dataclasses import dataclass

import numpy as np

from talas_akustik import sabitler


@dataclass(frozen=True)
class HataOzeti:
    omf: float           # ortalama mutlak fark
    yanlilik: float      # ortalama (tahmin − ölçüm)
    en_buyuk_fark: float
    en_buyuk_fark_frekansi: float
    bant_sayisi: int
    degerlendirme: str   # "iyi" | "kabul edilebilir" | "yetersiz"

    def ozet(self) -> str:
        yon = "fazla" if self.yanlilik > 0 else "az"
        return (f"OMF = {self.omf:.3f} ({self.degerlendirme}); model ortalamada "
                f"{abs(self.yanlilik):.3f} {yon} tahmin ediyor; en büyük fark "
                f"{self.en_buyuk_fark:.3f} @ {self.en_buyuk_fark_frekansi:g} Hz "
                f"({self.bant_sayisi} bant)").replace(".", ",")


def omf(tahmin, olcum) -> float:
    t, o = _diziler(tahmin, olcum)
    return float(np.mean(np.abs(t - o)))


def omf_degerlendir(deger: float) -> str:
    if deger < sabitler.OMF_IYI:
        return "iyi"
    if deger < sabitler.OMF_KABUL:
        return "kabul edilebilir"
    return "yetersiz"


def hata_ozeti(frekanslar, tahmin, olcum) -> HataOzeti:
    t, o = _diziler(tahmin, olcum)
    f = np.asarray(frekanslar, dtype=float)
    if f.shape != t.shape:
        raise ValueError("frekans dizisi α dizileriyle aynı uzunlukta olmalı")
    fark = t - o
    i = int(np.argmax(np.abs(fark)))
    deger = float(np.mean(np.abs(fark)))
    return HataOzeti(
        omf=deger,
        yanlilik=float(np.mean(fark)),
        en_buyuk_fark=float(abs(fark[i])),
        en_buyuk_fark_frekansi=float(f[i]),
        bant_sayisi=len(f),
        degerlendirme=omf_degerlendir(deger),
    )


def _diziler(tahmin, olcum):
    t = np.asarray(tahmin, dtype=float)
    o = np.asarray(olcum, dtype=float)
    if t.shape != o.shape:
        raise ValueError(f"tahmin {t.shape} ve ölçüm {o.shape} aynı boyutta olmalı")
    if t.size == 0:
        raise ValueError("boş dizi")
    return t, o