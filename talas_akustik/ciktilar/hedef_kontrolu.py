"""Hedef kontrolü (Şekil 1: "Ses yutma grafiği → Hedef karşılandı mı?").

Hedef (Rapor §4.6): 500–2000 Hz bandında ORTALAMA dik gelişli α ≥ 0,50.

Öneri belgesindeki ifade ("500–2000 Hz'de α ≥ 0,5") her bantta sağlanması
olarak da okunabilir (defter 6.3). Bu yüzden iki sonuç birlikte raporlanır:
    ortalama_gecti     → resmî ölçüt (rapor)
    tum_bantlar_gecti  → daha sıkı okuma; bilgi amaçlı

Resmî hedef montajı Koşul 2'dir (defter 6.2 kararı, sabitler.HEDEF_HAVA_BOSLUGU).
Koşul 1 sonuçları da hesaplanır ama "bilgi amaçlı" olarak etiketlenir.

Aynı fonksiyon hem tahmine hem ölçüme uygulanır: girdi yalnızca
frekanslar ve α'dır. Tahminlerde ayrıca hedef banttaki bütün değerlerin
Miki geçerlilik aralığında olup olmadığı da raporlanır.
"""

from dataclasses import dataclass

import numpy as np

from talas_akustik import sabitler


@dataclass(frozen=True)
class HedefKontrolu:
    bant_alt: float
    bant_ust: float
    hedef: float
    frekanslar: tuple            # hedef banttaki frekanslar [Hz]
    alfalar: tuple               # bu frekanslardaki α
    ortalama: float
    ortalama_gecti: bool         # resmî ölçüt
    tum_bantlar_gecti: bool      # sıkı okuma
    gecemeyen_bantlar: tuple     # α < hedef olan frekanslar
    model_gecerli: bool | None   # tahmin için: hedef banttaki tüm bantlar Miki aralığında mı? ölçüm için None
    resmi_kosul: bool | None = None   # resmî hedef montajında mı değerlendirildi? (None: bilinmiyor)

    def ozet(self) -> str:
        durum = "KARŞILANDI" if self.ortalama_gecti else "KARŞILANMADI"
        on_ek = {True: "Resmî hedef", False: "Bilgi amaçlı hedef kontrolü", None: "Hedef"}[self.resmi_kosul]
        satir = (f"{on_ek} ({self.bant_alt:g}–{self.bant_ust:g} Hz ort. α ≥ {_tr(self.hedef)}): "
                 f"{durum} — ortalama α = {_tr(self.ortalama)}")
        if self.gecemeyen_bantlar:
            satir += f"; hedefin altındaki bantlar: {', '.join(f'{f:g}' for f in self.gecemeyen_bantlar)} Hz"
        if self.model_gecerli is False:
            satir += " [UYARI: hedef banttaki bazı tahminler Miki geçerlilik aralığı dışında]"
        if self.resmi_kosul is False:
            satir += " — resmî hedef Koşul 2 (30 mm boşluk) için tanımlı"
        return satir


def _tr(x: float) -> str:
    """0.5 → '0,50' (Türkçe ondalık virgül)."""
    return f"{x:.2f}".replace(".", ",")


def hedef_kontrolu(
    frekanslar,
    alfa,
    miki_gecerli=None,
    resmi_kosul: bool | None = None,
    bant_alt: float = sabitler.HEDEF_BANT_ALT,
    bant_ust: float = sabitler.HEDEF_BANT_UST,
    hedef: float = sabitler.HEDEF_ALFA,
) -> HedefKontrolu:
    f = np.asarray(frekanslar, dtype=float)
    a = np.asarray(alfa, dtype=float)
    if f.shape != a.shape:
        raise ValueError("frekans ve α dizileri aynı uzunlukta olmalı")

    secim = (f >= bant_alt) & (f <= bant_ust)
    if not np.any(secim):
        raise ValueError(f"{bant_alt:g}–{bant_ust:g} Hz aralığında hiç frekans yok")

    # Hedef bandın iki ucu da verilerde olmalı; yoksa ortalama farklı bir bandı temsil eder.
    if not (np.any(np.isclose(f, bant_alt)) and np.any(np.isclose(f, bant_ust))):
        raise ValueError(f"Hedef bandın uç frekansları ({bant_alt:g} ve {bant_ust:g} Hz) verilerde bulunmalı")

    f_bant, a_bant = f[secim], a[secim]
    ortalama = float(np.mean(a_bant))
    gecemeyen = tuple(float(x) for x in f_bant[a_bant < hedef])

    model_gecerli = None
    if miki_gecerli is not None:
        model_gecerli = bool(np.all(np.asarray(miki_gecerli)[secim]))

    return HedefKontrolu(
        bant_alt=bant_alt,
        bant_ust=bant_ust,
        hedef=hedef,
        frekanslar=tuple(float(x) for x in f_bant),
        alfalar=tuple(float(x) for x in a_bant),
        ortalama=ortalama,
        ortalama_gecti=ortalama >= hedef,
        tum_bantlar_gecti=len(gecemeyen) == 0,
        gecemeyen_bantlar=gecemeyen,
        model_gecerli=model_gecerli,
        resmi_kosul=resmi_kosul,
    )


def resmi_montaj_mi(hava_boslugu: float) -> bool:
    return bool(np.isclose(hava_boslugu, sabitler.HEDEF_HAVA_BOSLUGU))


def tahmin_hedef_kontrolu(tahmin) -> HedefKontrolu:
    """TahminSonucu için kısayol (Miki geçerliliği ve montaj dahil)."""
    return hedef_kontrolu(tahmin.frekanslar, tahmin.alfa, miki_gecerli=tahmin.miki_gecerli,
                          resmi_kosul=resmi_montaj_mi(tahmin.hava_boslugu))