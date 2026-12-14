"""K ayarı (Şekil 1: "Kalibrasyon: R1 ve R2 ile K ayarı").

Yöntem (Rapor §4.5):
    - Yalnızca Koşul 1 (rijit) ölçümleri kullanılır.
    - R1 ve R2'ye EŞİT ağırlık verilir.
    - Kare hata toplamını en küçük yapan K bulunur.
    - Bulunan K, arama aralığının ucuna düşmemelidir.
    - Tahminde ÖLÇÜLEN kuru yoğunluk ve kalınlık kullanılır.

Amaç fonksiyonu:
    J(K) = ½ · [ ort_R1 (α_t − α_ö)²  +  ort_R2 (α_t − α_ö)² ]
    Her reçetenin kendi bantları üzerinden ortalama alındığı için bant
    sayıları farklı olsa da iki reçete eşit ağırlık taşır.

Arama:
    K birkaç büyüklük mertebesi değişebildiği için (defter 4.1) log10(K)
    üzerinde aranır. Önce kaba tarama (yerel minimuma takılmamak için),
    sonra en iyi noktanın komşuluğunda ince ayar (scipy, sınırlı Brent).
"""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize_scalar

from talas_akustik import sabitler
from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.kalibrasyon.hata_metrikleri import HataOzeti, hata_ozeti

# Varsayılan arama aralığı. Fiziksel beklenti K ≈ 700–5000 (defter 4.2), ama
# aralık bilerek çok geniş tutulur: J'nin yüksek σ kolundaki ikinci vadisi
# (defter 9.1) aralık içinde kalsın ve görülebilsin diye.
K_ALT = 50.0
K_UST = 1e7
KABA_NOKTA = 301   # log ölçekte eşit aralıklı (≈ 0,017 dekad aralık)


@dataclass(frozen=True)
class KalibrasyonVerisi:
    """Bir reçetenin kalibrasyonda kullanılacak ölçüm verisi (Koşul 1)."""
    recete: object               # Recete
    frekanslar: np.ndarray       # ölçülen ve değerlendirmeye giren bantlar
    olcum: np.ndarray            # ortalama α
    olculen_yogunluk: float      # [kg/m³]
    olculen_kalinlik: float      # [m]
    sicaklik_c: float | None = None   # ölçüm sıcaklığı; hava özellikleri buna göre düzeltilir

    @classmethod
    def ozetten(cls, recete, ozet) -> "KalibrasyonVerisi":
        """OlcumOzeti → yalnızca değerlendirme bantlarını alır."""
        if ozet.kosul != 1:
            raise ValueError("Kalibrasyon yalnızca Koşul 1 (rijit) ölçümleriyle yapılır (Rapor §4.5)")
        if ozet.recete != recete.ad:
            raise ValueError(f"ölçüm {ozet.recete!r}, reçete {recete.ad!r}: eşleşmiyor")
        secim = np.isin(ozet.frekanslar, sabitler.DEGERLENDIRME_BANTLARI)
        if not np.any(secim):
            raise ValueError("ölçümde değerlendirme bandı yok")
        return cls(recete, ozet.frekanslar[secim], ozet.ortalama[secim],
                   ozet.olculen_yogunluk, ozet.olculen_kalinlik,
                   getattr(ozet, "ortalama_sicaklik_c", None))


@dataclass(frozen=True)
class KalibrasyonSonucu:
    K: float
    J: float                          # en küçük amaç fonksiyonu değeri
    K_alt: float
    K_ust: float
    kenarda: bool                     # en iyi K aralığın ucunda mı?
    recete_hatalari: dict             # reçete adı → HataOzeti (ayarlı K ile)
    tarama_K: np.ndarray              # kaba tarama (grafik için)
    tarama_J: np.ndarray
    uyarilar: tuple
    model: str = "miki"

    def ozet(self) -> str:
        satirlar = [f"[{self.model}] Ayarlı K = {self.K:.0f} (arama aralığı {self.K_alt:g}–{self.K_ust:g}), J = {self.J:.4f}"]
        satirlar += [f"  {ad}: {h.ozet()}" for ad, h in self.recete_hatalari.items()]
        satirlar += [f"  UYARI: {u}" for u in self.uyarilar]
        return "\n".join(satirlar)


def _tahmin_alfa(veri: KalibrasyonVerisi, K: float, model: str = "miki") -> np.ndarray:
    return tahmin_et(
        veri.recete, K=K, frekanslar=veri.frekanslar,
        olculen_yogunluk=veri.olculen_yogunluk, olculen_kalinlik=veri.olculen_kalinlik,
        hava_boslugu=0.0,                        # Koşul 1
        model=model, sicaklik_c=veri.sicaklik_c,
    ).alfa


def amac_fonksiyonu(K: float, veriler: list[KalibrasyonVerisi], model: str = "miki") -> float:
    """J(K): reçete başına ortalama kare hatanın reçeteler üzerinden ortalaması."""
    return float(np.mean([np.mean((_tahmin_alfa(v, K, model) - v.olcum) ** 2) for v in veriler]))


def yerel_minimumlar(K, J) -> list[tuple[float, float]]:
    """Kaba taramadaki iç yerel minimumlar: [(K, J), ...], J'ye göre sıralı."""
    J = np.asarray(J)
    i = np.where((J[1:-1] < J[:-2]) & (J[1:-1] < J[2:]))[0] + 1
    return sorted(((float(K[k]), float(J[k])) for k in i), key=lambda x: x[1])


def k_ayarla(veriler: list[KalibrasyonVerisi], K_alt: float = K_ALT, K_ust: float = K_UST,
             model: str = "miki") -> KalibrasyonSonucu:
    """R1, R2 (genelde) verileriyle K'yı ayarlar. model: "miki" (Rapor) veya "jca"."""
    if len(veriler) < 1:
        raise ValueError("en az bir reçetenin ölçümü gerekli")
    adlar = [v.recete.ad for v in veriler]
    if len(set(adlar)) != len(adlar):
        raise ValueError(f"aynı reçete iki kez verilmiş: {adlar}")
    if not 0 < K_alt < K_ust:
        raise ValueError("0 < K_alt < K_ust olmalı")

    # 1) Kaba tarama
    log_K = np.linspace(np.log10(K_alt), np.log10(K_ust), KABA_NOKTA)
    J = np.array([amac_fonksiyonu(10 ** x, veriler, model) for x in log_K])
    i = int(np.argmin(J))

    # 2) İnce ayar: en iyi kaba noktanın iki komşusu arasında
    alt, ust = log_K[max(i - 1, 0)], log_K[min(i + 1, len(log_K) - 1)]
    ince = minimize_scalar(lambda x: amac_fonksiyonu(10 ** x, veriler, model),
                           bounds=(alt, ust), method="bounded", options={"xatol": 1e-4})
    K_en_iyi = 10 ** ince.x if ince.fun <= J[i] else 10 ** log_K[i]
    J_en_iyi = min(ince.fun, J[i])

    # 3) Kenar kontrolü (Rapor §4.5)
    kenarda = i <= 1 or i >= len(log_K) - 2
    uyarilar = []
    if kenarda:
        uyarilar.append(
            f"En iyi K ({K_en_iyi:.0f}) arama aralığının ucunda; gerçek minimum aralık dışında "
            "olabilir. Aralığı genişletin veya modelin bu veriye uyup uymadığını sorgulayın."
        )

    # 4) Ek kontroller (defter 9.1): J'nin iki vadisi olabilir (düşük σ ve yüksek σ kolları).
    #    Raporun kenar kontrolü, en iyi nokta aralık içinde bir YEREL minimumsa bunu yakalayamaz.
    yerel = yerel_minimumlar(10 ** log_K, J)
    if len(yerel) > 1:
        uyarilar.append(
            "Amaç fonksiyonunun birden fazla yerel minimumu var: "
            + ", ".join(f"K≈{k:.0f} (J={j:.4f})" for k, j in yerel)
            + ". K tek başına Koşul 1 verisinden belirlenemeyebilir; Koşul 2 ölçümü veya "
              "doğrudan σ ölçümüyle hangisinin fiziksel olduğu kontrol edilmeli."
        )
    if not kenarda and (J[0] < J[1] or J[-1] < J[-2]):
        uc = "alt" if J[0] < J[1] else "üst"
        uyarilar.append(
            f"J aralığın {uc} ucuna doğru hâlâ azalıyor; aralık dışında daha iyi bir minimum "
            "olabilir. Arama aralığını genişletin."
        )
    if len(veriler) == 1:
        uyarilar.append("Tek reçeteyle kalibrasyon yapıldı; rapor R1 ve R2'yi birlikte öngörüyor.")

    hatalar = {v.recete.ad: hata_ozeti(v.frekanslar, _tahmin_alfa(v, K_en_iyi, model), v.olcum) for v in veriler}

    return KalibrasyonSonucu(
        K=float(K_en_iyi), J=float(J_en_iyi), K_alt=K_alt, K_ust=K_ust, kenarda=kenarda,
        recete_hatalari=hatalar, tarama_K=10 ** log_K, tarama_J=J, uyarilar=tuple(uyarilar), model=model,
    )