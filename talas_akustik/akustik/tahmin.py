"""Akustik tahmin (Şekil 1: Simülasyon aracı → "Akustik tahmin: başlangıç ya da ayarlı K").

Bütün hesap zincirini tek çağrıda çalıştırır:
    Reçete → gözeneklilik → σ (Kozeny-Carman, K) → Zc, kc (Miki veya JCA) → Zs (montaj) → α

Hangi değerler kullanılır? (Rapor §4.5)
    Kör tahmin            : hedef yoğunluk, reçete kalınlığı, başlangıç K
    Kalibrasyon / doğrulama: ÖLÇÜLEN kuru yoğunluk ve kalınlık, ayarlı K
    Montaj                : reçetedeki hava boşluğu; ölçüm koşulu için
                            hava_boslugu parametresiyle ezilebilir
                            (aynı numune Koşul 1 ve Koşul 2'de ölçülür).

Doğruluğu artıran seçenekler:
    model="jca"          : tanecikli yapı için fizik tabanlı JCA modeli (akustik/jca.py)
    sicaklik_c           : ölçüm günü hava sıcaklığı → ρ₀, c₀, η düzeltilir (akustik/hava.py)
    olculen_sigma        : σ laboratuvarda ölçüldüyse (ISO 9053) Kozeny-Carman atlanır
    olculen_gozeneklilik : açık gözeneklilik ölçüldüyse hesaplanan toplam φ yerine kullanılır

Sonuç, kullanılan değerleri kendisi taşır. Böylece kayıt dosyasına
bakan biri "bu tahmin hangi K, hangi model ve hangi yoğunlukla yapıldı?"
sorusunun cevabını her zaman bulur.
"""

from dataclasses import dataclass, field, replace

import numpy as np

from talas_akustik import sabitler
from talas_akustik.akustik.akis_direnci import akis_direnci_hesapla
from talas_akustik.akustik.gozeneklilik import GozenekSonucu, recete_gozenekliligi
from talas_akustik.akustik.hava import hava_ozellikleri
from talas_akustik.akustik.jca import jca_karakteristik
from talas_akustik.akustik.miki import miki_gecerli_mi, miki_karakteristik, yutma_katsayisi
from talas_akustik.akustik.montaj import montajli_yuzey_empedansi
from talas_akustik.girdiler.recete import Recete

MODELLER = {"miki": "Miki (1990)", "jca": "JCA (tanecikli kapanış)"}

# Panel toplam akış direnci r = σ·t/(ρ₀c₀) çok küçükse panel ses için neredeyse
# "şeffaftır". İnce dirençli bir tabaka en iyi montajda bile en fazla
# α ≈ 4r/(1+r)² yutabilir: r = 0,1 → α ≤ ~0,33. Verimli bölge r ≈ 1 civarıdır.
SEFFAFLIK_ESIGI = 0.1   # × ρ₀c₀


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
    miki_gecerli: np.ndarray     # her frekans için model geçerli mi? (Miki: 0,01 ≤ f/σ ≤ 1; JCA: hep True)
    uyarilar: tuple = field(default_factory=tuple)
    model: str = "miki"
    sicaklik_c: float | None = None
    sigma_kaynagi: str = "Kozeny-Carman"     # veya "ölçülen"

    @property
    def gecerli_bant_sayisi(self) -> int:
        return int(np.sum(self.miki_gecerli))

    @property
    def model_adi(self) -> str:
        return MODELLER.get(self.model, self.model)


def tahmin_et(
    recete: Recete,
    K: float = sabitler.K_BASLANGIC,
    frekanslar=sabitler.DEGERLENDIRME_BANTLARI,
    olculen_yogunluk: float | None = None,
    olculen_kalinlik: float | None = None,
    hava_boslugu: float | None = None,
    model: str = "miki",
    sicaklik_c: float | None = None,
    olculen_sigma: float | None = None,
    olculen_gozeneklilik: float | None = None,
) -> TahminSonucu:
    """Reçeteden α eğrisi tahmin eder. Bütün değerler SI birimindedir."""
    if model not in MODELLER:
        raise ValueError(f"bilinmeyen model {model!r}; seçenekler: {sorted(MODELLER)}")
    f = np.asarray(frekanslar, dtype=float)
    hava = hava_ozellikleri(sicaklik_c)

    kalinlik = recete.kalinlik if olculen_kalinlik is None else olculen_kalinlik
    bosluk = recete.hava_boslugu if hava_boslugu is None else hava_boslugu
    if kalinlik <= 0:
        raise ValueError("kalınlık pozitif olmalı")

    gozenek = recete_gozenekliligi(recete, olculen_yogunluk=olculen_yogunluk)
    if olculen_gozeneklilik is not None:
        if not 0.0 < olculen_gozeneklilik < 1.0:
            raise ValueError("ölçülen gözeneklilik 0 ile 1 arasında olmalı")
        gozenek = replace(gozenek, gozeneklilik=float(olculen_gozeneklilik))

    if olculen_sigma is not None:
        if olculen_sigma <= 0:
            raise ValueError("ölçülen σ pozitif olmalı")
        sigma, sigma_kaynagi = float(olculen_sigma), "ölçülen"
    else:
        sigma = akis_direnci_hesapla(gozenek.gozeneklilik, recete.tane_boyutu, K, viskozite=hava.viskozite)
        sigma_kaynagi = "Kozeny-Carman"

    if model == "miki":
        Zc, kc = miki_karakteristik(f, sigma, rho0=hava.yogunluk, c0=hava.ses_hizi)
        gecerli = miki_gecerli_mi(f, sigma)
    else:
        Zc, kc = jca_karakteristik(f, gozenek.gozeneklilik, sigma, hava=hava)
        gecerli = np.ones(f.shape, dtype=bool)

    Zs = montajli_yuzey_empedansi(f, Zc, kc, kalinlik, bosluk, rho0=hava.yogunluk, c0=hava.ses_hizi)
    alfa = yutma_katsayisi(Zs, rho0=hava.yogunluk, c0=hava.ses_hizi)

    uyarilar = []
    if not np.all(gecerli):
        disarida = f[~gecerli].astype(int).tolist()
        uyarilar.append(
            f"Miki geçerlilik aralığı (0,01 ≤ f/σ ≤ 1, σ = {sigma:.0f}) dışındaki bantlar: {disarida} Hz"
        )
    if sigma * kalinlik < SEFFAFLIK_ESIGI * hava.empedans:
        uyarilar.append(
            f"Panelin toplam akış direnci çok düşük (σ·t = {sigma * kalinlik:.0f} Pa·s/m, ρ₀c₀ ≈ {hava.empedans:.0f}): "
            "model paneli ses için neredeyse geçirgen görüyor (α hiçbir montajda ≈ 0,3'ü geçemez). Preslenmiş talaşta bu genellikle gerçekçi değildir; "
            "K kalibre edilmeden veya σ ölçülmeden bu sonuca güvenmeyin."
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
        model=model,
        sicaklik_c=hava.sicaklik_c,
        sigma_kaynagi=sigma_kaynagi,
    )
