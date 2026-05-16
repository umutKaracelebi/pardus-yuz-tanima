"""
pardus-lightdm-greeter Yüz Tanıma Modülü

Bu modül login ekranına yüz tanıma ile giriş yapma özelliği ekler.
Kullanıcı seçildiğinde /etc/pardus-face/models/{username}.pkl dosyası
kontrol edilir. Eğer kayıt varsa, kamera açılır ve yüz tanıma başlar.
Kullanıcı dilerse butonla parola moduna geçebilir.

Modüler mimariyle uyumludur — module_init() ile yüklenir.
"""

import os
import threading
import time as time_module

# Bu modül pardus-lightdm-greeter'ın exec() ile yüklediği ortamda çalışır.
# lightdm, loginwindow, Gtk, Gdk, GLib, GdkPixbuf gibi
# global değişkenler zaten tanımlıdır.

MODEL_DIR = "/etc/pardus-face/models"
FACE_AUTH_ENABLED = True

# face_recognition / opencv kontrolü
try:
    import cv2
    import face_recognition
    import pickle
except ImportError:
    FACE_AUTH_ENABLED = False
    debug("face_auth: face_recognition veya opencv kurulu değil, modül devre dışı")


class FaceAuthModule:
    """Login ekranında yüz tanıma ile giriş"""

    def __init__(self):
        self._camera = None
        self._running = False
        self._face_auth_available = False
        self._current_username = None
        self._original_login_handler = None

        # UI öğelerini oluştur
        self._build_ui()

        # Orijinal kullanıcı değişim olayını yakala
        self._hook_username_change()

    def _build_ui(self):
        """
        Programatik olarak yüz tanıma UI'ını oluşturur.
        ui_stack_login'e yeni 'page_face_auth' sayfası ekler.
        """
        o = loginwindow.o

        # Ana container
        self.face_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.face_box.set_halign(Gtk.Align.CENTER)
        self.face_box.set_valign(Gtk.Align.CENTER)

        # Kullanıcı adı label (mevcut stack'teki ile senkron)
        self.face_username_label = Gtk.Label()
        self.face_username_label.get_style_context().add_class("text")
        self.face_box.pack_start(self.face_username_label, False, False, 0)

        # Kamera görüntü alanı
        self.camera_image = Gtk.Image()
        self.camera_image.set_size_request(250 * scale, 188 * scale)
        self.camera_image.get_style_context().add_class("face-auth-camera")
        self.face_box.pack_start(self.camera_image, False, False, 5)

        # Durum etiketi
        self.status_label = Gtk.Label()
        self.status_label.set_text(_("Kameraya bakın..."))
        self.status_label.get_style_context().add_class("text")
        self.status_label.get_style_context().add_class("face-auth-status")
        self.face_box.pack_start(self.status_label, False, False, 0)

        # Spinner (yüz tanınıyor animasyonu)
        self.face_spinner = Gtk.Spinner()
        self.face_spinner.set_size_request(24, 24)
        self.face_box.pack_start(self.face_spinner, False, False, 0)

        # "Parola ile giriş" butonu
        self.switch_to_password_btn = Gtk.Button()
        switch_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        switch_box.set_halign(Gtk.Align.CENTER)
        switch_icon = Gtk.Image.new_from_icon_name("dialog-password-symbolic", 0)
        switch_icon.set_pixel_size(int(12 * scale))
        switch_label = Gtk.Label(label=_("Use password instead"))
        switch_label.get_style_context().add_class("text")
        switch_box.pack_start(switch_icon, False, False, 0)
        switch_box.pack_start(switch_label, False, False, 0)
        self.switch_to_password_btn.add(switch_box)
        self.switch_to_password_btn.get_style_context().add_class("button")
        self.switch_to_password_btn.set_size_request(int(250 * scale), int(31 * scale))
        self.switch_to_password_btn.connect("clicked", self._on_switch_to_password)
        self.face_box.pack_start(self.switch_to_password_btn, False, False, 5)

        # Stack'e ekle
        o("ui_stack_login").add_named(self.face_box, "page_face_auth")
        self.face_box.show_all()

    def _hook_username_change(self):
        """Kullanıcı değişim olaylarını yakalar"""
        o = loginwindow.o

        # Mevcut username entry'sinin changed sinyaline bağlan
        o("ui_entry_username").connect("changed", self._on_username_changed)

        # Kullanıcı butonuna da bağlan (tıklama ile kullanıcı değişimi)
        # İlk kontrol yap
        username = o("ui_entry_username").get_text()
        if username:
            GLib.idle_add(self._check_face_auth, username)

    def _on_username_changed(self, widget):
        """Kullanıcı adı değiştiğinde çağrılır"""
        username = widget.get_text().strip()
        if username:
            self._check_face_auth(username)

    def _check_face_auth(self, username):
        """Kullanıcının yüz kaydı var mı kontrol eder"""
        model_path = os.path.join(MODEL_DIR, f"{username}.pkl")
        self._face_auth_available = os.path.isfile(model_path)
        self._current_username = username

        debug(f"face_auth: Kullanıcı={username}, kayıt={'VAR' if self._face_auth_available else 'YOK'}")

        if self._face_auth_available and loginwindow.greeter_loaded:
            # Yüz tanıma moduna geç
            self._start_face_auth(username)
        else:
            # Normal parola modunda kal
            self._stop_face_auth()

    def _start_face_auth(self, username):
        """Yüz tanıma modunu başlatır"""
        o = loginwindow.o

        # UI'ı güncelle
        self.face_username_label.set_markup(
            f"<span font='12'><b>{username}</b></span>"
        )
        self.status_label.set_text(_("Looking at the camera..."))
        self.face_spinner.start()

        # Stack'i yüz tanıma sayfasına çevir
        o("ui_stack_login").set_visible_child_name("page_face_auth")

        # Kamera thread'ini başlat
        self._running = True
        thread = threading.Thread(target=self._face_auth_loop, args=(username,), daemon=True)
        thread.start()

    def _stop_face_auth(self):
        """Yüz tanıma modunu durdurur"""
        self._running = False
        self.face_spinner.stop()
        if self._camera is not None:
            try:
                self._camera.release()
            except:
                pass
            self._camera = None

    def _switch_to_password_mode(self):
        """Parola moduna geçer"""
        o = loginwindow.o
        self._stop_face_auth()
        o("ui_stack_login").set_visible_child_name("page_main")
        o("ui_entry_password").grab_focus()

    def _on_switch_to_password(self, widget):
        """Parola butonu tıklandı"""
        self._switch_to_password_mode()

    def _face_auth_loop(self, username):
        """Arka plan thread'inde yüz tanıma döngüsü"""
        model_path = os.path.join(MODEL_DIR, f"{username}.pkl")

        # Model yükle
        try:
            with open(model_path, "rb") as f:
                known_encoding = pickle.load(f)
        except Exception as e:
            debug(f"face_auth: Model yükleme hatası: {e}")
            GLib.idle_add(self._on_auth_error, _("Face model could not be loaded."))
            return

        # Kamerayı aç
        self._camera = cv2.VideoCapture(0)
        if not self._camera.isOpened():
            debug("face_auth: Kamera açılamadı")
            GLib.idle_add(self._on_auth_error, _("Camera could not be opened."))
            return

        frame_count = 0
        max_frames = 150  # ~5 saniye

        while self._running and frame_count < max_frames:
            ret, frame = self._camera.read()
            if not ret:
                time_module.sleep(0.03)
                continue

            frame_count += 1

            # Her 3 frame'de bir önizleme güncelle
            if frame_count % 3 == 0:
                GLib.idle_add(self._update_camera_preview, frame.copy())

            # Her 5 frame'de bir yüz tanıma yap
            if frame_count % 5 == 0:
                try:
                    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    face_locations = face_recognition.face_locations(rgb_frame)

                    if face_locations:
                        face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
                        for face_encoding in face_encodings:
                            matches = face_recognition.compare_faces(
                                [known_encoding], face_encoding, tolerance=0.5
                            )
                            if matches[0]:
                                debug("face_auth: YÜZ TANINDI!")
                                self._running = False
                                GLib.idle_add(self._on_auth_success)
                                break
                except Exception as e:
                    debug(f"face_auth: Tanıma hatası: {e}")

            if not self._running:
                break

            time_module.sleep(0.03)

        # Zaman aşımı
        if self._running:
            self._running = False
            GLib.idle_add(self._on_auth_timeout)

        # Kamera kapat
        try:
            if self._camera is not None:
                self._camera.release()
                self._camera = None
        except:
            pass

    def _update_camera_preview(self, frame):
        """Kamera görüntüsünü GTK Image'a aktarır"""
        if not self._running:
            return

        try:
            # Yüzleri işaretle
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            face_locations = face_recognition.face_locations(rgb)
            for (top, right, bottom, left) in face_locations:
                cv2.rectangle(frame, (left, top), (right, bottom), (0, 200, 100), 2)

            # BGR → RGB
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # Resize for display
            target_w = int(250 * scale)
            target_h = int(188 * scale)
            rgb_frame = cv2.resize(rgb_frame, (target_w, target_h))

            h, w, ch = rgb_frame.shape
            pixbuf = GdkPixbuf.Pixbuf.new_from_data(
                rgb_frame.tobytes(),
                GdkPixbuf.Colorspace.RGB,
                False, 8, w, h, w * ch
            )
            self.camera_image.set_from_pixbuf(pixbuf)

            # Yüz durumu
            if face_locations:
                self.status_label.set_text(_("Face detected, verifying..."))
            else:
                self.status_label.set_text(_("Looking at the camera..."))
        except Exception as e:
            debug(f"face_auth: Önizleme hatası: {e}")

    def _on_auth_success(self):
        """Yüz tanıma başarılı — giriş yap"""
        self.face_spinner.stop()
        self.status_label.set_text(_("Face recognized! Logging in..."))
        self._stop_face_auth()

        # LightDM'e parola gönder — PAM face auth kuralı bunu otomatik onaylar
        # PAM'da pam_exec ile pardus_auth_engine çalıştırılır,
        # o da yüzü tanıdığı için success döner.
        # Biz yine de lightdm.respond() ile bir şeyler göndermemiz gerekiyor
        # çünkü lightdm bir prompt bekler.
        username = self._current_username
        if username:
            lightdm.set(username=username, password="")
            lightdm.login()

    def _on_auth_error(self, message):
        """Yüz tanıma hatası"""
        self.face_spinner.stop()
        self.status_label.set_text(message)
        self._stop_face_auth()
        # 2 saniye sonra parola moduna düş
        GLib.timeout_add(2000, self._switch_to_password_mode)

    def _on_auth_timeout(self):
        """Zaman aşımı — parola moduna geç"""
        self.face_spinner.stop()
        self.status_label.set_text(_("Face not recognized. Switching to password..."))
        # 1.5 saniye sonra parola moduna geç
        GLib.timeout_add(1500, self._switch_to_password_mode)


# ── Modül global değişken ──
face_auth_module = None


def module_init():
    """pardus-lightdm-greeter modül yükleyicisi tarafından çağrılır"""
    global face_auth_module

    if not FACE_AUTH_ENABLED:
        debug("face_auth: Bağımlılıklar eksik, modül yüklenmedi")
        return

    if not get("face-auth", True, "pardus"):
        debug("face_auth: Yapılandırmada devre dışı")
        return

    try:
        face_auth_module = FaceAuthModule()
        debug("face_auth: Modül başarıyla yüklendi")
    except Exception as e:
        debug(f"face_auth: Modül yükleme hatası: {e}")
        import traceback
        debug(traceback.format_exc())
