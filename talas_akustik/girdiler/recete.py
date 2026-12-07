"""Reçete: Şekil 1'deki "Kullanıcı girdileri" kutusunun karşılığı.

İki katman var:
  1. Recete        → içeride kullanılan, SI birimli, değiştirilemez (frozen) yapı.
  2. recete_olustur → kullanıcının laboratuvar birimleriyle (mm, %, kg/m³)
                     reçete girdiği fonksiyon. Dönüştürür ve doğrular.

Recete neden frozen? Kör tahmin kaydedildikten sonra reçetenin sessizce
değişmesi, tahmin–ölçüm karşılaştırmasını geçersiz kılar. Değişiklik
gerekiyorsa yeni bir Recete oluşturulur (dataclasses.replace).
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from talas_akustik.girdiler import birimler

BAGLAYICI_DOSYASI = Path(__file__).resolve().parents[2] / "veri" / "baglayicilar.json"


@lru_cache(maxsize=1)
def baglayicilari_yukle() -> dict:
    """veri/baglayicilar.json dosyasını okur (yalnızca bir kez)."""
    with open(BAGLAYICI_DOSYASI, encoding="utf-8") as f:
        veri = json.load(f)
    return {anahtar: deger for anahtar, deger in veri.items() if not anahtar.startswith("_")}


def baglayici_yogunlugu(baglayici_turu: str) -> float:
    """Sertleşmiş bağlayıcının yoğunluğu ρ_b [kg/m³]."""
    baglayicilar = baglayicilari_yukle()
    if baglayici_turu not in baglayicilar:
        raise KeyError(
            f"Bilinmeyen bağlayıcı: {baglayici_turu!r}. Seçenekler: {sorted(baglayicilar)}"
        )
    return float(baglayicilar[baglayici_turu]["yogunluk"])


@dataclass(frozen=True)
class Recete:
    """Bir levha reçetesi. BÜTÜN alanlar SI birimindedir.

    Alanlar (Şekil 1 sırasıyla):
        ad              : reçete adı, ör. "R1", "R2", "RD"
        baglayici_turu  : "sitrik_asit" veya "pva"
        baglayici_orani : b, katı bağlayıcı / tam kuru talaş kütlesi (0.20 = %20)
        hedef_yogunluk  : ρ, tam kuru levha yoğunluğu [kg/m³]
        kalinlik        : levha kalınlığı [m]
        tane_boyutu     : d, temsilî talaş tane boyutu [m]
        hava_boslugu    : D, panel arkasındaki hava boşluğu [m]; 0 = rijit duvar
        talas_nemi      : u, kuru esasa göre nem (0.04 = %4)
        cozelti_orani   : c, çözeltinin kuru madde kütle payı (0.50 = %50)
    """

    ad: str
    baglayici_turu: str
    baglayici_orani: float
    hedef_yogunluk: float
    kalinlik: float
    tane_boyutu: float
    hava_boslugu: float
    talas_nemi: float
    cozelti_orani: float

    @property
    def rijit_duvara_montaj(self) -> bool:
        return self.hava_boslugu == 0.0


def recete_olustur(
    ad: str,
    baglayici_turu: str,
    baglayici_yuzde: float,
    hedef_yogunluk_kgm3: float,
    kalinlik_mm: float,
    tane_boyutu_mm: float,
    talas_nemi_yuzde: float,
    cozelti_yuzde: float,
    hava_boslugu_mm: float = 0.0,
) -> tuple[Recete, list[str]]:
    """Laboratuvar birimleriyle reçete oluşturur, SI'ya çevirir ve doğrular.

    Hava boşluğu girilmezse rijit duvara montaj kabul edilir (Rapor §4.2).

    Döndürür: (recete, uyarilar)
    Geçersiz girdi varsa GecersizGirdiHatasi fırlatır.

    Örnek (Rapor §4.3 tartım örneği):
        recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    """
    # Döngüsel içe aktarmayı önlemek için burada içe aktarılıyor.
    from talas_akustik.girdiler.dogrulayici import dogrula

    recete = Recete(
        ad=ad,
        baglayici_turu=baglayici_turu,
        baglayici_orani=birimler.yuzde_den_oran(baglayici_yuzde),
        hedef_yogunluk=float(hedef_yogunluk_kgm3),
        kalinlik=birimler.mm_den_m(kalinlik_mm),
        tane_boyutu=birimler.mm_den_m(tane_boyutu_mm),
        hava_boslugu=birimler.mm_den_m(hava_boslugu_mm),
        talas_nemi=birimler.yuzde_den_oran(talas_nemi_yuzde),
        cozelti_orani=birimler.yuzde_den_oran(cozelti_yuzde),
    )
    uyarilar = dogrula(recete)
    return recete, uyarilar