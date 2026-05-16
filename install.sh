#!/bin/bash

# ╔══════════════════════════════════════════════════════════════════╗
# ║  Pardus Yüz Tanıma Entegrasyonu — Kurulum Betiği               ║
# ║                                                                  ║
# ║  Bu betik hem pardus-gnome-greeter (karşılama sihirbazı) hem    ║
# ║  pardus-lightdm-greeter (login ekranı) için yüz tanıma         ║
# ║  özelliğini kurar.                                              ║
# ╚══════════════════════════════════════════════════════════════════╝

set -e

if [ "$EUID" -ne 0 ]; then
  echo "Hata: Kurulum için root (sudo) yetkisine ihtiyacınız var."
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
GREETER_REF="$SCRIPT_DIR/references/pardus-gnome-greeter"
LIGHTDM_REF="$SCRIPT_DIR/references/pardus-lightdm-greeter"

echo "══════════════════════════════════════════════════════════════"
echo "  Pardus Yüz Tanıma Entegrasyonu Kuruluyor..."
echo "══════════════════════════════════════════════════════════════"
echo ""

# ── 1. Sistem Paketleri ───────────────────────────────────────
echo "▸ [1/7] Gerekli sistem paketleri kuruluyor..."
apt update -qq
apt install -y -qq python3 python3-pip python3-setuptools cmake build-essential \
    libopenblas-dev liblapack-dev libx11-dev libgtk-3-dev \
    python3-opencv 2>/dev/null

# ── 2. Python Kütüphaneleri ──────────────────────────────────
echo "▸ [2/7] Python kütüphaneleri kuruluyor (dlib derlemesi zaman alabilir)..."
pip3 install setuptools face_recognition --break-system-packages 2>/dev/null || \
pip3 install setuptools face_recognition 2>/dev/null || \
echo "  ⚠ face_recognition pip ile kurulamadı, manuel kurulum gerekebilir."

# Python 3.13+ uyumluluk düzeltmesi
# face_recognition_models paketi eski pkg_resources kullanıyor,
# Python 3.13'te bu modül kaldırıldı. os.path ile değiştiriyoruz.
echo "▸ [2.5/7] Python 3.13 uyumluluk düzeltmesi uygulanıyor..."
PYTHON_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
for SITE_DIR in \
    "/usr/lib/python3/dist-packages" \
    "/usr/local/lib/python${PYTHON_VER}/dist-packages" \
    "/home/"*"/.local/lib/python${PYTHON_VER}/site-packages" \
    "/root/.local/lib/python${PYTHON_VER}/site-packages"; do

    MODELS_INIT="${SITE_DIR}/face_recognition_models/__init__.py"
    if [ -f "$MODELS_INIT" ] && grep -q "pkg_resources" "$MODELS_INIT"; then
        cat > "$MODELS_INIT" << 'PYEOF'
# -*- coding: utf-8 -*-
# Python 3.13+ uyumlu (pkg_resources yerine os.path)
import os

__author__ = """Adam Geitgey"""
__email__ = 'ageitgey@gmail.com'
__version__ = '0.1.0'

_models_dir = os.path.join(os.path.dirname(__file__), "models")

def pose_predictor_model_location():
    return os.path.join(_models_dir, "shape_predictor_68_face_landmarks.dat")

def pose_predictor_five_point_model_location():
    return os.path.join(_models_dir, "shape_predictor_5_face_landmarks.dat")

def face_recognition_model_location():
    return os.path.join(_models_dir, "dlib_face_recognition_resnet_model_v1.dat")

def cnn_face_detector_model_location():
    return os.path.join(_models_dir, "mmod_human_face_detector.dat")
PYEOF
        echo "  ✓ Düzeltildi: $MODELS_INIT"
    fi
done

# ── 3. PAM Auth Engine ──────────────────────────────────────
echo "▸ [3/7] PAM auth engine kuruluyor..."
cp "$SCRIPT_DIR/auth_engine.py" /usr/local/bin/pardus_auth_engine
chmod +x /usr/local/bin/pardus_auth_engine

# Yüz kayıt aracı (CLI)
cp "$SCRIPT_DIR/register_face.py" /usr/local/bin/pardus_register_face
chmod +x /usr/local/bin/pardus_register_face

# Model dizini
mkdir -p /etc/pardus-face/models
chmod 700 /etc/pardus-face/models

# ── 4. pkexec Helper & Polkit ────────────────────────────────
echo "▸ [4/7] pkexec helper ve polkit politikası kuruluyor..."
HELPER_SRC="$GREETER_REF/src/pardus_gnome_greeter/helpers/face_register_helper.py"
if [ -f "$HELPER_SRC" ]; then
    cp "$HELPER_SRC" /usr/local/bin/pardus-face-auth-helper
    chmod +x /usr/local/bin/pardus-face-auth-helper
fi

POLKIT_SRC="$GREETER_REF/data/polkit/tr.org.pardus.face-auth.policy"
if [ -f "$POLKIT_SRC" ]; then
    cp "$POLKIT_SRC" /usr/share/polkit-1/actions/
fi

# ── 5. pardus-gnome-greeter Entegrasyonu ─────────────────────
echo "▸ [5/7] Pardus GNOME Greeter'a yüz tanıma sayfası ekleniyor..."
GREETER_INSTALL_DIR="/usr/share/pardus/pardus-gnome-greeter"

if [ -d "$GREETER_INSTALL_DIR" ]; then
    # Yeni Python dosyalarını kopyala
    PAGES_DIR="$GREETER_INSTALL_DIR/pardus_gnome_greeter/pages"
    MANAGERS_DIR="$GREETER_INSTALL_DIR/pardus_gnome_greeter/managers"
    HELPERS_DIR="$GREETER_INSTALL_DIR/pardus_gnome_greeter/helpers"

    mkdir -p "$PAGES_DIR" "$MANAGERS_DIR" "$HELPERS_DIR"

    cp "$GREETER_REF/src/pardus_gnome_greeter/pages/face_auth.py" "$PAGES_DIR/"
    cp "$GREETER_REF/src/pardus_gnome_greeter/managers/FaceAuthManager.py" "$MANAGERS_DIR/"
    cp "$GREETER_REF/src/pardus_gnome_greeter/helpers/face_register_helper.py" "$HELPERS_DIR/"
    touch "$HELPERS_DIR/__init__.py"

    # main_window.py'yi güncelle (FaceAuth import ve sayfa ekleme)
    MAIN_WINDOW="$GREETER_INSTALL_DIR/pardus_gnome_greeter/main_window.py"
    if [ -f "$MAIN_WINDOW" ]; then
        cp "$GREETER_REF/src/pardus_gnome_greeter/main_window.py" "$MAIN_WINDOW"
    fi

    # managers/__init__.py güncelle
    MANAGERS_INIT="$GREETER_INSTALL_DIR/pardus_gnome_greeter/managers/__init__.py"
    if [ -f "$MANAGERS_INIT" ]; then
        cp "$GREETER_REF/src/pardus_gnome_greeter/managers/__init__.py" "$MANAGERS_INIT"
    fi

    # __init__.py güncelle
    PACKAGE_INIT="$GREETER_INSTALL_DIR/pardus_gnome_greeter/__init__.py"
    if [ -f "$PACKAGE_INIT" ]; then
        cp "$GREETER_REF/src/pardus_gnome_greeter/__init__.py" "$PACKAGE_INIT"
    fi

    # dist-packages kopyaları da güncelle
    DIST_PKG="/usr/lib/python3/dist-packages/pardus_gnome_greeter"
    if [ -d "$DIST_PKG" ]; then
        mkdir -p "$DIST_PKG/pages" "$DIST_PKG/managers" "$DIST_PKG/helpers"
        cp "$GREETER_REF/src/pardus_gnome_greeter/pages/face_auth.py" "$DIST_PKG/pages/"
        cp "$GREETER_REF/src/pardus_gnome_greeter/managers/FaceAuthManager.py" "$DIST_PKG/managers/"
        cp "$GREETER_REF/src/pardus_gnome_greeter/managers/__init__.py" "$DIST_PKG/managers/"
        cp "$GREETER_REF/src/pardus_gnome_greeter/helpers/face_register_helper.py" "$DIST_PKG/helpers/"
        touch "$DIST_PKG/helpers/__init__.py"
        cp "$GREETER_REF/src/pardus_gnome_greeter/__init__.py" "$DIST_PKG/"
    fi

    # UI ve CSS dosyalarını kopyala
    DATA_DIR="$GREETER_INSTALL_DIR"
    if [ -d "$DATA_DIR/ui" ]; then
        cp "$GREETER_REF/data/ui/FaceAuthPage.ui" "$DATA_DIR/ui/"
    fi
    if [ -d "$DATA_DIR/css" ]; then
        cp "$GREETER_REF/data/css/face-auth.css" "$DATA_DIR/css/"
        cp "$GREETER_REF/data/css/style.css" "$DATA_DIR/css/"
    fi

    # GResource yeniden derle
    GRESOURCE_DIR="$GREETER_INSTALL_DIR"
    GRESOURCE_XML="$GREETER_REF/pardus-gnome-greeter.gresource.xml"
    if [ -f "$GRESOURCE_XML" ] && command -v glib-compile-resources &> /dev/null; then
        echo "  GResource yeniden derleniyor..."
        glib-compile-resources \
            --target="$GRESOURCE_DIR/pardus-gnome-greeter.gresource" \
            --sourcedir="$GRESOURCE_DIR" \
            "$GRESOURCE_XML" 2>/dev/null || \
        echo "  ⚠ GResource derlemesi başarısız (dosya yolları farklı olabilir)"
    fi

    echo "  ✓ Pardus GNOME Greeter güncellendi"
else
    echo "  ⚠ pardus-gnome-greeter kurulu değil, atlanıyor"
fi

# ── 6. pardus-lightdm-greeter Entegrasyonu ────────────────────
echo "▸ [6/7] Pardus LightDM Greeter'a yüz tanıma modülü ekleniyor..."
LIGHTDM_INSTALL_DIR="/usr/share/pardus/pardus-lightdm-greeter"

if [ -d "$LIGHTDM_INSTALL_DIR" ]; then
    # Yüz tanıma modülünü kopyala
    MODULE_DIR="$LIGHTDM_INSTALL_DIR/src/module"
    if [ -d "$MODULE_DIR" ]; then
        cp "$LIGHTDM_REF/src/module/face_auth.py" "$MODULE_DIR/"
        echo "  ✓ face_auth.py modülü eklendi"
    fi

    # CSS güncelle
    CSS_FILE="$LIGHTDM_INSTALL_DIR/data/main.css"
    if [ -f "$CSS_FILE" ]; then
        cp "$LIGHTDM_REF/data/main.css" "$CSS_FILE"
        echo "  ✓ CSS güncellendi"
    fi

    echo "  ✓ Pardus LightDM Greeter güncellendi"
else
    echo "  ⚠ pardus-lightdm-greeter kurulu değil, atlanıyor"
fi

# ── PAM Yapılandırması ───────────────────────────────────────
echo ""
echo "▸ [7/7] PAM yapılandırması yapılıyor..."
PAM_FILE="/etc/pam.d/common-auth"
BACKUP_FILE="/etc/pam.d/common-auth.bak"

if [ ! -f "$BACKUP_FILE" ]; then
    cp "$PAM_FILE" "$BACKUP_FILE"
    echo "  Yedek oluşturuldu: $BACKUP_FILE"
fi

if grep -q "pardus_auth_engine" "$PAM_FILE"; then
    echo "  PAM kuralı zaten yapılandırılmış."
else
    awk '/^auth/ && !inserted {print "auth [success=ok default=ignore] pam_exec.so quiet /usr/local/bin/pardus_auth_engine"; inserted=1} 1' \
        "$PAM_FILE" > /tmp/common-auth.tmp
    mv /tmp/common-auth.tmp "$PAM_FILE"
    chmod 644 "$PAM_FILE"
    echo "  ✓ PAM kuralı eklendi"
fi

echo ""
echo "══════════════════════════════════════════════════════════════"
echo "  ✅ KURULUM BAŞARILI!"
echo ""
echo "  Sonraki adımlar:"
echo "  1. Yüzünüzü kaydetmek için:"
echo "     sudo pardus_register_face"
echo "     veya Pardus Karşılama Ekranı'ndan 'Yüz Tanıma' sayfasını kullanın"
echo ""
echo "  2. Login ekranında test etmek için:"
echo "     Oturumu kapatın ve giriş ekranında kameranıza bakın"
echo ""
echo "  ⚠ Sorun olursa PAM'ı geri almak için:"
echo "     sudo cp /etc/pam.d/common-auth.bak /etc/pam.d/common-auth"
echo "══════════════════════════════════════════════════════════════"
