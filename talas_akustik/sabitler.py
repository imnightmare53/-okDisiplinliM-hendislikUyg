"""Projede kullanılan fiziksel sabitler ve proje kararları.

Kural: Kodun içinde açıklamasız sayı yazılmaz. Her sabit burada, birimiyle
ve nereden geldiğiyle birlikte tanımlanır. İçerideki bütün değerler SI
birimindedir (m, kg, s, Pa). Kullanıcıya dönük birimler (mm, %, g/cm³)
yalnızca girdiler/birimler.py içinde dönüştürülür.
"""

# --- Hava (20 °C, 1 atm; ölçümler 20 °C şartlandırma ortamında yapılıyor) ---
HAVA_VISKOZITESI = 1.81e-5      # η  [Pa·s]  dinamik viskozite
HAVA_YOGUNLUGU = 1.204          # ρ₀ [kg/m³]
SES_HIZI = 343.2                # c₀ [m/s]

# --- Malzeme ---
# Odun hücre çeperi (tam kuru, boşluksuz katı) yoğunluğu. Rapor §4.2.
ODUN_HUCRE_CEPERI_YOGUNLUGU = 1500.0   # ρ_t [kg/m³]

# --- Akış direnci modeli ---
# Kozeny-Carman başlangıç katsayısı. Kullanıcı girdisi DEĞİLDİR;
# R1–R2 ölçümleriyle kalibrasyon modülü ayarlar. Rapor §4.2.
K_BASLANGIC = 180.0

# Gerekçeli alternatif başlangıç K (defter 4.1–4.2, karar 2026-11-29).
# Küresel olmayan taneler için Kozeny-Carman: K = 180/ψ²; yassı talaş için ψ ≈ 0,5 → 720.
# Kör tahmin hem K_BASLANGIC hem K_ALTERNATIF ile kaydedilir.
TALAS_KURESELLIGI = 0.5
K_ALTERNATIF = K_BASLANGIC / TALAS_KURESELLIGI ** 2
KOR_TAHMIN_K_DEGERLERI = (K_BASLANGIC, K_ALTERNATIF)

# --- Değerlendirme bantları (1/3 oktav orta frekansları, Hz). Rapor §4.5. ---
DEGERLENDIRME_BANTLARI = (250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000)

# --- Ürün hedefi. Rapor §4.6. ---
HEDEF_BANT_ALT = 500        # [Hz]
HEDEF_BANT_UST = 2000       # [Hz]
HEDEF_ALFA = 0.50           # 500–2000 Hz ortalama dik gelişli α en az bu olmalı
# Resmî hedef montajı (defter 6.2, karar 2026-11-29: ekip onayına sunulacak).
# Koşul 2 = 30 mm arka hava boşluğu. Koşul 1 sonuçları da raporlanır ama bilgi amaçlıdır.
HEDEF_HAVA_BOSLUGU = 0.030  # [m]

# --- Doğrulama sınırları (proje ölçütü, evrensel standart değil). Rapor §4.5. ---
OMF_IYI = 0.10
OMF_KABUL = 0.20

# --- Levha üretimi. Rapor §4.3. ---
LEVHA_EN = 0.30             # [m]
LEVHA_BOY = 0.30            # [m]
LEVHA_KALINLIK = 0.020      # [m]  (20 mm çıta)

# --- Ölçüm senaryoları. Rapor §4.4. ---
KOSUL1_HAVA_BOSLUGU = 0.0   # [m]  rijit arka plakaya dayalı
KOSUL2_HAVA_BOSLUGU = 0.030 # [m]  30 mm arka hava boşluğu


# --- Reçete rolleri. Rapor §4.5. ---
KALIBRASYON_RECETELERI = ("R1", "R2")   # yalnızca K ayarında kullanılır
DOGRULAMA_RECETESI = "RD"                # yalnızca doğrulamada kullanılır