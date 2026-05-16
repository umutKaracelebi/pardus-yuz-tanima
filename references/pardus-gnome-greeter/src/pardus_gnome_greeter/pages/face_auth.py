"""
FaceAuthPage — Pardus GNOME Greeter Yüz Tanıma Sayfası

Kullanıcıların yüzlerini kaydedebilmelerini, test edebilmelerini
ve kayıtlarını silebilmelerini sağlayan karşılama sihirbazı sayfası.
"""

import gi
import threading
import os

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Gtk, Adw, GLib, GdkPixbuf, Gdk

from locale import gettext as _

# face_recognition/cv2 opsiyonel — kurulu değilse sayfa bunu gösterir
try:
    import cv2
    import face_recognition
    FACE_DEPS_AVAILABLE = True
except ImportError:
    FACE_DEPS_AVAILABLE = False


@Gtk.Template(resource_path='/tr/org/pardus/pardus-gnome-greeter/ui/FaceAuthPage.ui')
class FaceAuthPage(Adw.PreferencesPage):
    __gtype_name__ = 'FaceAuthPage'

    # UI öğeleri
    face_auth_title = Gtk.Template.Child("face_auth_title")
    face_auth_description = Gtk.Template.Child("face_auth_description")
    camera_frame = Gtk.Template.Child("camera_frame")
    camera_preview = Gtk.Template.Child("camera_preview")
    camera_overlay_label = Gtk.Template.Child("camera_overlay_label")
    status_box = Gtk.Template.Child("status_box")
    status_icon = Gtk.Template.Child("status_icon")
    status_label = Gtk.Template.Child("status_label")
    register_button = Gtk.Template.Child("register_button")
    test_button = Gtk.Template.Child("test_button")
    delete_button = Gtk.Template.Child("delete_button")
    skip_label = Gtk.Template.Child("skip_label")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._camera = None
        self._camera_running = False
        self._mode = None  # "register" veya "test"
        self._manager = None

        # Başlık ve açıklama
        self.face_auth_title.set_label(_("Face Login"))
        self.face_auth_description.set_label(
            _("You can log in by looking at the camera instead of entering your password. "
              "Register your face to get started.")
        )
        self.skip_label.set_label(
            _("You can skip this step and set it up later.")
        )

        # Bağımlılık kontrolü
        if not FACE_DEPS_AVAILABLE:
            self._set_status("error",
                _("Required packages (face_recognition, opencv) are not installed. "
                  "Please install them first."))
            self.register_button.set_sensitive(False)
            self.test_button.set_sensitive(False)
            self.delete_button.set_sensitive(False)
            return

        # FaceAuthManager'ı yükle
        from ..managers.FaceAuthManager import FaceAuthManager
        self._manager = FaceAuthManager()

        # Buton bağlantıları
        self.register_button.connect("clicked", self._on_register_clicked)
        self.test_button.connect("clicked", self._on_test_clicked)
        self.delete_button.connect("clicked", self._on_delete_clicked)

        # İlk durum güncelle
        self._update_status()

    def _get_username(self):
        """Aktif kullanıcı adını döndürür"""
        return os.environ.get("USER", "")

    def _update_status(self):
        """Kayıt durumuna göre UI'ı günceller"""
        username = self._get_username()
        registered = self._manager.is_face_registered(username)

        if registered:
            self._set_status("success", _("Face registered for user: {}").format(username))
            self.register_button.set_label(_("Re-register Face"))
            self.register_button.remove_css_class("suggested-action")
            self.test_button.set_sensitive(True)
            self.delete_button.set_sensitive(True)
        else:
            self._set_status("info", _("No face registered yet. Register to enable face login."))
            self.register_button.set_label(_("Register Face"))
            self.register_button.add_css_class("suggested-action")
            self.test_button.set_sensitive(False)
            self.delete_button.set_sensitive(False)

    def _set_status(self, status_type, message):
        """Durum mesajını ve ikonunu günceller"""
        # Eski CSS sınıflarını temizle
        for cls in ["face-auth-status-success", "face-auth-status-error", "face-auth-status-info"]:
            self.status_label.remove_css_class(cls)
            self.status_icon.remove_css_class(cls)

        if status_type == "success":
            self.status_icon.set_from_icon_name("emblem-ok-symbolic")
            self.status_label.add_css_class("face-auth-status-success")
            self.status_icon.add_css_class("face-auth-status-success")
        elif status_type == "error":
            self.status_icon.set_from_icon_name("dialog-error-symbolic")
            self.status_label.add_css_class("face-auth-status-error")
            self.status_icon.add_css_class("face-auth-status-error")
        else:
            self.status_icon.set_from_icon_name("dialog-information-symbolic")
            self.status_label.add_css_class("face-auth-status-info")
            self.status_icon.add_css_class("face-auth-status-info")

        self.status_label.set_label(message)

    # ── Kamera İşlemleri ───────────────────────────────────────

    def _start_camera(self, mode):
        """Kamerayı başlatır ve önizleme döngüsünü çalıştırır"""
        if self._camera_running:
            self._stop_camera()

        self._mode = mode
        self._camera_running = True
        self.camera_frame.set_visible(True)

        if mode == "register":
            self.camera_overlay_label.set_label(_("Look at the camera... Detecting face..."))
            self.register_button.set_sensitive(False)
        else:
            self.camera_overlay_label.set_label(_("Verifying face..."))
            self.test_button.set_sensitive(False)

        # Kamera thread'i başlat
        thread = threading.Thread(target=self._camera_loop, daemon=True)
        thread.start()

    def _stop_camera(self):
        """Kamerayı durdurur"""
        self._camera_running = False
        if self._camera is not None:
            self._camera.release()
            self._camera = None

    def _camera_loop(self):
        """Arka plan thread'inde kamera döngüsü"""
        self._camera = cv2.VideoCapture(0)
        if not self._camera.isOpened():
            GLib.idle_add(self._on_camera_error, _("Camera could not be opened."))
            return

        frame_count = 0
        max_frames = 150  # ~5 saniye (30fps)

        while self._camera_running and frame_count < max_frames:
            ret, frame = self._camera.read()
            if not ret:
                continue

            frame_count += 1

            # Her 2 frame'de bir UI güncelle (performans)
            if frame_count % 2 == 0:
                GLib.idle_add(self._update_preview, frame.copy())

            # Her 5 frame'de bir yüz algılama yap
            if frame_count % 5 == 0:
                if self._mode == "register":
                    self._try_register(frame)
                elif self._mode == "test":
                    self._try_verify(frame)

                # Eğer işlem tamamlandıysa çık
                if not self._camera_running:
                    break

        # Zaman aşımı
        if self._camera_running:
            GLib.idle_add(self._on_camera_timeout)

        if self._camera is not None:
            self._camera.release()
            self._camera = None

    def _update_preview(self, frame):
        """Kamera frame'ini GtkPicture'a aktarır"""
        if not self._camera_running:
            return

        # Yüzleri algıla ve kare çiz
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            face_locations = face_recognition.face_locations(rgb)

            for (top, right, bottom, left) in face_locations:
                cv2.rectangle(frame, (left, top), (right, bottom), (0, 200, 100), 2)

            # BGR → RGB dönüşümü (GdkPixbuf RGB kullanır)
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb_frame.shape

            pixbuf = GdkPixbuf.Pixbuf.new_from_data(
                rgb_frame.tobytes(),
                GdkPixbuf.Colorspace.RGB,
                False, 8, w, h, w * ch
            )

            texture = Gdk.Texture.new_for_pixbuf(pixbuf)
            self.camera_preview.set_paintable(texture)

            # Yüz durumunu göster
            if len(face_locations) == 1:
                self.camera_overlay_label.set_label(_("Face detected! Processing..."))
            elif len(face_locations) > 1:
                self.camera_overlay_label.set_label(_("Multiple faces detected. Only look at the camera alone."))
            else:
                self.camera_overlay_label.set_label(_("Looking for face..."))
        except Exception:
            pass

    def _try_register(self, frame):
        """Kayıt modunda yüz yakalamaya çalışır"""
        encoding = self._manager.capture_face_encoding(frame)
        if encoding is not None:
            # Yüz bulundu, kaydet
            username = self._get_username()
            success = self._manager.register_face(username, encoding)
            self._camera_running = False

            if success:
                # PAM kuralını da yükle
                self._manager.install_pam_rule()
                GLib.idle_add(self._on_register_success)
            else:
                GLib.idle_add(self._on_register_error)

    def _try_verify(self, frame):
        """Test modunda yüz doğrulamaya çalışır"""
        username = self._get_username()
        matched = self._manager.verify_face(frame, username)
        if matched:
            self._camera_running = False
            GLib.idle_add(self._on_verify_success)

    # ── Callback'ler ──────────────────────────────────────────

    def _on_register_clicked(self, button):
        """Yüz kayıt butonu tıklandı"""
        self._start_camera("register")

    def _on_test_clicked(self, button):
        """Test butonu tıklandı"""
        self._start_camera("test")

    def _on_delete_clicked(self, button):
        """Kaydı sil butonu tıklandı"""
        username = self._get_username()
        success = self._manager.delete_face(username)
        if success:
            self._manager.remove_pam_rule()
            self._set_status("info", _("Face registration deleted."))
        else:
            self._set_status("error", _("Could not delete registration."))
        self._update_status()

    def _on_register_success(self):
        """Kayıt başarılı"""
        self._stop_camera()
        self.camera_frame.set_visible(False)
        self._set_status("success", _("Face registered successfully! You can now log in with your face."))
        self._update_status()

    def _on_register_error(self):
        """Kayıt başarısız"""
        self._stop_camera()
        self.camera_frame.set_visible(False)
        self._set_status("error", _("Could not register face. Please try again."))
        self.register_button.set_sensitive(True)

    def _on_verify_success(self):
        """Doğrulama başarılı"""
        self._stop_camera()
        self.camera_frame.set_visible(False)
        self._set_status("success", _("Face recognized! Everything works correctly."))
        self.test_button.set_sensitive(True)

    def _on_camera_error(self, message):
        """Kamera hatası"""
        self._stop_camera()
        self.camera_frame.set_visible(False)
        self._set_status("error", message)
        self.register_button.set_sensitive(True)
        self.test_button.set_sensitive(True)

    def _on_camera_timeout(self):
        """Kamera zaman aşımı"""
        self._stop_camera()
        self.camera_frame.set_visible(False)
        if self._mode == "register":
            self._set_status("error",
                _("Face could not be detected. Please make sure there is enough light and try again."))
            self.register_button.set_sensitive(True)
        else:
            self._set_status("error", _("Face could not be recognized. Try again."))
            self.test_button.set_sensitive(True)
