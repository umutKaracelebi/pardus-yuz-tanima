# Pardus Yüz Tanıma Entegrasyonu

Bu proje, Pardus işletim sistemi için **yüz tanıma ile oturum açma** özelliğini mevcut karşılama ve login ekranlarına entegre eder.

## 🎯 Özellikler

### Karşılama Ekranı (pardus-gnome-greeter)
- İlk açılış sihirbazında **"Yüz Tanıma"** sayfası
- Kamera önizlemesi ile yüz kaydı
- Kayıt testi ve silme
- Adım atlayarak sonra kurma imkanı

### Login Ekranı (pardus-lightdm-greeter)
- Yüz kaydı olan kullanıcılar için **otomatik kamera açılır**
- Yüz tanınırsa **şifresiz giriş** yapılır
- **"Parola ile giriş"** butonu ile istediğiniz zaman parola moduna geçilebilir
- Yüz 5 saniye içinde tanınamazsa otomatik parola moduna düşer

## 📁 Proje Yapısı

```
pardus-yuz-tanima-utku/
├── auth_engine.py              # PAM auth motoru
├── register_face.py            # CLI yüz kayıt aracı
├── install.sh                  # Otomatik kurulum betiği
├── README.md
└── references/
    ├── pardus-gnome-greeter/   # Karşılama sihirbazı (değiştirilmiş)
    │   └── src/pardus_gnome_greeter/
    │       ├── pages/face_auth.py          # 🆕 Yüz tanıma sayfası
    │       ├── managers/FaceAuthManager.py  # 🆕 Yüz tanıma yöneticisi
    │       └── helpers/face_register_helper.py  # 🆕 pkexec helper
    └── pardus-lightdm-greeter/ # Login ekranı (değiştirilmiş)
        └── src/module/
            └── face_auth.py    # 🆕 Login ekranı yüz tanıma modülü
```

## 🚀 Nasıl Kurulur?

### Hızlı Kurulum

```bash
sudo chmod +x install.sh
sudo ./install.sh
```

Kurulum betiği şunları otomatik yapar:
1. Gerekli paketleri kurar (OpenCV, face_recognition, dlib)
2. PAM auth engine'i sisteme yükler
3. Karşılama ekranına yüz tanıma sayfası ekler
4. Login ekranına yüz tanıma modülü ekler
5. Polkit politikasını kurar
6. PAM yapılandırmasını yapar

### Yüzünüzü Kaydetme

**Yöntem 1 — Karşılama Ekranından:**
Pardus GNOME Greeter'ı açın → "Yüz Tanıma" sayfasına gidin → "Yüzümü Kaydet" butonuna tıklayın.

**Yöntem 2 — Terminalden:**
```bash
sudo pardus_register_face
```

### Login Ekranında Test

Oturumu kapatın. Login ekranında kullanıcınızı seçtiğinizde kamera otomatik açılacak. Kameraya bakın — yüzünüz tanınırsa otomatik giriş yapılacaktır. İsterseniz "Parola ile giriş" butonuna basarak normal parola ekranına geçebilirsiniz.

## ⚠️ Önemli Notlar

**PAM geri alma:** Herhangi bir sorun olursa:
```bash
sudo cp /etc/pam.d/common-auth.bak /etc/pam.d/common-auth
```

**Kamera:** Varsayılan olarak `/dev/video0` kullanılır. Harici kamera için dosyalardaki `VideoCapture(0)` değerini `VideoCapture(1)` yapın.

**Güvenlik:** Yüz modelleri `/etc/pardus-face/models/` dizininde 600 izinle saklanır (sadece root okuyabilir).

## 🔧 Gereksinimler

- Python 3.6+
- OpenCV (`python3-opencv`)
- face_recognition (pip)
- dlib (face_recognition ile birlikte)
- Pardus GNOME Greeter (karşılama sayfası için)
- Pardus LightDM Greeter (login ekranı için)

## 📄 Lisans

GNU General Public License v3.0