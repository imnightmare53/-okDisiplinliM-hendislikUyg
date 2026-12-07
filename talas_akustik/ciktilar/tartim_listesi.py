"""Tartım listesi (Şekil 1: "Tartım listesi: talaş ve çözelti (g)").

Laboratuvardaki ekibin terazinin başında okuyacağı çıktı. Hesap yapmaz;
TartimSonucu'nu grama çevirip okunur hâle getirir. Terazi hassasiyeti
0,01 g olduğu için (Rapor §4.7) değerler 2 ondalıkla yazılır.
"""

from talas_akustik.girdiler import birimler
from talas_akustik.girdiler.recete import Recete
from talas_akustik.tartim.tartim_hesabi import TartimSonucu


def tartim_listesi_metni(recete: Recete, tartim: TartimSonucu) -> str:
    g = birimler.kg_dan_g
    satirlar = [
        f"TARTIM LİSTESİ — {recete.ad}",
        f"Bağlayıcı: {recete.baglayici_turu}  |  b = %{birimler.oran_dan_yuzde(recete.baglayici_orani):g}"
        f"  |  hedef ρ = {recete.hedef_yogunluk:g} kg/m³  |  kalınlık = {birimler.m_den_mm(recete.kalinlik):g} mm",
        f"Talaş nemi u = %{birimler.oran_dan_yuzde(recete.talas_nemi):g}"
        f"  |  çözelti kuru madde c = %{birimler.oran_dan_yuzde(recete.cozelti_orani):g}"
        f"  |  kayıp payı = %{birimler.oran_dan_yuzde(tartim.kayip_payi):g}",
        "-" * 44,
        f"{'TARTILACAK TALAŞ':<28}{g(tartim.tartilacak_talas):>12.2f} g",
        f"{'TARTILACAK ÇÖZELTİ':<28}{g(tartim.tartilacak_cozelti):>12.2f} g",
        "-" * 44,
        f"{'  kuru talaş':<28}{g(tartim.kuru_talas):>12.2f} g",
        f"{'  kuru bağlayıcı':<28}{g(tartim.kuru_baglayici):>12.2f} g",
        f"{'  toplam kuru katı':<28}{g(tartim.toplam_kuru_kati):>12.2f} g",
        f"{'  talaştaki su':<28}{g(tartim.talastaki_su):>12.2f} g",
        f"{'  çözeltideki su':<28}{g(tartim.cozeltideki_su):>12.2f} g",
    ]
    return "\n".join(satirlar)


def tartim_listesi_sozluk(recete: Recete, tartim: TartimSonucu) -> dict:
    """Kayıt/CSV için gram cinsinden düz sözlük."""
    g = birimler.kg_dan_g
    return {
        "recete": recete.ad,
        "tartilacak_talas_g": round(g(tartim.tartilacak_talas), 2),
        "tartilacak_cozelti_g": round(g(tartim.tartilacak_cozelti), 2),
        "kuru_talas_g": round(g(tartim.kuru_talas), 2),
        "kuru_baglayici_g": round(g(tartim.kuru_baglayici), 2),
        "toplam_kuru_kati_g": round(g(tartim.toplam_kuru_kati), 2),
        "kayip_payi": tartim.kayip_payi,
    }