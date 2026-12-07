"""Yoğunluk ve gözeneklilik modülü (Geliştirme planı, öncelik 2).

Hesap zincirinin 1. halkası:
    Gözeneklilik → Kozeny-Carman (σ) → Miki → montaj

Fikir:
    Levha = katı (talaş + sertleşmiş bağlayıcı) + hava.
    Levhanın kütlesini biliyoruz (ρ·V). Bu kütle boşluksuz katı olsaydı
    ne kadar hacim kaplardı? Kalan hacim havadır, yani gözenektir.

Formüller (Rapor §4.2):
    w_t = 1 / (1 + b)              talaşın kuru katı içindeki kütle payı
    w_b = b / (1 + b)              bağlayıcının kuru katı içindeki kütle payı
    1/ρ_s = w_t/ρ_t + w_b/ρ_b      katı karışımın yoğunluğu (hacimler toplanır)
    φ = 1 − ρ/ρ_s = 1 − ρ·(w_t/ρ_t + w_b/ρ_b)

    b, kuru TALAŞA göre tanımlıdır (kuru KATIYA göre değil):
    b = 0.20 → bağlayıcı payı w_b = 0.20/1.20 ≈ %16,7.

Varsayımlar (docs/varsayimlar.md):
    - ρ tam kuru levha yoğunluğudur.
    - Kürlenmedeki kütle ve hacim değişimi modellenmez.
    - Hesaplanan φ TOPLAM gözenekliliktir; açık gözenekliliği aşabilir.
      Bu fark kalibrasyonda (K katsayısı) kısmen karşılanır.
"""

from dataclasses import dataclass

from talas_akustik import sabitler
from talas_akustik.girdiler.recete import Recete, baglayici_yogunlugu


class GozeneklilikHatasi(ValueError):
    """Girdiler fiziksel olarak tutarsız bir gözeneklilik veriyor."""


@dataclass(frozen=True)
class GozenekSonucu:
    yogunluk: float           # ρ   levha yoğunluğu (hesapta kullanılan) [kg/m³]
    talas_payi: float         # w_t
    baglayici_payi: float     # w_b
    kati_yogunlugu: float     # ρ_s katı karışımın boşluksuz yoğunluğu [kg/m³]
    gozeneklilik: float       # φ   [0–1]

    @property
    def kati_hacim_orani(self) -> float:
        """1 − φ : levha hacminin katıyla dolu kısmı."""
        return 1.0 - self.gozeneklilik


def kutle_paylari(baglayici_orani: float) -> tuple[float, float]:
    """b (kuru talaşa göre) → (w_t, w_b) (kuru katıya göre)."""
    w_t = 1.0 / (1.0 + baglayici_orani)
    w_b = baglayici_orani / (1.0 + baglayici_orani)
    return w_t, w_b


def kati_yogunlugu(baglayici_orani: float, rho_b: float,
                   rho_t: float = sabitler.ODUN_HUCRE_CEPERI_YOGUNLUGU) -> float:
    """Talaş + bağlayıcı karışımının boşluksuz yoğunluğu ρ_s [kg/m³].

    Kütleler değil HACİMLER toplanır; bu yüzden ağırlıklı harmonik ortalamadır.
    """
    w_t, w_b = kutle_paylari(baglayici_orani)
    return 1.0 / (w_t / rho_t + w_b / rho_b)


def gozeneklilik_hesapla(yogunluk: float, baglayici_orani: float, rho_b: float,
                         rho_t: float = sabitler.ODUN_HUCRE_CEPERI_YOGUNLUGU) -> GozenekSonucu:
    """Saf hesap fonksiyonu: sayılar girer, GozenekSonucu çıkar.

    Reçeteden bağımsızdır; böylece elle hesaplanmış örneklerle
    ve literatür değerleriyle doğrudan test edilebilir.
    """
    w_t, w_b = kutle_paylari(baglayici_orani)
    rho_s = kati_yogunlugu(baglayici_orani, rho_b, rho_t)
    phi = 1.0 - yogunluk / rho_s

    if not 0.0 < phi < 1.0:
        raise GozeneklilikHatasi(
            f"Gözeneklilik {phi:.3f} çıktı (0 ile 1 arasında olmalı). "
            f"Levha yoğunluğu ({yogunluk:g} kg/m³) katı yoğunluğuna ({rho_s:.0f} kg/m³) "
            "eşit veya ondan büyük olamaz."
        )

    return GozenekSonucu(
        yogunluk=yogunluk,
        talas_payi=w_t,
        baglayici_payi=w_b,
        kati_yogunlugu=rho_s,
        gozeneklilik=phi,
    )


def recete_gozenekliligi(recete: Recete, olculen_yogunluk: float | None = None) -> GozenekSonucu:
    """Reçeteden gözeneklilik.

    olculen_yogunluk verilmezse → hedef yoğunluk kullanılır (kör tahmin).
    verilirse              → ölçülen kuru yoğunluk kullanılır
                             (kalibrasyon ve RD karşılaştırması, Rapor §4.5).
    """
    yogunluk = recete.hedef_yogunluk if olculen_yogunluk is None else olculen_yogunluk
    return gozeneklilik_hesapla(
        yogunluk=yogunluk,
        baglayici_orani=recete.baglayici_orani,
        rho_b=baglayici_yogunlugu(recete.baglayici_turu),
    )