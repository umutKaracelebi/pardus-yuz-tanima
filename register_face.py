#!/usr/bin/env python3
import cv2
import face_recognition
import pickle
import os
import sys
import getpass

# Kayıt dizini
MODEL_DIR = "/etc/pardus-face/models"

def main():
    if os.geteuid() != 0:
        print("Hata: Bu betik root yetkisiyle (sudo) çalıştırılmalıdır!")
        sys.exit(1)
        
    username = input("Yüzü kaydedilecek kullanıcının adını girin (Örn: ali): ").strip()
    if not username:
        print("Geçersiz kullanıcı adı.")
        sys.exit(1)

    print("Kamera başlatılıyor, lütfen kameraya bakın...")
    
    # Kamerayı aç (genellikle 0 veya 1)
    video_capture = cv2.VideoCapture(0)
    
    if not video_capture.isOpened():
        print("Hata: Kamera açılamadı. Lütfen kameranın bağlı olduğundan emin olun.")
        sys.exit(1)

    face_encoding = None
    
    try:
        while True:
            ret, frame = video_capture.read()
            if not ret:
                print("Kameradan görüntü alınamadı.")
                break
                
            # Kameradan gelen görüntüyü ekranda göster (opsiyonel ama kullanıcıya yardımcı olur)
            cv2.imshow('Yüz Kayıt - Çıkmak için Q\'ya basın', frame)
            
            # Görüntüyü BGR'den RGB'ye çevir (face_recognition RGB kullanır)
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Yüzlerin konumlarını bul
            face_locations = face_recognition.face_locations(rgb_frame)
            
            if len(face_locations) == 1:
                print("Yüz tespit edildi! İşleniyor...")
                # Yüzün matematiksel kodlamasını çıkar
                encodings = face_recognition.face_encodings(rgb_frame, face_locations)
                if encodings:
                    face_encoding = encodings[0]
                    print("Yüz başarıyla kodlandı!")
                    break
            elif len(face_locations) > 1:
                print("Ekranda birden fazla yüz var, lütfen sadece siz kameraya bakın.")
                
            # 'q' tuşuna basılırsa çık
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    finally:
        video_capture.release()
        cv2.destroyAllWindows()

    if face_encoding is not None:
        if not os.path.exists(MODEL_DIR):
            os.makedirs(MODEL_DIR, mode=0o700)
            
        model_path = os.path.join(MODEL_DIR, f"{username}.pkl")
        
        with open(model_path, "wb") as f:
            pickle.dump(face_encoding, f)
            
        # Dosya izinlerini güvenli hale getir (sadece root okuyabilsin)
        os.chmod(model_path, 0o600)
        print(f"Başarılı! Yüz verisi {username} kullanıcısı için {model_path} yoluna kaydedildi.")
    else:
        print("Yüz kaydedilemedi.")

if __name__ == "__main__":
    main()
