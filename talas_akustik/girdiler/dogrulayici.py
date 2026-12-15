"""Girdi doğrulama (Geliştirme planı, öncelik 1).

İki seviye:
  HATA  → fiziksel olarak imkânsız ya da birimi yanlış girilmiş değer.
          GecersizGirdiHatasi fırlatılır, hesap yapılmaz.
  UYARI → fiziksel olarak mümkün ama projede denenen aralığın dışında.
          Hesap yapılır, sonuç "ön eleme" niteliğindedir (öneri belgesi,
          Sınırlılıklar).

Bütün hatalar tek seferde toplanır ve birlikte raporlanır; kullanıcı
birini düzeltip diğerini yeni denemede öğrenmek zorunda kalmaz.
"""

import math

from talas_akustik import sabitler
from talas_akustik.girdiler.recete import Recete, baglayicilari_yukle


class GecersizGirdiHatasi(ValueError):
    """Reçetede bir veya daha fazla geçersiz değer var."""

    def __init__(self, hatalar: list[str]):
        self.hatalar = hatalar
        super().__init__("Geçersiz reçete:\n  - " + "\n  - ".join(hatalar))


# Projede denenen / literatürde makul görülen aralıklar (UYARI sınırları).
# (alt, ust) SI biriminde.
DENENEN_ARALIK = {
    "baglayici_orani": (0.20, 0.30),   # Rapor §4.1: %20–30
    "hedef_yogunluk": (150.0, 800.0),  # Literatür taraması: 155–850 kg/m³
    "kalinlik": (0.010, 0.050),        # 10–50 mm
    "tane_boyutu": (0.0005, 0.005),    # 0.5–5 mm (Boubel vd. 2021)
    "hava_boslugu": (0.0, 0.100),      # 0–100 mm
    "talas_nemi": (0.03, 0.05),        # Rapor §4.1: hedef nem %3–5
}


# SI → kullanıcı birimi (çarpan, birim) — yalnızca mesajlar için.
KULLANICI_BIRIMI = {
    "baglayici_orani": (100, "%"),
    "hedef_yogunluk": (1, "kg/m³"),
    "kalinlik": (1000, "mm"),
    "tane_boyutu": (1000, "mm"),
    "hava_boslugu": (1000, "mm"),
    "talas_nemi": (100, "%"),
}


def _sayi_mi(deger) -> bool:
    """bool, int'in alt sınıfı olduğu için ayrıca dışlanır (True → 1 olmasın)."""
    return isinstance(deger, (int, float)) and not isinstance(deger, bool) and math.isfinite(deger)


def dogrula(recete: Recete) -> list[str]:
    """Reçeteyi doğrular. Hata varsa fırlatır, yoksa uyarı listesini döndürür."""
    hatalar: list[str] = []
    uyarilar: list[str] = []

    # --- 1. Tür kontrolleri: hepsi sonlu sayı olmalı ---
    sayisal_alanlar = [
        "baglayici_orani", "hedef_yogunluk", "kalinlik", "tane_boyutu",
        "hava_boslugu", "talas_nemi", "cozelti_orani",
    ]
    for alan in sayisal_alanlar:
        if not _sayi_mi(getattr(recete, alan)):
            hatalar.append(f"{alan}: sonlu bir sayı olmalı, {getattr(recete, alan)!r} girildi")
    if hatalar:
        # Türler bozuksa aralık kontrolleri anlamsız; burada dur.
        raise GecersizGirdiHatasi(hatalar)

    # --- 2. Fiziksel sınırlar (HATA) ---
    if not recete.ad or not recete.ad.strip():
        hatalar.append("ad: boş olamaz")

    baglayicilar = baglayicilari_yukle()
    if recete.baglayici_turu not in baglayicilar:
        hatalar.append(
            f"baglayici_turu: {recete.baglayici_turu!r} bilinmiyor; seçenekler {sorted(baglayicilar)}"
        )

    if not 0 < recete.baglayici_orani <= 1.0:
        hatalar.append(
            f"baglayici_orani: 0'dan büyük ve en fazla %100 olmalı (girilen %{recete.baglayici_orani * 100:g})"
        )

    if not 0 < recete.hedef_yogunluk < sabitler.ODUN_HUCRE_CEPERI_YOGUNLUGU:
        hatalar.append(
            f"hedef_yogunluk: 0 ile {sabitler.ODUN_HUCRE_CEPERI_YOGUNLUGU:g} kg/m³ arasında olmalı "
            f"(girilen {recete.hedef_yogunluk:g}); g/cm³ girdiyseniz 1000 ile çarpın"
        )

    kalinlik_gecerli = 0 < recete.kalinlik <= 0.5
    if recete.kalinlik <= 0:
        hatalar.append("kalinlik: pozitif olmalı")
    elif recete.kalinlik > 0.5:
        hatalar.append(
            f"kalinlik: {recete.kalinlik * 1000:g} mm çok büyük; değeri m yerine mm ile mi girdiniz?"
        )

    if recete.tane_boyutu <= 0:
        hatalar.append("tane_boyutu: pozitif olmalı")
    # Kalınlık zaten hatalıysa bu karşılaştırma yanıltıcı ikinci bir hata üretir.
    elif kalinlik_gecerli and recete.tane_boyutu >= recete.kalinlik:
        hatalar.append("tane_boyutu: levha kalınlığından küçük olmalı")

    if recete.hava_boslugu < 0:
        hatalar.append("hava_boslugu: negatif olamaz (0 = rijit duvar)")

    if not 0 <= recete.talas_nemi < 1.0:
        hatalar.append("talas_nemi: %0 ile %100 arasında olmalı")

    if not 0 < recete.cozelti_orani <= 1.0:
        hatalar.append("cozelti_orani: 0'dan büyük ve en fazla %100 olmalı (%100 = toz bağlayıcı)")

    if hatalar:
        raise GecersizGirdiHatasi(hatalar)

    # --- 3. Denenen aralık dışı (UYARI) ---
    for alan, (alt, ust) in DENENEN_ARALIK.items():
        deger = getattr(recete, alan)
        if not alt <= deger <= ust:
            # Kullanıcı birimiyle yazılır (ör. %10, 20 mm); iç SI değeri kafa karıştırır.
            carpan, birim = KULLANICI_BIRIMI[alan]
            uyarilar.append(
                f"{alan}: {deger * carpan:g} {birim} projede denenen aralığın "
                f"({alt * carpan:g}–{ust * carpan:g} {birim}) dışında; "
                "tahmin yalnızca ön eleme niteliğindedir"
            )

    return uyarilar