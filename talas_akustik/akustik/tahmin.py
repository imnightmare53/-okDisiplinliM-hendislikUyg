"""Akustik tahmin (Şekil 1: Simülasyon aracı → "Akustik tahmin: başlangıç ya da ayarlı K").

Bütün hesap zincirini tek çağrıda çalıştırır:
    Reçete → gözeneklilik → σ (Kozeny-Carman, K) → Zc, kc (Miki) → Zs (montaj) → α

Hangi değerler kullanılır? (Rapor §4.5)
    Kör tahmin            : hedef yoğunluk, reçete kalınlığı, başlangıç K
    Kalibrasyon / doğrulama: ÖLÇÜLEN kuru yoğunluk ve kalınlık, ayarlı K
    Montaj                : reçetedeki hava boşluğu; ölçüm koşulu için
                            hava_boslugu parametresiyle ezilebilir
                            (aynı numune Koşul 1 ve Koşul 2'de ölçülür).

Sonuç, kullanılan değerleri kendisi taşır. Böylece kayıt dosyasına
bakan biri "bu tahmin hangi K ve hangi yoğunlukla yapıldı?" sorusunun
cevabını her zaman bulur.
"""

from dataclasses import dataclass, field

import numpy as np

from talas_akustik import sabitler
from talas_akustik.akustik.akis_direnci import akis_direnci_hesapla
from talas_akustik.akustik.gozeneklilik import GozenekSonucu, recete_gozenekliligi
from talas_akustik.akustik.miki import miki_gecerli_mi, miki_karakteristik, yutma_katsayisi
from talas_akustik.akustik.montaj import montajli_yuzey_empedansi
from talas_akustik.girdiler.recete import Recete


@dataclass(frozen=True)
class TahminSonucu:
    recete: Recete
    K: float
    yogunluk: float              # hesapta kullanılan [kg/m³]
    kalinlik: float              # hesapta kullanılan [m]
    hava_boslugu: float          # hesapta kullanılan [m]
    olculen_degerler_mi: bool    # True: ölçülen yoğunluk/kalınlık kullanıldı
    gozenek: GozenekSonucu
    sigma: float                 # [Pa·s/m²]
    frekanslar: np.ndarray       # [Hz]
    alfa: np.ndarray             # dik gelişli ses yutma katsayısı
    miki_gecerli: np.ndarray     # her frekans için 0,01 ≤ f/σ ≤ 1 mi?
    uyarilar: tuple = field(default_factory=tuple)

    @property
    def gecerli_bant_sayisi(self) -> int:
        return int(np.sum(self.miki_gecerli))


def tahmin_et(
    recete: Recete,
    K: float = sabitler.K_BASLANGIC,
    frekanslar=sabitler.DEGERLENDIRME_BANTLARI,
    olculen_yogunluk: float | None = None,
    olculen_kalinlik: float | None = None,
    hava_boslugu: float | None = None,
) -> TahminSonucu:
    """Reçeteden α eğrisi tahmin eder. Bütün değerler SI birimindedir."""
    f = np.asarray(frekanslar, dtype=float)

    kalinlik = recete.kalinlik if olculen_kalinlik is None else olculen_kalinlik
    bosluk = recete.hava_boslugu if hava_boslugu is None else hava_boslugu
    if kalinlik <= 0:
        raise ValueError("kalınlık pozitif olmalı")

    gozenek = recete_gozenekliligi(recete, olculen_yogunluk=olculen_yogunluk)
    sigma = akis_direnci_hesapla(gozenek.gozeneklilik, recete.tane_boyutu, K)

    Zc, kc = miki_karakteristik(f, sigma)
    Zs = montajli_yuzey_empedansi(f, Zc, kc, kalinlik, bosluk)
    alfa = yutma_katsayisi(Zs)
    gecerli = miki_gecerli_mi(f, sigma)

    uyarilar = []
    if not np.all(gecerli):
        disarida = f[~gecerli].astype(int).tolist()
        uyarilar.append(
            f"Miki geçerlilik aralığı (0,01 ≤ f/σ ≤ 1, σ = {sigma:.0f}) dışındaki bantlar: {disarida} Hz"
        )

    return TahminSonucu(
        recete=recete,
        K=K,
        yogunluk=gozenek.yogunluk,
        kalinlik=kalinlik,
        hava_boslugu=bosluk,
        olculen_degerler_mi=(olculen_yogunluk is not None or olculen_kalinlik is not None),
        gozenek=gozenek,
        sigma=sigma,
        frekanslar=f,
        alfa=alfa,
        miki_gecerli=gecerli,
        uyarilar=tuple(uyarilar),
    )