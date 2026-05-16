#!/usr/bin/env python3
"""
pardus_auth_engine — PAM Yüz Tanıma Doğrulama Motoru

PAM (pam_exec) tarafından çağrılır. Kamerayı açar, yüz tanıma yapar.
Başarılıysa exit(0), başarısızsa exit(1) döner.
"""
import cv2
import face_recognition
import pickle
import os
import sys

# PAM_USER ortam değişkeni pam_exec tarafından sağlanır.
username = os.environ.get("PAM_USER")
if not username:
    # Doğrudan çalıştırılırsa mevcut kullanıcıyı al (test amaçlı)
    import getpass
    username = getpass.getuser()

MODEL_DIR = "/etc/pardus-face/models"
model_path = os.path.join(MODEL_DIR, f"{username}.pkl")


def authenticate():
    """Kameradaki yüzü kayıtlı model ile karşılaştırır"""
    # Model dosyası yoksa başarısız say
    if not os.path.exists(model_path):
        return False

    try:
        with open(model_path, "rb") as f:
            known_face_encoding = pickle.load(f)
    except Exception:
        return False

    # Kamerayı aç
    video_capture = cv2.VideoCapture(0)
    if not video_capture.isOpened():
        return False

    match_found = False
    max_attempts = 10  # 10 kare deneme hakkı

    try:
        for _ in range(max_attempts):
            ret, frame = video_capture.read()
            if not ret:
                continue

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # Karedeki yüzleri bul
            face_locations = face_recognition.face_locations(rgb_frame)
            if not face_locations:
                continue

            face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)

            for face_encoding in face_encodings:
                # Kayıtlı yüz ile karşılaştır (tolerans = 0.5)
                matches = face_recognition.compare_faces(
                    [known_face_encoding], face_encoding, tolerance=0.5
                )
                if matches[0]:
                    match_found = True
                    break

            if match_found:
                break
    finally:
        video_capture.release()

    return match_found


if __name__ == "__main__":
    if authenticate():
        sys.exit(0)  # PAM success
    else:
        sys.exit(1)  # PAM auth error
