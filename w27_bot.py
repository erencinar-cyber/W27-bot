import requests
import datetime
import os
import re
import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

# Şifreler GitHub Secrets kasasından çekiliyor
TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
W27_URL = "https://www.apartments-hn.de/en/book-apartment/"
HAFIZA_DOSYASI = "hafiza.txt"

def mesaj_gonder(mesaj):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": mesaj}
    try:
        requests.post(url, data=payload, timeout=15)
    except Exception:
        pass

def html_temizle(metin):
    metin = re.sub(r'^[^>]*>', '', metin)
    metin = re.sub(r'<[^>]+>', ' ', metin)
    return " ".join(metin.split())

def imza_olustur(metin):
    # Dinamik değişebilecek tarih/saat/boşluk farklarını temizleyip sabit bir kimlik üretir
    temiz = re.sub(r'\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b', '', metin.lower())
    temiz = re.sub(r'\s+', ' ', temiz).strip()
    return temiz[:120]

def yurt_kontrol():
    # Almanya kış saati UTC+1 (yaz saati için +2 yapabilirsiniz)
    almanya_saati = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
    saat_str = almanya_saati.strftime("%H:%M")

    driver = None
    try:
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--window-size=1920,1080")
        
        driver = webdriver.Chrome(options=chrome_options)
        driver.get(W27_URL)
        time.sleep(6)
        
        html = driver.page_source
        driver.quit()
        driver = None

        # Sayfa düzgün yüklenmediyse hafızayı silme ve çık
        if "apartments-hn" not in html.lower() or len(html) < 2000:
            return
        
        bulunan_odalar = []
        satirlar = re.split(r'<tr', html, flags=re.IGNORECASE)
        if len(satirlar) < 3:
            satirlar = re.split(r'<div|<li', html, flags=re.IGNORECASE)
            
        for satir in satirlar:
            satir_kucuk = satir.lower()
            if "soon available" in satir_kucuk and "already taken" not in satir_kucuk and "book-property__control" not in satir_kucuk:
                saf_metin = html_temizle(satir)
                if len(saf_metin) > 300:
                    index = saf_metin.lower().find("soon available")
                    bas = max(0, index - 50)
                    son = min(len(saf_metin), index + 50)
                    saf_metin = "... " + saf_metin[bas:son] + " ..."
                    
                if saf_metin and len(saf_metin) > 10:
                    bulunan_odalar.append(saf_metin)

        # Tekrarlayan satırları ayıkla
        benzersiz_odalar = {}
        for oda in bulunan_odalar:
            imza = imza_olustur(oda)
            if imza not in benzersiz_odalar:
                benzersiz_odalar[imza] = oda

        eski_imzalar = []
        if os.path.exists(HAFIZA_DOSYASI):
            with open(HAFIZA_DOSYASI, "r", encoding="utf-8") as f:
                eski_imzalar = [satir.strip() for satir in f.readlines() if satir.strip()]
        
        yeni_imzalar = [imza for imza in benzersiz_odalar if imza not in eski_imzalar]
        
        if len(yeni_imzalar) > 0:
            for imza in yeni_imzalar:
                oda_detayi = benzersiz_odalar[imza]
                mesaj_gonder(f"🚨 [{saat_str}] DİKKAT! W27 Yurdunda YENİ BOŞ ODA!\n\nİlan Detayları:\n{oda_detayi}\n\n🔗 Hemen başvur: {W27_URL}")
            
            with open(HAFIZA_DOSYASI, "w", encoding="utf-8") as f:
                for imza in benzersiz_odalar.keys():
                    f.write(imza + "\n")
                    
        elif len(benzersiz_odalar) == 0 and len(eski_imzalar) > 0:
            # Site gerçekten yüklendi ve artık hiç boş oda kalmadıysa hafızayı temizle
            if "already taken" in html.lower() or "book-property" in html.lower():
                with open(HAFIZA_DOSYASI, "w", encoding="utf-8") as f:
                    f.write("")
                
        # Gece 00:00 - 00:01 arasında SADECE 1 KEZ durum raporu atar (2 dk'lık cron ile tek mesaj)
        elif almanya_saati.hour == 0 and almanya_saati.minute < 2:
            mesaj_gonder(f"ℹ️ [{saat_str}] Sistem çalışıyor, tarayıcı testi başarılı. Yeni boş oda YOK.")
            
    except Exception as e:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
        mesaj_gonder(f"⚠️ [{saat_str}] HATA: Sanal tarayıcı başlatılamadı. Detay: {e}")

yurt_kontrol()
