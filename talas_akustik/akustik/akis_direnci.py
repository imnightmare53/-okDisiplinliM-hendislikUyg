"""Hava akış direnci modülü (Geliştirme planı, öncelik 3).

Hesap zincirinin 2. halkası:
    Gözeneklilik → **Kozeny-Carman (σ)** → Miki → montaj

σ nedir?
    Levhanın içinden havayı geçirmeye çalıştığınızda karşılaştığınız
    direnç. 1 m kalınlıkta malzemeden 1 m/s hızla hava geçirmek için
    gereken basınç farkı. Birimi Pa·s/m² (= N·s/m⁴ = rayl/m).
    Ses dalgası da gözeneklerde havayı ileri geri itiyor; sürtünmeyle
    enerjisini ısıya çeviren şey bu dirençtir. Miki modelinin tek
    malzeme girdisi σ'dır.

    σ çok düşük → hava kolayca geçer, sürtünme az, ses yutulmaz.
    σ çok yüksek → hava giremez, ses yüzeyden yansır.
    Arada bir optimum var.

Kozeny-Carman (Rapor §4.2):
    σ = K · η · (1 − φ)² / (φ³ · d²)

    η : havanın dinamik viskozitesi [Pa·s]
    φ : gözeneklilik (gozeneklilik.py)
    d : temsilî tane boyutu [m]
    K : ampirik katsayı. Küresel taneler için teorik değer 180.
        Kullanıcı girdisi DEĞİLDİR; R1–R2 ölçümleriyle ayarlanır.

Duyarlılıklar (aynı φ'de):
    σ ∝ K         → K'yı 2 katına çıkarmak σ'yı 2 katına çıkarır.
    σ ∝ 1/d²      → d'de %10 hata, σ'da ≈ %21 hata yaratır.
    φ'ye çok duyarlı: φ 0,74'ten 0,67'ye inince σ ≈ 2 katına çıkar.

Varsayımlar ve sınırlılıklar: docs/varsayimlar.md §2.
"""

from talas_akustik import sabitler
from talas_akustik.akustik.gozeneklilik import GozenekSonucu
from talas_akustik.girdiler.recete import Recete


def akis_direnci_hesapla(
    gozeneklilik: float,
    tane_boyutu: float,
    K: float = sabitler.K_BASLANGIC,
    viskozite: float = sabitler.HAVA_VISKOZITESI,
) -> float:
    """Saf Kozeny-Carman hesabı. Döndürür: σ [Pa·s/m²]."""
    if not 0.0 < gozeneklilik < 1.0:
        raise ValueError(f"gözeneklilik 0 ile 1 arasında olmalı, {gozeneklilik} verildi")
    if tane_boyutu <= 0:
        raise ValueError("tane_boyutu pozitif olmalı")
    if K <= 0:
        raise ValueError("K pozitif olmalı")

    return K * viskozite * (1.0 - gozeneklilik) ** 2 / (gozeneklilik ** 3 * tane_boyutu ** 2)


def recete_akis_direnci(recete: Recete, gozenek: GozenekSonucu, K: float = sabitler.K_BASLANGIC) -> float:
    """Reçete + gözeneklilik sonucundan σ.

    K parametresi açıkça verilir; çünkü aynı reçete iki farklı K ile
    hesaplanacak: başlangıç K (kör tahmin) ve ayarlı K (doğrulama).
    """
    return akis_direnci_hesapla(gozenek.gozeneklilik, recete.tane_boyutu, K)


def miki_gecerli_frekans_araligi(sigma: float) -> tuple[float, float]:
    """Miki modelinin yaklaşık geçerli olduğu frekans aralığı [Hz].

    Geçerlilik koşulu (öneri belgesi, Sınırlılıklar): 0,01 ≤ f/σ ≤ 1
    → f_min = 0,01·σ,  f_max = σ   (σ, Pa·s/m² cinsinden)
    """
    return 0.01 * sigma, 1.0 * sigma


def k_duyarliligi(gozeneklilik: float, tane_boyutu: float, k_degerleri) -> list[tuple[float, float]]:
    """Duyarlılık analizi: her K için σ. Döndürür: [(K, σ), ...]

    Geliştirme planı öncelik 3 ölçütü: "K için kalibrasyon veya
    duyarlılık analizi yapılmış". Kalibrasyon ölçüm gerektirdiği için
    şimdilik duyarlılık analizi yapılır; α üzerindeki etkisi Miki
    modülünden sonra (adım 5) eklenecek.
    """
    return [(float(K), akis_direnci_hesapla(gozeneklilik, tane_boyutu, K)) for K in k_degerleri]