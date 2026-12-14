"""Doğrulama (Şekil 1: "Doğrulama: RD, ayarlı K ile tahmin").

Rapor §4.5:
    RD yalnızca doğrulamada kullanılır (kalibrasyona hiç girmez).
    İki tahmin Koşul 1 ölçümüyle karşılaştırılır:
      kör tahmin   : başlangıç K + HEDEF yoğunluk/kalınlık  (üretimden önce yapılan)
      ayarlı tahmin: ayarlı K    + ÖLÇÜLEN yoğunluk/kalınlık
    Her biri için OMF hesaplanır.

İki tahminin farkı kalibrasyonun ne kazandırdığını gösterir.

Ek (defter 6.4): Koşul 2 ölçümü varsa, aynı ayarlı K ile hiç ayar
yapmadan montaj formülünün bağımsız sınaması da raporlanır.
"""

from dataclasses import dataclass

import numpy as np

from talas_akustik import sabitler
from talas_akustik.akustik.tahmin import TahminSonucu, tahmin_et
from talas_akustik.kalibrasyon.hata_metrikleri import HataOzeti, hata_ozeti


@dataclass(frozen=True)
class DogrulamaSonucu:
    recete_adi: str
    frekanslar: np.ndarray
    olcum: np.ndarray
    olcum_std: np.ndarray
    kor_tahmin: TahminSonucu
    ayarli_tahmin: TahminSonucu
    kor_hata: HataOzeti
    ayarli_hata: HataOzeti
    kosul2: dict | None          # {"frekanslar", "olcum", "olcum_std", "tahmin", "hata"} veya None

    def ozet(self) -> str:
        satirlar = [
            f"Doğrulama — {self.recete_adi} (Koşul 1, {len(self.frekanslar)} bant)",
            f"  Kör tahmin   (K = {self.kor_tahmin.K:g}, hedef değerler):   {self.kor_hata.ozet()}",
            f"  Ayarlı tahmin (K = {self.ayarli_tahmin.K:.0f}, ölçülen değerler): {self.ayarli_hata.ozet()}",
        ]
        if self.kosul2:
            satirlar.append(f"  Koşul 2 bağımsız sınama (aynı K, ayar yok): {self.kosul2['hata'].ozet()}")
        return "\n".join(satirlar)


def _bantlar(ozet):
    secim = np.isin(ozet.frekanslar, sabitler.DEGERLENDIRME_BANTLARI)
    if not np.any(secim):
        raise ValueError("ölçümde değerlendirme bandı yok")
    return ozet.frekanslar[secim], ozet.ortalama[secim], ozet.std[secim]


def dogrula(recete, ozet_kosul1, K_ayarli: float, ozet_kosul2=None,
            K_baslangic: float = sabitler.K_BASLANGIC, model: str = "miki") -> DogrulamaSonucu:
    """model: kalibrasyonda kullanılan modelle AYNI olmalı (K modele özgüdür)."""
    if ozet_kosul1.kosul != 1:
        raise ValueError("doğrulama Koşul 1 ölçümüyle yapılır")
    if ozet_kosul1.recete != recete.ad:
        raise ValueError(f"ölçüm {ozet_kosul1.recete!r}, reçete {recete.ad!r}: eşleşmiyor")

    f, olcum, std = _bantlar(ozet_kosul1)

    # Kör tahmin üretimden önce yapıldığı için ölçüm sıcaklığını bilemez (20 °C varsayılır).
    kor = tahmin_et(recete, K=K_baslangic, frekanslar=f, hava_boslugu=0.0, model=model)
    ayarli = tahmin_et(recete, K=K_ayarli, frekanslar=f, hava_boslugu=0.0,
                       olculen_yogunluk=ozet_kosul1.olculen_yogunluk,
                       olculen_kalinlik=ozet_kosul1.olculen_kalinlik,
                       model=model, sicaklik_c=getattr(ozet_kosul1, "ortalama_sicaklik_c", None))

    kosul2 = None
    if ozet_kosul2 is not None:
        if ozet_kosul2.kosul != 2 or ozet_kosul2.recete != recete.ad:
            raise ValueError("ozet_kosul2 aynı reçetenin Koşul 2 ölçümü olmalı")
        f2, o2, s2 = _bantlar(ozet_kosul2)
        t2 = tahmin_et(recete, K=K_ayarli, frekanslar=f2,
                       hava_boslugu=sabitler.KOSUL2_HAVA_BOSLUGU,
                       olculen_yogunluk=ozet_kosul2.olculen_yogunluk,
                       olculen_kalinlik=ozet_kosul2.olculen_kalinlik,
                       model=model, sicaklik_c=getattr(ozet_kosul2, "ortalama_sicaklik_c", None))
        kosul2 = {"frekanslar": f2, "olcum": o2, "olcum_std": s2,
                  "tahmin": t2, "hata": hata_ozeti(f2, t2.alfa, o2)}

    return DogrulamaSonucu(
        recete_adi=recete.ad, frekanslar=f, olcum=olcum, olcum_std=std,
        kor_tahmin=kor, ayarli_tahmin=ayarli,
        kor_hata=hata_ozeti(f, kor.alfa, olcum),
        ayarli_hata=hata_ozeti(f, ayarli.alfa, olcum),
        kosul2=kosul2,
    )