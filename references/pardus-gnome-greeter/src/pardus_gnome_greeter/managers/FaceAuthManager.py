"""
FaceAuthManager - Pardus Yüz Tanıma Yöneticisi

Yüz kayıt, silme, durum kontrolü ve kamera yönetimi işlemlerini yapar.
Model dosyaları /etc/pardus-face/models/ dizininde saklanır.
Root gerektiren işlemler pkexec üzerinden helper betik ile yapılır.
"""

import os
import subprocess
import threading
import pickle

import cv2
import face_recognition


MODEL_DIR = "/etc/pardus-face/models"
HELPER_SCRIPT = "/usr/local/bin/pardus-face-auth-helper"


class FaceAuthManager:
    """Yüz tanıma kayıt ve yönetim işlemleri"""

    def __init__(self):
        self._camera = None
        self._running = False

    # ── Durum Kontrol ──────────────────────────────────────────

    @staticmethod
    def is_face_registered(username=None):
        """Kullanıcının yüz kaydı var mı?"""
        if username is None:
            username = os.environ.get("USER", "")
        model_path = os.path.join(MODEL_DIR, f"{username}.pkl")
        return os.path.isfile(model_path)

    @staticmethod
    def get_current_username():
        """Aktif oturum kullanıcısını döndürür"""
        return os.environ.get("USER", "")

    @staticmethod
    def is_dependencies_installed():
        """face_recognition ve opencv kurulu mu?"""
        try:
            import face_recognition  # noqa: F811
            import cv2  # noqa: F811
            return True
        except ImportError:
            return False

    # ── Kamera ────────────────────────────────────────────────

    @staticmethod
    def get_available_cameras(max_check=4):
        """Kullanılabilir kameraları listeler"""
        cameras = []
        for i in range(max_check):
            cap = cv2.VideoCapture(i)
            if cap.isOpened():
                cameras.append(i)
                cap.release()
        return cameras

    def open_camera(self, camera_index=0):
        """Kamerayı aç"""
        if self._camera is not None:
            self._camera.release()
        self._camera = cv2.VideoCapture(camera_index)
        return self._camera.isOpened()

    def read_frame(self):
        """Kameradan bir kare oku, BGR formatında döndürür"""
        if self._camera is None or not self._camera.isOpened():
            return None
        ret, frame = self._camera.read()
        if not ret:
            return None
        return frame

    def close_camera(self):
        """Kamerayı kapat"""
        if self._camera is not None:
            self._camera.release()
            self._camera = None

    # ── Yüz Kayıt ─────────────────────────────────────────────

    def capture_face_encoding(self, frame):
        """
        Bir BGR frame'den yüz kodlaması çıkarır.
        Başarılıysa encoding döndürür, değilse None.
        Birden fazla yüz varsa None döndürür.
        """
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        face_locations = face_recognition.face_locations(rgb_frame)

        if len(face_locations) != 1:
            return None

        encodings = face_recognition.face_encodings(rgb_frame, face_locations)
        if encodings:
            return encodings[0]
        return None

    def detect_faces(self, frame):
        """
        Frame'deki yüz konumlarını döndürür.
        [(top, right, bottom, left), ...]
        """
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return face_recognition.face_locations(rgb_frame)

    def register_face(self, username, encoding):
        """
        Yüz kodlamasını pkexec helper aracılığıyla kaydeder.
        encoding: numpy array (face_recognition encoding)
        """
        # Encoding'i geçici dosyaya yaz
        tmp_path = f"/tmp/pardus-face-{username}.pkl"
        try:
            with open(tmp_path, "wb") as f:
                pickle.dump(encoding, f)

            # pkexec ile helper'ı çağır
            result = subprocess.run(
                ["pkexec", HELPER_SCRIPT, "register", username, tmp_path],
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0
        except Exception as e:
            print(f"Yüz kayıt hatası: {e}")
            return False
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def delete_face(self, username):
        """Yüz kaydını pkexec helper aracılığıyla siler"""
        try:
            result = subprocess.run(
                ["pkexec", HELPER_SCRIPT, "delete", username],
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0
        except Exception as e:
            print(f"Yüz silme hatası: {e}")
            return False

    # ── Yüz Doğrulama ─────────────────────────────────────────

    def verify_face(self, frame, username, tolerance=0.5):
        """
        Kameradaki yüzü kayıtlı modelle karşılaştırır.
        True/False döndürür.
        """
        model_path = os.path.join(MODEL_DIR, f"{username}.pkl")
        if not os.path.isfile(model_path):
            return False

        try:
            with open(model_path, "rb") as f:
                known_encoding = pickle.load(f)
        except Exception:
            return False

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        face_locations = face_recognition.face_locations(rgb_frame)
        if not face_locations:
            return False

        face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
        for face_encoding in face_encodings:
            matches = face_recognition.compare_faces(
                [known_encoding], face_encoding, tolerance=tolerance
            )
            if matches[0]:
                return True

        return False

    # ── PAM Yapılandırma ───────────────────────────────────────

    @staticmethod
    def install_pam_rule():
        """PAM kuralını yükler (pkexec ile)"""
        try:
            result = subprocess.run(
                ["pkexec", HELPER_SCRIPT, "install-pam"],
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0
        except Exception:
            return False

    @staticmethod
    def remove_pam_rule():
        """PAM kuralını kaldırır (pkexec ile)"""
        try:
            result = subprocess.run(
                ["pkexec", HELPER_SCRIPT, "remove-pam"],
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0
        except Exception:
            return False
