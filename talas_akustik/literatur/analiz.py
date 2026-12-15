"""Kalibrasyon, sınama ve model seçimi (iş akışı Aşama 5–7).

Kalibrasyon (Aşama 5)
    Amaç: J = numuneler üzerinden ortalama [ numune içi ortalama (α_t − α_ö)² ].
    Her numune eşit ağırlık taşır; yoğun örneklenmiş bir eğri sonucu domine etmez.
    Arama log10(K) × ρ_p ızgarasında, sonra Nelder-Mead ile ince ayar.
    En iyi nokta aralığın ucundaysa uyarı verilir.
    Seriyi dışarıda bırakma (LOSO): her kalibrasyon serisi sırayla çıkarılır,
    parametreler yeniden bulunur → (K, ρ_p) çiftleri = parametre belirsizliği.

Sınama (Aşama 6–7)
    ic_sinama_1, ic_sinama_2 → model seçimi
    dis_sinama              → yalnızca raporlanır (aktarım hatası), seçime girmez

Model seçim kuralı (önceden yazılmış, Aşama 0):
    1. İç sınama numunelerinin (1 ve 2 birlikte, numune başına eşit ağırlık) ortalama MAE'si
       en düşük olan fiziksel model (M1–M4) seçilir.
    2. Fark ESITLIK_TOLERANSI'ndan küçükse karmaşıklığı düşük olan seçilir.
    3. Seçilen model M0'ı geçemiyorsa bu açıkça raporlanır.
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import minimize

from talas_akustik.literatur import modeller as M

DEGERLENDIRME_ARALIGI = (250.0, 2000.0)
BANT_GRUPLARI = {"250–400 Hz": (250, 400), "500–1000 Hz": (500, 1000), "1250–2000 Hz": (1250, 2000)}
ESITLIK_TOLERANSI = 0.02      # ≈ iki kişinin grafikten okuma farkı; gerçek değerle güncellenmeli
LOG_K_ARALIGI = (1.0, 6.0)    # K: 10 – 1.000.000
RHO_P_ARALIGI = (300.0, 1200.0)


def _secili_frekans(n):
    f = n.frekanslar
    s = (f >= DEGERLENDIRME_ARALIGI[0]) & (f <= DEGERLENDIRME_ARALIGI[1])
    return f[s], n.alfa[s]


# ---------------- hata ölçütleri ----------------

@dataclass(frozen=True)
class NumuneHatasi:
    numune_id: str
    rol: str
    mae: float
    rmse: float
    yanlilik: float
    bantlar: dict               # bant adı → MAE
    frekanslar: np.ndarray
    olcum: np.ndarray
    tahmin: np.ndarray
    seri: str = ""              # "kaynak/seri": model hatası seri ağırlıklı örneklenir (hedef.py)


def _seri(n) -> str:
    return f"{getattr(n, 'kaynak', '')}/{getattr(n, 'seri', '') or n.numune_id}"


def numune_hatasi(n, a_tahmin, f, a_olcum) -> NumuneHatasi:
    fark = a_tahmin - a_olcum
    if not np.all(np.isfinite(fark)):
        return NumuneHatasi(n.numune_id, n.rol, math.inf, math.inf, math.nan, {}, f, a_olcum, a_tahmin, _seri(n))
    bantlar = {}
    for ad, (lo, hi) in BANT_GRUPLARI.items():
        s = (f >= lo) & (f <= hi)
        if np.any(s):
            bantlar[ad] = float(np.mean(np.abs(fark[s])))
    return NumuneHatasi(n.numune_id, n.rol, float(np.mean(np.abs(fark))), float(np.sqrt(np.mean(fark ** 2))),
                        float(np.mean(fark)), bantlar, f, a_olcum, a_tahmin, _seri(n))


@dataclass(frozen=True)
class RolOzeti:
    rol: str
    n: int
    mae: float
    rmse: float
    yanlilik: float
    bantlar: dict

    def satir(self) -> str:
        return f"{self.rol}: n={self.n}, MAE={self.mae:.3f}, RMSE={self.rmse:.3f}, yanlılık={self.yanlilik:+.3f}"


def rol_ozeti(rol: str, hatalar: list[NumuneHatasi]) -> RolOzeti | None:
    h = [x for x in hatalar if x.rol == rol]
    if not h:
        return None
    bantlar = defaultdict(list)
    for x in h:
        for k, v in x.bantlar.items():
            bantlar[k].append(v)
    return RolOzeti(rol, len(h), float(np.mean([x.mae for x in h])), float(np.mean([x.rmse for x in h])),
                    float(np.nanmean([x.yanlilik for x in h])), {k: float(np.mean(v)) for k, v in bantlar.items()})


# ---------------- kalibrasyon ----------------

@dataclass(frozen=True)
class Kalibrasyon:
    model: str
    params: dict
    J: float
    kenarda: list                   # ucunda kalan parametre adları
    iliskiler: M.JcaIliskileri | None
    ortalama_egri: tuple | None     # M0 için
    uyarilar: tuple = ()


def _amac(numuneler, kod, params, iliskiler, ortalama, kip="recete"):
    toplam = []
    for n in numuneler:
        f, a = _secili_frekans(n)
        t = M.tahmin(n, kod, params, f, iliskiler, kip, ortalama)
        if not np.all(np.isfinite(t)):
            return 10.0                       # fiziksel olarak geçersiz bölge: büyük ceza
        toplam.append(np.mean((t - a) ** 2))
    return float(np.mean(toplam))


def ortalama_egri(numuneler) -> tuple:
    """M0: kalibrasyon numunelerinin ortak frekanslardaki ortalaması (log-f enterpolasyonu)."""
    izgara = np.geomspace(DEGERLENDIRME_ARALIGI[0], DEGERLENDIRME_ARALIGI[1], 25)
    egriler = [np.interp(np.log(izgara), np.log(n.frekanslar), n.alfa) for n in numuneler]
    return izgara, np.mean(egriler, axis=0)


def kalibre_et(numuneler, kod: str, rho_p_sabit: float | None = None) -> Kalibrasyon:
    """rho_p_sabit verilirse ρ_p ayarlanmaz (ör. literatürden bilinen parçacık yoğunluğu)."""
    if not numuneler:
        raise ValueError("kalibrasyon numunesi yok")
    model = M.MODELLER[kod]
    ortalama = ortalama_egri(numuneler)
    iliskiler = M.jca_iliskilerini_cikar(numuneler) if kod == "M4" else None
    if kod == "M4" and iliskiler is None:
        raise ValueError("M4: kalibrasyon setinde α∞ ve Λ verilmiş en az 2 seri gerekli")
    if kod == "M0":
        return Kalibrasyon(kod, {}, _amac(numuneler, kod, {}, None, ortalama), [], None, ortalama)

    ayarla_rho = "rho_p" in model.serbest and rho_p_sabit is None
    log_ks = np.linspace(*LOG_K_ARALIGI, 51)
    rhos = np.linspace(*RHO_P_ARALIGI, 19) if ayarla_rho else [rho_p_sabit]

    def p(x):
        d = {"K": 10 ** x[0]}
        if "rho_p" in model.serbest:
            d["rho_p"] = x[1] if ayarla_rho else rho_p_sabit
        return d

    en_iyi = (math.inf, None)
    for lk in log_ks:
        for r in rhos:
            x = [lk, r] if ayarla_rho else [lk]
            J = _amac(numuneler, kod, p(x), iliskiler, ortalama)
            if J < en_iyi[0]:
                en_iyi = (J, x)
    # İnce ayar da arama aralığıyla sınırlı (15.12.2026 düzeltmesi: önceden sınırsızdı, aralık dışına çıkabiliyordu).
    sinirlar = [LOG_K_ARALIGI] + ([RHO_P_ARALIGI] if ayarla_rho else [])
    sonuc = minimize(lambda x: _amac(numuneler, kod, p(x), iliskiler, ortalama), en_iyi[1],
                     method="Nelder-Mead", bounds=sinirlar,
                     options={"xatol": 1e-4, "fatol": 1e-8, "maxiter": 400})
    x = sonuc.x if sonuc.fun <= en_iyi[0] else np.array(en_iyi[1])
    params = p(x)

    kenarda, uyarilar = [], []
    if not LOG_K_ARALIGI[0] + 0.1 < math.log10(params["K"]) < LOG_K_ARALIGI[1] - 0.1:
        kenarda.append("K")
    if ayarla_rho and not RHO_P_ARALIGI[0] + 20 < params["rho_p"] < RHO_P_ARALIGI[1] - 20:
        kenarda.append("rho_p")
    if kenarda:
        uyarilar.append(f"{kod}: {', '.join(kenarda)} arama aralığının ucunda; model veriye uymuyor olabilir")
    if ayarla_rho and len({(n.kaynak, n.seri) for n in numuneler}) < 2:
        uyarilar.append(f"{kod}: K ve ρ_p tek seriden ayarlandı; ikisi birbirinden ayırt edilemeyebilir")
    return Kalibrasyon(kod, params, float(min(sonuc.fun, en_iyi[0])), kenarda, iliskiler, ortalama, tuple(uyarilar))


def seriyi_disarida_birak(numuneler, kod: str, rho_p_sabit=None) -> list[dict]:
    """LOSO: her seri çıkarılarak bulunan parametre çiftleri (parametre belirsizliği)."""
    seriler = sorted({(n.kaynak, n.seri) for n in numuneler})
    if len(seriler) < 2:
        return []
    ciftler = []
    for s in seriler:
        kalan = [n for n in numuneler if (n.kaynak, n.seri) != s]
        try:
            ciftler.append({"disarida": f"{s[0]}/{s[1]}", **kalibre_et(kalan, kod, rho_p_sabit).params})
        except ValueError:
            continue
    return ciftler


# ---------------- sınama ve seçim ----------------

def degerlendir(numuneler, kal: Kalibrasyon, kip: str = "recete") -> list[NumuneHatasi]:
    hatalar = []
    for n in numuneler:
        f, a = _secili_frekans(n)
        if f.size == 0:
            continue
        t = M.tahmin(n, kal.model, kal.params, f, kal.iliskiler, kip, kal.ortalama_egri)
        hatalar.append(numune_hatasi(n, t, f, a))
    return hatalar


@dataclass
class ModelSonucu:
    kalibrasyon: Kalibrasyon
    hatalar: list                       # tüm roller (destek hariç)
    ozetler: dict                       # rol → RolOzeti
    ic_mae: float | None
    loso: list = field(default_factory=list)
    olculen_kip_ozetleri: dict = field(default_factory=dict)


@dataclass
class SecimSonucu:
    sonuclar: dict                      # kod → ModelSonucu
    secilen: str | None
    gerekce: str
    m0_gecildi: bool | None
    uyarilar: list
    kalibrasyon_numuneleri: list = field(default_factory=list)   # kapsam etiketi için (hedef.kapsam_araliklari)


def tum_modelleri_calistir(katalog: dict, kodlar=("M0", "M1", "M2", "M3", "M4"),
                           rho_p_sabit: float | None = None) -> SecimSonucu:
    kal_n = [n for n in katalog.values() if n.rol == "kalibrasyon"]
    test_n = [n for n in katalog.values() if n.rol in ("kalibrasyon", "ic_sinama_1", "ic_sinama_2", "dis_sinama")]
    sonuclar, uyarilar = {}, []
    for kod in kodlar:
        try:
            kal = kalibre_et(kal_n, kod, rho_p_sabit)
        except ValueError as e:
            uyarilar.append(f"{kod} çalıştırılamadı: {e}")
            continue
        uyarilar.extend(kal.uyarilar)
        hatalar = degerlendir(test_n, kal)
        ozetler = {r: o for r in ("kalibrasyon", "ic_sinama_1", "ic_sinama_2", "dis_sinama")
                   if (o := rol_ozeti(r, hatalar))}
        ic = [h.mae for h in hatalar if h.rol in ("ic_sinama_1", "ic_sinama_2")]
        ms = ModelSonucu(kal, hatalar, ozetler, float(np.mean(ic)) if ic else None)
        if kod != "M0":
            ms.loso = seriyi_disarida_birak(kal_n, kod, rho_p_sabit)
            olc = degerlendir(test_n, kal, kip="olculen")
            ms.olculen_kip_ozetleri = {r: o for r in ("kalibrasyon", "ic_sinama_1", "ic_sinama_2", "dis_sinama")
                                       if (o := rol_ozeti(r, olc))}
        sonuclar[kod] = ms

    fiziksel = {k: v for k, v in sonuclar.items() if k != "M0" and v.ic_mae is not None and math.isfinite(v.ic_mae)}
    if not fiziksel:
        return SecimSonucu(sonuclar, None, "İç sınama verisi yok; model seçilemedi (Aşama 3'te rol atayın).",
                           None, uyarilar, kal_n)
    en_iyi = min(fiziksel.values(), key=lambda v: v.ic_mae).ic_mae
    adaylar = [k for k, v in fiziksel.items() if v.ic_mae - en_iyi < ESITLIK_TOLERANSI]
    secilen = min(adaylar, key=lambda k: M.MODELLER[k].karmasiklik)
    gerekce = (f"İç sınama MAE en düşük: {en_iyi:.3f}; {ESITLIK_TOLERANSI} farkı içindeki adaylar: "
               f"{', '.join(adaylar)}; en basiti seçildi → {secilen}.").replace("0.", "0,")
    m0 = sonuclar.get("M0")
    m0_gecildi = None if m0 is None or m0.ic_mae is None else fiziksel[secilen].ic_mae < m0.ic_mae
    if m0_gecildi is False:
        uyarilar.append(f"Seçilen model ({secilen}) iç sınamada ortalama eğriyi (M0) geçemedi.")
    return SecimSonucu(sonuclar, secilen, gerekce, m0_gecildi, uyarilar, kal_n)
