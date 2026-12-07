"""Tartım hesabı (Şekil 1: Simülasyon aracı → "Tartım hesabı: kütle, nem, çözelti").

Soru: Hedef yoğunlukta bir levha için teraziye kaç gram talaş ve kaç gram
bağlayıcı çözeltisi koymalıyız?

Formüller (Rapor §4.3):
    V        = en · boy · kalınlık
    m_top    = ρ_hedef · V              toplam KURU katı
    m_t      = m_top / (1 + b)          kuru talaş
    m_b      = b · m_t                  kuru (katı) bağlayıcı
    talaş    = m_t · (1 + u)            tartılacak talaş (nemli; u kuru esasa göre)
    çözelti  = m_b / c                  tartılacak çözelti (c = kuru madde payı)

Ölçülmüş pres/kenar kaybı k varsa iki tartım da (1 + k) ile artırılır.

Neden nem kuru esasa göre? TS EN 322 ve etüv yöntemi nemi
(ıslak − kuru)/kuru olarak verir. Bu yüzden talaş = m_t·(1+u) olur;
m_t/(1−u) olmaz.
"""

from dataclasses import dataclass

from talas_akustik import sabitler
from talas_akustik.girdiler.recete import Recete


@dataclass(frozen=True)
class TartimSonucu:
    # Hepsi kg cinsinden (SI). Grama çevirme çıktı katmanının işidir.
    hacim: float                 # V [m³]
    toplam_kuru_kati: float      # m_top
    kuru_talas: float            # m_t
    kuru_baglayici: float        # m_b
    tartilacak_talas: float      # m_t·(1+u)·(1+k)
    tartilacak_cozelti: float    # (m_b/c)·(1+k)
    kayip_payi: float            # k

    @property
    def cozeltideki_su(self) -> float:
        """Çözeltiyle karışıma giren su [kg]. Pres sırasında buhara dönüşür."""
        return self.tartilacak_cozelti - self.kuru_baglayici * (1 + self.kayip_payi)

    @property
    def talastaki_su(self) -> float:
        """Talaşın içindeki su [kg]."""
        return self.tartilacak_talas - self.kuru_talas * (1 + self.kayip_payi)


def tartim_hesapla(
    hedef_yogunluk: float,
    baglayici_orani: float,
    talas_nemi: float,
    cozelti_orani: float,
    kalinlik: float,
    en: float = sabitler.LEVHA_EN,
    boy: float = sabitler.LEVHA_BOY,
    kayip_payi: float = 0.0,
) -> TartimSonucu:
    """Saf hesap fonksiyonu (SI birimleri)."""
    if kayip_payi < 0:
        raise ValueError("kayip_payi negatif olamaz")
    if en <= 0 or boy <= 0:
        raise ValueError("levha eni ve boyu pozitif olmalı")

    hacim = en * boy * kalinlik
    m_top = hedef_yogunluk * hacim
    m_t = m_top / (1 + baglayici_orani)
    m_b = baglayici_orani * m_t

    carpan = 1 + kayip_payi
    return TartimSonucu(
        hacim=hacim,
        toplam_kuru_kati=m_top,
        kuru_talas=m_t,
        kuru_baglayici=m_b,
        tartilacak_talas=m_t * (1 + talas_nemi) * carpan,
        tartilacak_cozelti=(m_b / cozelti_orani) * carpan,
        kayip_payi=kayip_payi,
    )


def recete_tartimi(
    recete: Recete,
    en: float = sabitler.LEVHA_EN,
    boy: float = sabitler.LEVHA_BOY,
    kayip_payi: float = 0.0,
) -> TartimSonucu:
    """Reçeteden tartım. Varsayılan levha 300 × 300 mm; ön denemelerdeki
    küçük levhalar için en ve boy değiştirilebilir (Rapor §4.1)."""
    return tartim_hesapla(
        hedef_yogunluk=recete.hedef_yogunluk,
        baglayici_orani=recete.baglayici_orani,
        talas_nemi=recete.talas_nemi,
        cozelti_orani=recete.cozelti_orani,
        kalinlik=recete.kalinlik,
        en=en,
        boy=boy,
        kayip_payi=kayip_payi,
    )