#!/usr/bin/env python3
"""
pardus-face-auth-helper — Root yetkili yardımcı betik

Bu betik pkexec aracılığıyla çağrılır ve root gerektiren
yüz tanıma işlemlerini (model kaydetme, silme, PAM yapılandırma) yapar.

Kullanım:
  pardus-face-auth-helper register <username> <tmp_pkl_path>
  pardus-face-auth-helper delete <username>
  pardus-face-auth-helper install-pam
  pardus-face-auth-helper remove-pam
"""

import os
import sys
import shutil

MODEL_DIR = "/etc/pardus-face/models"
AUTH_ENGINE = "/usr/local/bin/pardus_auth_engine"
PAM_FILE = "/etc/pam.d/common-auth"
PAM_BACKUP = "/etc/pam.d/common-auth.bak"
PAM_RULE = "auth [success=ok default=ignore] pam_exec.so quiet /usr/local/bin/pardus_auth_engine"


def register(username, tmp_pkl_path):
    """Geçici dosyadaki yüz modelini kalıcı konuma kopyalar"""
    if not os.path.isfile(tmp_pkl_path):
        print(f"Hata: Geçici dosya bulunamadı: {tmp_pkl_path}", file=sys.stderr)
        return 1

    # Model dizinini oluştur
    os.makedirs(MODEL_DIR, mode=0o700, exist_ok=True)

    # Modeli kopyala
    dest = os.path.join(MODEL_DIR, f"{username}.pkl")
    shutil.copy2(tmp_pkl_path, dest)
    os.chmod(dest, 0o600)

    print(f"Yüz modeli kaydedildi: {dest}")
    return 0


def delete(username):
    """Kullanıcının yüz modelini siler"""
    model_path = os.path.join(MODEL_DIR, f"{username}.pkl")
    if os.path.isfile(model_path):
        os.remove(model_path)
        print(f"Yüz modeli silindi: {model_path}")
    else:
        print(f"Model bulunamadı: {model_path}", file=sys.stderr)
    return 0


def install_pam():
    """PAM yapılandırmasına yüz tanıma kuralı ekler"""
    if not os.path.isfile(PAM_FILE):
        print(f"PAM dosyası bulunamadı: {PAM_FILE}", file=sys.stderr)
        return 1

    # Yedek al
    if not os.path.isfile(PAM_BACKUP):
        shutil.copy2(PAM_FILE, PAM_BACKUP)

    # Zaten eklenmişse atla
    with open(PAM_FILE, "r") as f:
        content = f.read()
    if "pardus_auth_engine" in content:
        print("PAM kuralı zaten mevcut.")
        return 0

    # İlk auth satırından önce ekle
    lines = content.split("\n")
    new_lines = []
    inserted = False
    for line in lines:
        if line.startswith("auth") and not inserted:
            new_lines.append(PAM_RULE)
            inserted = True
        new_lines.append(line)

    with open(PAM_FILE, "w") as f:
        f.write("\n".join(new_lines))
    os.chmod(PAM_FILE, 0o644)

    print("PAM kuralı eklendi.")
    return 0


def remove_pam():
    """PAM yapılandırmasından yüz tanıma kuralını kaldırır"""
    if not os.path.isfile(PAM_FILE):
        return 1

    with open(PAM_FILE, "r") as f:
        lines = f.readlines()

    new_lines = [l for l in lines if "pardus_auth_engine" not in l]

    with open(PAM_FILE, "w") as f:
        f.writelines(new_lines)

    print("PAM kuralı kaldırıldı.")
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    command = sys.argv[1]

    if command == "register":
        if len(sys.argv) < 4:
            print("Kullanım: register <username> <tmp_pkl_path>", file=sys.stderr)
            return 1
        return register(sys.argv[2], sys.argv[3])

    elif command == "delete":
        if len(sys.argv) < 3:
            print("Kullanım: delete <username>", file=sys.stderr)
            return 1
        return delete(sys.argv[2])

    elif command == "install-pam":
        return install_pam()

    elif command == "remove-pam":
        return remove_pam()

    else:
        print(f"Bilinmeyen komut: {command}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
