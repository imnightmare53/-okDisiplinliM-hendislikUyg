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
# Kozeny-Carman kuramsal katsayısı (küresel taneler). Kullanıcı girdisi DEĞİLDİR;
# literatür analizi (talas_akustik/literatur/) K'yı katalog verisiyle ayarlar.
# model.json yokken simülasyon bu değerle kuramsal sonuç verir.
K_BASLANGIC = 180.0

# --- Değerlendirme bantları (1/3 oktav orta frekansları, Hz). Rapor §4.5. ---
DEGERLENDIRME_BANTLARI = (250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000)

# --- Ürün hedefi. Rapor §4.6. ---
HEDEF_BANT_ALT = 500        # [Hz]
HEDEF_BANT_UST = 2000       # [Hz]
HEDEF_ALFA = 0.50           # 500–2000 Hz ortalama dik gelişli α en az bu olmalı
# Resmî hedef montajı (defter 6.2, karar 2026-11-29): 30 mm arka hava boşluğu.
# Duvara dayalı (0 mm) sonuçlar da gösterilir ama bilgi amaçlıdır.
HEDEF_HAVA_BOSLUGU = 0.030  # [m]

# --- Levha üretimi. Rapor §4.3. ---
LEVHA_EN = 0.30             # [m]
LEVHA_BOY = 0.30            # [m]
