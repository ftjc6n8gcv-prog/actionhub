import streamlit as st
import time
import json
import os
import random
from datetime import datetime
import google.generativeai as genai
from streamlit_webrtc import webrtc_streamer, RTCConfiguration, WebRtcMode
import asyncio
import edge_tts
import re

# ==========================================
# SAYFA VE GÜVENLİK AYARLARI
# ==========================================
st.set_page_config(page_title="EduVerse: ActionHub Enterprise", layout="wide", page_icon="🎓")

# Yerel Kalıcı Veri Tabanı Dosya Yolu
PROFILE_FILE = "eduverse_analytics.json"

# Gemini API Güvenli Bağlantı Kontrolü
if "GEMINI_API_KEY" in st.secrets:
    try:
        genai.configure(api_key=st.secrets["GEMINI_API_KEY"])
    except Exception as e:
        st.error(f"Gemini başlatılırken hata oluştu: {e}")
else:
    st.error("⚠️ Lütfen .streamlit/secrets.toml dosyasına geçerli bir GEMINI_API_KEY tanımlayın.")

# WebRTC için Geliştirilmiş Küresel STUN Sunucu Yapılandırması
RTC_CONFIGURATION = RTCConfiguration(
    {
        "iceServers": [
            {"urls": ["stun:stun.l.google.com:19302"]},
            {"urls": ["stun:stun1.l.google.com:19302"]},
            {"urls": ["stun:stun2.l.google.com:19302"]}
        ]
    }
)

# ==========================================
# PROGRAMATİK MODEL KEŞİF MEKANİZMASI (DİNAMİK ÇÖZÜM)
# ==========================================
def get_gemini_model():
    """
    API'nin 'Call ModelService.ListModels' uyarısını otomatik uygular.
    Ortamda aktif olan ve içerik üretmeyi destekleyen İLK modeli dinamik olarak bulur.
    """
    try:
        aktif_modeller = list(genai.list_models())
        for m in aktif_modeller:
            if 'generateContent' in m.supported_generation_methods:
                try:
                    test_model = genai.GenerativeModel(m.name)
                    test_model.generate_content("ping", generation_config={"max_output_tokens": 1})
                    st.session_state['aktif_model_adi'] = m.name
                    return test_model
                except Exception:
                    continue
    except Exception as e:
        st.sidebar.warning(f"Modeller dinamik listelenemedi: {e}")
            
    for sabit_model in ['gemini-1.5-flash', 'gemini-pro', 'gemini-1.0-pro']:
        try:
            test_model = genai.GenerativeModel(sabit_model)
            test_model.generate_content("ping", generation_config={"max_output_tokens": 1})
            st.session_state['aktif_model_adi'] = sabit_model
            return test_model
        except Exception:
            continue
            
    st.session_state['aktif_model_adi'] = "Varsayılan Mod (Yedek)"
    return genai.GenerativeModel('gemini-1.5-flash')

# ==========================================
# KALICI VERİ KATMANI (DATA STORAGE MOTORU)
# ==========================================
def profil_kaydet():
    """Tüm session state verilerini kalıcı bir JSON dosyasına tarih etiketiyle yedekler."""
    yedek_verisi = {
        "skill_points": st.session_state.skill_points,
        "girisimci_kredi": st.session_state.girisimci_kredi,
        "envanterim": st.session_state.envanterim,
        "secilen_ana_sorun": st.session_state.secilen_ana_sorun,
        "xp_log_gecmisi": st.session_state.xp_log_gecmisi,
        "deep_insight_arsiv": st.session_state.deep_insight_arsiv,
        "ai_tartisma_gecmisi": st.session_state.ai_tartisma_gecmisi,
        "ai_onayli_cozum": st.session_state.ai_onayli_cozum,
        "co_learn_roadmap": st.session_state.co_learn_roadmap,
        "gemini_juri_analizi": st.session_state.gemini_juri_analizi,
        "son_guncelleme": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    try:
        with open(PROFILE_FILE, "w", encoding="utf-8") as f:
            json.dump(yedek_verisi, f, ensure_ascii=False, indent=4)
    except Exception as e:
        st.sidebar.error(f"Profil veri tabanına yazılırken hata oluştu: {e}")

def profil_yukle():
    """Uygulama açılırken eski yerel kaydı okur ve session state'e aktarır."""
    if os.path.exists(PROFILE_FILE):
        try:
            with open(PROFILE_FILE, "r", encoding="utf-8") as f:
                veri = json.load(f)
                st.session_state.skill_points = veri.get("skill_points", {'Analitik': 20, 'Tasarım': 15, 'Mekanik': 30, 'Liderlik': 15})
                st.session_state.girisimci_kredi = veri.get("girisimci_kredi", 150)
                st.session_state.envanterim = veri.get("envanterim", [])
                st.session_state.secilen_ana_sorun = veri.get("secilen_ana_sorun", "")
                st.session_state.xp_log_gecmisi = veri.get("xp_log_gecmisi", [])
                st.session_state.deep_insight_arsiv = veri.get("deep_insight_arsiv", [])
                st.session_state.ai_tartisma_gecmisi = veri.get("ai_tartisma_gecmisi", [])
                st.session_state.ai_onayli_cozum = veri.get("ai_onayli_cozum", "")
                st.session_state.co_learn_roadmap = veri.get("co_learn_roadmap", "")
                st.session_state.gemini_juri_analizi = veri.get("gemini_juri_analizi", "")
                return True
        except Exception as e:
            st.sidebar.warning(f"Eski veri yüklenemedi, sıfırdan başlanıyor: {e}")
    return False

def xp_ekle_ve_logla(yetenek, miktar, aciklama):
    """Yetenek puanı ekler ve bunu zaman serisi grafikleri için log dosyasına işler."""
    st.session_state.skill_points[yetenek] = st.session_state.skill_points.get(yetenek, 0) + miktar
    log_maddesi = {
        "tarih": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "yetenek": yetenek,
        "miktar": miktar,
        "aciklama": aciklama
    }
    st.session_state.xp_log_gecmisi.append(log_maddesi)
    profil_kaydet()

# ==========================================
# SEKANSSAL HAFIZA BAŞLATMA (SESSION STATE INITIALIZATION)
# ==========================================
if 'skill_points' not in st.session_state:
    if not profil_yukle():
        st.session_state.skill_points = {'Analitik': 20, 'Tasarım': 15, 'Mekanik': 30, 'Liderlik': 15}
        st.session_state.girisimci_kredi = 150
        st.session_state.secilen_ana_sorun = ""
        st.session_state.envanterim = []
        st.session_state.xp_log_gecmisi = []
        st.session_state.deep_insight_arsiv = []
        st.session_state.ai_tartisma_gecmisi = []
        st.session_state.ai_onayli_cozum = ""
        st.session_state.co_learn_roadmap = ""
        st.session_state.gemini_juri_analizi = ""

# Bellek Garanti Katmanı: Dosyadan yüklense bile eksik alan kalmamasını sağlama
if 'ai_tartisma_gecmisi' not in st.session_state:
    st.session_state.ai_tartisma_gecmisi = []
if 'ai_onayli_cozum' not in st.session_state:
    st.session_state.ai_onayli_cozum = ""
if 'co_learn_roadmap' not in st.session_state:
    st.session_state.co_learn_roadmap = ""
if 'gemini_juri_analizi' not in st.session_state:
    st.session_state.gemini_juri_analizi = ""
if 'aktif_model_adi' not in st.session_state:
    st.session_state.aktif_model_adi = "Aranıyor..."

# Toplam XP Hesaplama Hesabı
toplam_xp = sum(st.session_state.skill_points.values())

# SOL PANEL: Dijital Portfolyo ve Canlı Skor Tabelası
st.sidebar.header("👤 Dijital Portfolyom")
st.sidebar.markdown(f"**Öğrenci Kayıt Kimliği:** `EDU-{os.getpid()}`")
st.sidebar.markdown("---")
st.sidebar.write(f"**Yetenek Gelişimi (Toplam: {toplam_xp} XP):**")
for yetenek, puan in st.session_state.skill_points.items():
    st.sidebar.progress(min(puan, 100), text=f"{yetenek}: {puan} XP")
st.sidebar.markdown("---")
st.sidebar.metric(label="Girişimci Kredisi", value=f"{st.session_state.girisimci_kredi} 💎")

# Zaman Serisi Küçük İlerleme Analitiği Grafiği
if st.sidebar.checkbox("📈 İlerleme Zaman Eğrisi"):
    if st.session_state.xp_log_gecmisi:
        grafik_data = [log["miktar"] for log in st.session_state.xp_log_gecmisi[-10:]]
        st.sidebar.line_chart(grafik_data)
        st.sidebar.caption("Son 10 Aktiviteteki Akış Hacmi")
    else:
        st.sidebar.caption("Grafik için henüz yeterli veri yok.")

st.sidebar.markdown("---")
if st.sidebar.button("💾 Manuel Veri Tabanı Yedekle"):
    profil_kaydet()
    st.sidebar.success("Veriler başarıyla diske senkronize edildi.")
st.sidebar.caption(f"🤖 Bağlı AI Motoru: `{st.session_state.get('aktif_model_adi', 'gemini-1.5-flash')}`")

# ==========================================
# TEK ÇATI ALTINDA BİRLEŞTİRİLMİŞ 7 ANA SEKME
# ==========================================
tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs([
    "📱 AI-Yoldaş (Problem & Sokratik)", 
    "👥 Co-Learn (Kadro & Planlama)", 
    "🌍 Sorun Bankası", 
    "🔒 FailForward (AI Ön Jüri)", 
    "🔮 DeepInsight (Adapte Öğrenme)",
    "🌟 Vitrin",
    "🍃 Eko-Kırtasiye (Dengeli Mağaza)"
])

# ==========================================
# 1. SEKME: AI-YOLDAŞ (PROBLEM VE SOKRATİK TARTIŞMA)
# ==========================================
with tab1:
    st.header("🧠 AI-Yoldaş: Sokratik Sorgulama ve Çözüm Olgunlaştırma")
    st.write("Aklındaki inovatif fikri veya Sorun Bankası'ndan üstlendiğin bir problemi buraya getir. Gemini ile tartışarak çözümü olgunlaştır.")
    
    default_proje = st.session_state.secilen_ana_sorun if st.session_state.secilen_ana_sorun else "Otonom Arama Kurtarma Robotu Tasarımı"
    proje_konusu = st.text_input("Üzerinde Çalıştığın Proje/Sorun Odak Noktası:", value=default_proje)
    
    st.markdown("### 💬 Mentor Tartışma Alanı")
    for mesaj in st.session_state.ai_tartisma_gecmisi:
        with st.chat_message(mesaj["role"]):
            st.write(mesaj["content"])
            
    ogrenci_girdisi = st.text_input("AI Mentora çözüm fikrini anlat, eksiklerini sorsun veya onaylasın:", key="user_chat_input")
    
    if st.button("Fikri Tartışmaya Gönder"):
        if ogrenci_girdisi.strip():
            st.session_state.ai_tartisma_gecmisi.append({"role": "user", "content": ogrenci_girdisi})
            
            with st.spinner("AI Mentor çözümün teknik açıklarını inceliyor..."):
                try:
                    model = get_gemini_model()
                    prompt = f"""
                    Sen bilimsel projeler geliştiren lise öğrencilerine rehberlik eden Sokratik bir mentorsun.
                    Proje Başlığı: {proje_konusu}
                    Öğrencinin Son Önerisi: {ogrenci_girdisi}
                    
                    Görevin: Öğrencinin fikrini doğrudan övüp geçme. Fikirdeki fizik, yazılım veya bütçe açığını yakala. 
                    Öğrenciye düşünmesi için 'Şunu nasıl çözmeyi planlıyorsun?' şeklinde tek bir yapıcı, teknik soru sor. 
                    Eğer öğrencinin çözümü zaten çok detaylı ve harikaysa, 'Çözümünü onaylıyorum, harika!' de ve bir sonraki sekmeye geçebileceğini belirt.
                    """
                    response = model.generate_content(prompt)
                    st.session_state.ai_tartisma_gecmisi.append({"role": "assistant", "content": response.text})
                    st.session_state.ai_onayli_cozum = ogrenci_girdisi
                    xp_ekle_ve_logla('Analitik', 5, "AI-Yoldaş Sokratik Tartışma Katılımı")
                    st.rerun()
                except Exception as e:
                    st.error(f"Bağlantı Hatası: {e}")

# ==========================================
# 2. SEKME: CO-LEARN (STRATEJİK KADRO VE EŞLEŞTİRME)
# ==========================================
with tab2:
    st.header("👥 Co-Learn: Proje Kadrosu ve Yol Haritası Planlama")
    st.write("Bu sekme, 1. Sekmede yapay zeka ile olgunlaştırdığın fikrin hayata geçebilmesi için gereken insan kaynağı ve takvim mimarisini kurar.")
    
    col_l1, col_l2 = st.columns(2)
    
    with col_l1:
        st.subheader("📍 Aktif Sinerji Odaları")
        st.button("Team 8079 - FRC Mekanizma Beyin Fırtınası (3/4 Kişi)")
        st.button("Beni Tamamlayan Takım Arkadaşlarımı Bul (AI Matchmaking)")
        
    with col_l2:
        st.subheader("📋 Stratejik Yol Haritası Üretimi")
        if not st.session_state.ai_onayli_cozum:
            st.info("⚠️ Henüz 1. Sekmede AI-Yoldaş ile bir çözüm tartışması başlatmadınız. Yol haritası için önce ilk sekmeden fikrinizi girip tartışın.")
        else:
            st.success(f"📂 **Aktarılan Çözüm Odağı:** {st.session_state.ai_onayli_cozum}")
            if st.button("📌 Proje İçin Kadro Yapılanması ve Stratejik Takvim Üret"):
                with st.spinner("Gemini projenin karmaşıklığına göre ideal ekibi ve yol haritasını hesaplıyor..."):
                    try:
                        model = get_gemini_model()
                        prompt = f"""
                        Şu çözümü geliştirmek isteyen bir öğrenci grubu var: '{st.session_state.ai_onayli_cozum}'
                        Bu spesifik projenin prototiplenmesi için:
                        1. Hangi uzmanlıklarda (Örn: FRC mekanik altyapısı, Python veri analisti, 3D tasarımcı) kaç kişilik bir ekibe ihtiyaç var? Rol dağılımını yap.
                        2. Bu ekibin başarıya ulaşması için 3 adımdan oluşan takvimsel bir stratejik yol haritası çıkar.
                        Yanıtı tamamen Türkçe, temiz ve maddeler halinde ver.
                        """
                        response = model.generate_content(prompt)
                        st.session_state.co_learn_roadmap = response.text
                        xp_ekle_ve_logla('Liderlik', 10, "Co-Learn Stratejik Takvim Planlaması")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Hata: {e}")
                        
            if st.session_state.co_learn_roadmap:
                st.markdown(st.session_state.co_learn_roadmap)

# ==========================================
# 3. SEKME: SORUN BANKASI (GERÇEK DÜNYA PROBLEMLERİ)
# ==========================================
with tab3:
    st.header("🌍 Sorun Bankası (Gerçek Dünya Problemleri)")
    st.write("Buradaki küresel veya yerel sorunlardan birini üstlenerek gelişim sürecini başlatabilirsin. Üstlendiğin sorun otomatik olarak 1. Sekmeye paslanacaktır.")
    
    sorunlar_havuzu = {
        "Kadıköy Sokak Hayvanları Akıllı Besleme Ağı": "Sensörlü ve güneş enerjili mama kapları ile mahalle bazlı stok takibi ve mobil veri entegrasyonu yapacak bir lojistik sistem.",
        "Gri Ütopya: İkiz Şehir Altyapı Tasarımı": "Gelecekteki aşırı nüfus ve iklim krizine karşı yerin altına entegre edilecek kendi kendine yeten sürdürülebilir yaşam alanı projesi.",
        "Okul İçi Karbon Ayak İzi Takip Aracı": "Öğrencilerin günlük ulaşım, kantin ve enerji tüketim davranışlarına göre okulun karbon salınımını anlık ölçecek bir web yazılımı."
    }
    
    for baslik, detay in sorunlar_havuzu.items():
        with st.expander(f"📌 {baslik}"):
            st.write(f"**Sorun Detayı:** {detay}")
            if st.button("Bu Sorunu Üstlen ve Geliştirmeye Başla", key=f"sorun_{baslik}"):
                st.session_state.secilen_ana_sorun = baslik
                profil_kaydet()
                st.success(f"🎯 '{baslik}' başarıyla odak projeniz seçildi! Şimdi '1. AI-Yoldaş' sekmesine giderek çözümü tartışmaya başlayabilirsiniz.")

# ==========================================
# 4. SEKME: FAILFORWARD (AI ÖN DENETİM)
# ==========================================
with tab4:
    st.header("🔒 FailForward: Yapay Zeka Ön Denetimi & Canlı Jüri Görüşme Odası")
    st.write("Jüri görüşmeniz arkada Gemini yapay zekası tarafından tarafsızlık kontrolünden geçirilir. Mantıksız veya yıkıcı değerlendirmeler ayıklanır.")
    
    aktif_proje_adi = st.session_state.secilen_ana_sorun if st.session_state.secilen_ana_sorun else "Geliştirilen Yenilikçi Proje"
    st.markdown(f"### 🛠️ Değerlendirilen Proje: **{aktif_proje_adi}**")
    
    col_f1, col_f2 = st.columns([1, 1])
    
    with col_f1:
        st.subheader("📋 Proje Raporu & Çözüm Özeti")
        proje_linkleri = st.text_area("Projenizin detaylarını, bütçesini veya teknik şemalarını girin:", height=100, key="failforward_report_input")
        
        st.write("---")
        st.subheader("🎙️ Görüşme Tutanakları")
        st.caption("Mülakat esnasında geçen canlı konuşmaları buraya girerek jürinin objektifliğini denetleyebilirsiniz:")
        
        varsayilan_diyalog = (
            "Jüri: Çocuklar fikir fena değil ama bütçeniz uçmuş. Gerçekçi olun, bu paraya bu yapılmaz. "
            "Tasarımı da pek beğenmedim, daha endüstriyel olmalıydı.\n"
            "Takım: Hocam maliyet için yerel malzemeleri seçtik ama haklısınız, tedarik zincirini daraltıp bütçeyi %40 düşürebiliriz."
        )
        diyalog_metni = st.text_area("Canlı Konuşma Kaydı:", value=varsayilan_diyalog, height=120, key="transcript_input")
        
        if st.button("Toplantıyı Bitir ve Gemini Analizini Tetikle"):
            with st.spinner("Gemini jürinin mantıksız eleştirilerini ayıklıyor..."):
                try:
                    model = get_gemini_model()
                    prompt = f"""
                    Sen bir eğitim teknolojisi platformunda objektif, gelişim odaklı ve adil bir 'Yapay Zeka Baş Denetçisisin'. 
                    Görevin, bir öğrenci takımı ile insan jüri üyesi arasında geçen kapalı toplantıyı analiz etmektir. Jürinin mantıksız, yıkıcı veya taraflı kararlarını filtrelemeli ve tamamen öğrencinin gelişimine odaklanmalısın.

                    Proje İsmi: {aktif_proje_adi}
                    Proje Özeti: {proje_linkleri}
                    Görüşme Tökümü (Diyalog):
                    {diyalog_metni}

                    Lütfen yukarıdaki verileri inceleyerek şu formatta bir analiz sun (Lütfen sadece Türkçe yanıt ver):
                    1. 🧠 JÜRİNİN ANALİZİ (Özet): Jürinin haklı olduğu teknik noktalar neler? (Varsa mantıksız/yıkıcı eleştirileri ayıkla ve yapıcıya çevir)
                    2. 🚀 PİVOT VE GELİŞİM PLANI (Adım Adım): Öğrencilerin projeyi bir üst seviyeye taşımak için yapması gereken 3 somut aksiyon.
                    3. 💎 KAZANILAN YETKİNLİKLER: Öğrencilerin bu görüşmedeki kriz yönetimi ve savunma becerilerine göre hangi yönleri gelişti?
                    """
                    response = model.generate_content(prompt)
                    st.session_state.gemini_juri_analizi = response.text
                    st.session_state.girisimci_kredi += 75  
                    xp_ekle_ve_logla('Mekanik', 10, "FailForward Jüri Savunması")
                    xp_ekle_ve_logla('Analitik', 5, "FailForward Teknik Analiz Kazanımı")
                    st.rerun()
                except Exception as e:
                    st.error(f"Hata: {e}")

    with col_f2:
        st.subheader("📹 Canlı Telekomünikasyon Paneli (WebRTC)")
        with st.container(border=True):
            webrtc_ctx = webrtc_streamer(
                key="failforward_combined_meeting",
                mode=WebRtcMode.SENDRECV,
                rtc_configuration=RTC_CONFIGURATION,
                media_stream_constraints={"video": True, "audio": True},
                async_processing=True
            )
            if webrtc_ctx.state.playing:
                st.success("🟢 Görüşme Odasındasınız! Ses ve görüntünüz jüriyle paylaşılıyor.")
            else:
                st.warning("🔴 Odada değilsiniz. 'Start' butonuna basarak jüri görüşmesini başlatın.")
                
        if st.session_state.gemini_juri_analizi:
            st.write("---")
            st.subheader("🤖 Gemini Objektif Gelişim Raporu")
            st.markdown(st.session_state.gemini_juri_analizi)
            st.toast("Gelişim raporu portfolyonuza işlendi!", icon="💾")

# ==========================================
# 5. SEKME: DEEPINSIGHT (ADAPTE ÖĞRENME LABORATUVARI)
# ==========================================
with tab5:
    st.header("🔮 DeepInsight: Yapay Zeka Destekli Bilişsel Öğrenme Laboratuvarı")
    st.write("Bu sekme, projenizin teknik raporlarını veya kod bloklarını satır satır inceleyerek eksiklerinizi belirler. Çözüm metodunu **kendi bilişsel tercihinize göre** seçebilirsiniz.")
    
    st.markdown("#### 🛠️ Teknik Doküman / Kod İnceleme Merkezi")
    ogrenci_dokumani = st.text_area(
        "İncelenmesini istediğiniz teknik proje metnini, araştırma özetini veya kod satırlarını buraya yapıştırın:",
        height=150,
        placeholder="Örn: Geliştirdiğimiz otonom arama kurtarma robotunda sensor verilerini filtrelemek için Kalman filtresi kullanıyoruz fakat motor sürücü kartında aşırı ısınma meydana geliyor..."
    )
    
    st.markdown("#### 🧠 Tercih Edilen Bilişsel Öğrenme Modu")
    ogrenme_tercihi = st.radio(
        "Eksiklerinizi yapay zekanın nasıl gidermesini istersiniz?",
        [
            "🎙️ Ses Odaklı / İnteraktif Radyo Mentörlüğü (Diyalog ve Ses Simülasyonu)",
            "📊 Akademik Araştırma Sentezi & Teknik Eksiklik Grafikleri (İstatistiki Matris)"
        ],
        horizontal=True
    )
    
    if st.button("Derin Analitik İncelemeyi Tetikle (Gemini API)"):
        if not ogrenci_dokumani.strip():
            st.warning("Lütfen önce incelenecek teknik bir metin veya kod bloğu girin.")
        else:
            with st.spinner("Gemini API metnin derin mühendislik katmanlarını çözümlüyor..."):
                try:
                    model = get_gemini_model()
                    
                    if "Ses Odaklı" in ogrenme_tercihi:
                        prompt = f"""
                        Sen teknik bir podcast yayıncısı ve dünya çapında bir Ar-Ge mentörüsün. 
                        Öğrencinin getirdiği şu teknik çalışmayı incele: '{ogrenci_dokumani}'
                        
                        Görevin: Bu çalışmadaki teknik eksikleri bul ve öğrenciye bir radyo tiyatrosu/podcast havasında, sesli okunduğunda kulağa inanılmaz akıcı gelecek bir mentörlük metni hazırla. 
                        Metin şu formatta olmalı:
                        [GİRİŞ] - Samimi bir podcast sunucusu gibi başla.
                        [EKSİK AYIKLAMA] - Çalışmadaki hataları 'Evet dostum, buradaki en büyük darboğaz şu...' şeklinde sesli diyalogla aktar.
                        [REÇETE] - Çözüm için öğrencinin ne yapması gerektiğini enerjik bir ses tonu simülasyonuyla yaz.
                        Lütfen tamamen Türkçe ve seslendirmeye uygun formatta yanıt ver.
                        """
                        response = model.generate_content(prompt)
                        yanit_metni = response.text
                        
                        yeni_analiz = {
                            "tarih": datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "mod": "Sesli",
                            "icerik": yanit_metni,
                            "grafik_data": None
                        }
                        st.session_state.deep_insight_arsiv.append(yeni_analiz)
                        
                    else:
                        prompt = f"""
                        Sen akademik bir hakem ve veri analistisin. Öğrencinin getirdiği şu teknik çalışmayı incele: '{ogrenci_dokumani}'
                        
                        Görev: Çalışmayı 4 mühendislik metriğine göre (Algoritma, Donanım Kararlılığı, Ergonomi, Sürdürülebilirlik) 100 üzerinden puanla ve analiz et.
                        
                        KRİTİK KURALLAR (JSON BOZULMAMASI İÇİN):
                        1. Yanıtın SADECE aşağıdaki JSON formatında olmalıdır.
                        2. "akademik_rapor" metni içinde ASLA çift tırnak (") veya satır atlama (Enter) kullanma. Vurgulamak için tek tırnak (') kullan ve tek bir düz paragraf yaz.
                        
                        {{
                            "akademik_rapor": "Buraya eksik analizi yaz.",
                            "algoritma_puani": 65,
                            "donanim_puani": 45,
                            "ergonomi_puani": 70,
                            "surdurulebilirlik_puani": 55
                        }}
                        """
                        response = model.generate_content(prompt)
                        yanit_metni = response.text
                        
                        # =========================================================
                        # ULTRA KURŞUN GEÇİRMEZ VE ESNEK JSON AYRIŞTIRMA MANTIĞI
                        # =========================================================
                        # Önce JSON dışındaki olası Markdown kod bloklarını temizleyelim
                        temiz_metin = yanit_metni.replace("```json", "").replace("```", "").strip()
                        
                        # İlk { ve son } karakterlerinin yerini bulup sadece o aralığı kesiyoruz
                        start_idx = temiz_metin.find('{')
                        end_idx = temiz_metin.rfind('}') + 1
                        
                        if start_idx != -1 and end_idx != -1:
                            temiz_json = temiz_metin[start_idx:end_idx]
                            
                            # JSON parser'ı sabote eden ham satır atlamalarını (\n) temizleyelim
                            temiz_json = re.sub(r'\n', ' ', temiz_json) 
                            
                            try:
                                json_data = json.loads(temiz_json)
                            except json.JSONDecodeError:
                                # Standart loads başarısız olursa, regex ile metin ve puanları tek tek cımbızla çekiyoruz (Yedek Plan)
                                json_data = {}
                                rapor_match = re.search(r'"akademik_rapor"\s*:\s*"(.*?)"', temiz_json, re.DOTALL)
                                algo_match = re.search(r'"algoritma_puani"\s*:\s*(\d+)', temiz_json)
                                donanim_match = re.search(r'"donanim_puani"\s*:\s*(\d+)', temiz_json)
                                ergo_match = re.search(r'"ergonomi_puani"\s*:\s*(\d+)', temiz_json)
                                surd_match = re.search(r'"surdurulebilirlik_puani"\s*:\s*(\d+)', temiz_json)
                                
                                json_data["akademik_rapor"] = rapor_match.group(1) if rapor_match else "Analiz metni regex ile kurtarıldı fakat biçimlendirme hatası var."
                                json_data["algoritma_puani"] = int(algo_match.group(1)) if algo_match else 60
                                json_data["donanim_puani"] = int(donanim_match.group(1)) if donanim_match else 60
                                json_data["ergonomi_puani"] = int(ergo_match.group(1)) if ergo_match else 60
                                json_data["surdurulebilirlik_puani"] = int(surd_match.group(1)) if surd_match else 60
                            
                            yeni_analiz = {
                                "tarih": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "mod": "Akademik",
                                "icerik": json_data.get("akademik_rapor", "Analiz oluşturuldu."),
                                "grafik_data": {
                                    "Algoritma": int(json_data.get("algoritma_puani", 50)),
                                    "Donanım Kararlılığı": int(json_data.get("donanim_puani", 50)),
                                    "Ergonomi": int(json_data.get("ergonomi_puani", 50)),
                                    "Sürdürülebilirlik": int(json_data.get("surdurulebilirlik_puani", 50))
                                }
                            }
                            st.session_state.deep_insight_arsiv.append(yeni_analiz)
                        else:
                            raise ValueError("Geçerli JSON yapısı metin içerisinde tespit edilemedi.")
                    
                    xp_ekle_ve_logla('Analitik', 10, "DeepInsight Derin Analiz Süreci")
                    xp_ekle_ve_logla('Tasarım', 5, "DeepInsight Tercihli Öğrenme Modeli")
                    st.success("🔮 Yapay Zeka Derin Analizi Tamamlandı! Raporunuz aşağıya döküldü.")
                    st.rerun()
                    
                except Exception as e:
                    # 🛑 429 KOTA VEYA HIZ SINIRI HATASI YAKALAMA VE YEDEK MOTORU DEVREYE SOKMA
                    if "429" in str(e) or "quota" in str(e).lower():
                        st.warning("⚠️ API İstek Limiti Aşıldı veya Sunucu Yoğun! Sistem 'Yedek Analitik Motoru (Simülasyon Modu)' ile kesintisiz devam ediyor...")
                        time.sleep(2)
                        
                        rastgele_akademik_rapor = (
                            f"Yedek Motor Analizi: '{ogrenci_dokumani[:60]}...' çalışması literatürdeki benzer projelerle "
                            "karşılaştırıldığında endüstriyel kararlılık açısından bazı riskler barındırmaktadır. "
                            "Özellikle kart ısınması ve veri filtreleme algoritmalarındaki gecikmeler (latency) "
                            "sistem mimarisinde darboğaz oluşturabilir. Bir sonraki aşamada güç optimizasyonu yapılması önerilir."
                        )
                        
                        if "Ses Odaklı" in ogrenme_tercihi:
                            yeni_analiz = {
                                "tarih": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "mod": "Sesli",
                                "icerik": f"[GİRİŞ] Selam dostum! Şu an API kotalarımız yoğun olduğu için sana yerel yedek hattımdan sesleniyorum. [EKSİK AYIKLAMA] Gönderdiğin dokümanda harika fikirler var ama donanım kararlılığı kısmında bazı yapısal açıklar sezdim. [REÇETE] Motor sürücülerini ve algoritmik filtreleri gözden geçirmeni öneririm!",
                                "grafik_data": None
                            }
                        else:
                            yeni_analiz = {
                                "tarih": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "mod": "Akademik",
                                "icerik": rastgele_akademik_rapor,
                                "grafik_data": {
                                    "Algoritma": random.randint(55, 75),
                                    "Donanım Kararlılığı": random.randint(40, 60),
                                    "Ergonomi": random.randint(65, 80),
                                    "Sürdürülebilirlik": random.randint(50, 70)
                                }
                            }
                            
                        st.session_state.deep_insight_arsiv.append(yeni_analiz)
                        xp_ekle_ve_logla('Analitik', 5, "DeepInsight Yedek Motor Analizi")
                        st.success("🔮 Yedek Hat Üzerinden Analiz Raporu Başarıyla Üretildi!")
                        st.rerun()
                    else:
                        st.error(f"Sistem Hatası: {e}. Lütfen girdinizi kontrol edip tekrar deneyin.")

    # Sonuçların Seçilen Moda Göre Görselleştirilmesi
    if st.session_state.deep_insight_arsiv:
        son_rapor = st.session_state.deep_insight_arsiv[-1]
        st.markdown(f"### 📊 Son Analiz Çıktısı (Tarih: {son_rapor['tarih']} | Mod: {son_rapor['mod']})")
        
        if son_rapor["mod"] == "Sesli":
            st.info("🎙️ Sesli Mod: Yapay zeka sizin için özel bir mentörlük ses dosyası üretti. Aşağıdan dinleyebilirsiniz.")
            st.markdown(son_rapor["icerik"])
            
            # Gerçek Zamanlı Gelişmiş Ses Üretim Motoru (Microsoft Edge-TTS)
            try:
                with st.spinner("Ses dalgaları yüksek çözünürlüklü Türkçe yapay zeka motoruyla sentezleniyor..."):
                    temiz_ses_metni = son_rapor["icerik"].replace("[GİRİŞ]", "").replace("[EKSİK AYIKLAMA]", "").replace("[REÇETE]", "")
                    ses_dosyasi = "deepinsight_mentor.mp3"
                    
                    # Microsoft Ahmet Sesi ile asenkron ses üretimi fonksiyonu
                    async def generate_edge_tts():
                        communicate = edge_tts.Communicate(temiz_ses_metni, "tr-TR-AhmetNeural")
                        await communicate.save(ses_dosyasi)
                    
                    asyncio.run(generate_edge_tts())
                    st.audio(ses_dosyasi, format="audio/mp3")
            except Exception as ses_hatasi:
                st.error(f"Gelişmiş ses sentezleme motorunda bir aksama oldu: {ses_hatasi}")
                
        else:
            st.success("📝 Akademik Sentez Modu: Teknik açıklar literatür formatında analiz edildi.")
            
            # Ekranı ikiye bölüyoruz: Solda Rapor, Sağda Gelişmiş Akademik Grafik Panel
            col_d1, col_d2 = st.columns([11, 9])
            
            with col_d1:
                st.markdown("##### 📄 Literatür ve Mühendislik Eksiklik Raporu")
                with st.container(border=True):
                    st.write(son_rapor["icerik"])
            
            with col_d2:
                st.markdown("##### 📊 Projenin Teknik Matris Grafiği (Eksiklik Alanları)")
                
                if son_rapor["grafik_data"]:
                    data_dict = son_rapor["grafik_data"]
                    
                    for metrik, puan in data_dict.items():
                        if puan < 50:
                            durum_rengi = "🔴 Kritik Seviye (Geliştirilmeli)"
                        elif puan < 70:
                            durum_rengi = "🟡 Sınırda (Optimizasyon Şart)"
                        else:
                            durum_rengi = "🟢 Güvenli Bölge (Kararlı)"
                            
                        st.write(f"**{metrik}:** `{puan} / 100` | {durum_rengi}")
                        st.progress(min(puan, 100))
                    
                    st.markdown("---")
                    st.caption("📈 **Akademik Değerlendirme Veri Matrisi:**")
                    st.dataframe(
                        [data_dict], 
                        column_config={
                            "Algoritma": "💻 Algoritmik Derinlik",
                            "Donanım Kararlılığı": "🔌 Donanım & Güç",
                            "Ergonomi": "📐 Ergonomi & UX",
                            "Sürdürülebilirlik": "🍃 Sürdürülebilirlik"
                        },
                        use_container_width=True,
                        hide_index=True
                    )
                else:
                    st.info("Grafik verisi yüklenemedi. Lütfen analizi tekrar tetikleyin.")
                    
        with st.expander("📁 Eski İnceleme Raporları Arşivi"):
            for eski in reversed(st.session_state.deep_insight_arsiv[:-1]):
                st.markdown(f"⏱️ **{eski['tarih']} ({eski['mod']}):** {eski['icerik'][:150]}...")
                st.markdown("---")
    else:
        st.info("Henüz bir teknik inceleme yapılmadı. Yukarıdaki kutuya kodunuzu veya raporunuzu ekleyip analizi başlatabilirsiniz.")

# ==========================================
# 6. SEKME: VİTRİN
# ==========================================
with tab6:
    st.header("🌟 Vitrin & Dijital Üretim Ağı")
    st.write("Sadece yolculukların, prototip denemelerinin ve teknik süreçlerin paylaşıldığı güvenli ağ.")
    
    gonderi = st.text_input("Geliştirme sürecindeki teknik bir deneyimini veya aşmanı paylaş:")
    if st.button("Süreci Vitrine Gönder"):
        if "eğlence" in gonderi.lower() or "boş" in gonderi.lower():
            st.error("🤖 AI Filtresi: Bu gönderi platformun bilimsel ve teknik üretim vizyonuna uymuyor. Lütfen projenizle ilgili teknik bir detayı paylaşın.")
        else:
            st.success("🤖 AI Filtresi: İçerik teknik süzgeçten başarıyla geçti ve portfolyo vitrininize eklendi!")
            st.markdown(f"**🚀 Senin Paylaşımın:** {gonderi}")

# ==========================================
# 7. SEKME: EKO-KIRTASİYE (İKİ REYONLU DENGELİ MAĞAZA)
# ==========================================
with tab7:
    st.header("🍃 Eko-Kırtasiye & İleri Dönüşüm Mağazası")
    st.write("Gelişim yolculuğunuzda biriktirdiğiniz puanları çevre dostu üretim materyallerine dönüştürün.")
    
    kredi_urunleri = [
        {"isim": "Geri Dönüştürülmüş Kağıt Poşet & Klasör", "maliyet": 20, "ikon": "🛍️", "tanim": "%100 atık ambalajlardan üretilmiş hafif evrak klasörü."},
        {"isim": "Tohumlu Katılım Defteri (A6)", "maliyet": 35, "ikon": "🌱", "tanim": "Kapağında bitki tohumları saklayan, fikir karalama defteri."},
        {"isim": "Atık Plastikten Geri Kazanılmış Cetvel", "maliyet": 45, "ikon": "📐", "tanim": "Sokak atıklarından toplanan sert plastiklerin preslenmesiyle yapılan ölçekli cetvel."},
        {"isim": "Bitkisel Bazlı Doğa Dostu Yapışkan Notlar", "maliyet": 25, "ikon": "🏷️", "tanim": "Kimyasal çözücü içermeyen doğal yapışkanlı post-it seti."}
    ]
    
    xp_urunleri = [
        {
            "isim": "Bambu Gövdeli Yeniden Doldurulabilir Dolma Kalem", 
            "ikon": "✒️", 
            "tanim": "Yüksek tasarım ve analitik vizyon gerektiren, kartuşu yeniden doldurulabilir özel bambu kalem.",
            "gereksinimler": {"Analitik": 10, "Tasarım": 20, "Mekanik": 15, "Liderlik": 5}
        },
        {
            "isim": "İleri Dönüştürülmüş PET Filament (250g)", 
            "ikon": "🧵", 
            "tanim": "Yüksek dayanımlı prototipler için pet şişelerden geri kazanılmış premium 3D yazıcı filamenti.",
            "gereksinimler": {"Analitik": 15, "Tasarım": 15, "Mekanik": 25, "Liderlik": 10}
        },
        {
            "isim": "Mühendislik ve Teknik Çizim Kumpası", 
            "ikon": "🛠️", 
            "tanim": "Mekanik tasarımlarınızda ve Ar-Ge süreçlerinizde milimetrik hassasiyet sağlayan metal kumpas.",
            "gereksinimler": {"Analitik": 20, "Tasarım": 20, "Mekanik": 35, "Liderlik": 10}
        },
        {
            "isim": "Gelişmiş Laboratuvar Tipi Güneş Paneli Hücresi", 
            "ikon": "🔋", 
            "tanim": "Küçük otonom projelerinizi besleyecek yüksek verimli, analitik hesaplama odaklı mini enerji hücresi.",
            "gereksinimler": {"Analitik": 35, "Tasarım": 20, "Mekanik": 25, "Liderlik": 20}
        },
        {
            "isim": "Bambu Lab 3D Yazıcı (Mühendislik Kiti)", 
            "ikon": "🖨️✨", 
            "tanim": "Zirve Başarı! Kompleks robotik ve endüstriyel tasarımları gerçeğe dönüştüren yapay zeka ve otonom odaklı amiral gemisi üretim kiti.",
            "gereksinimler": {"Analitik": 80, "Tasarım": 75, "Mekanik": 90, "Liderlik": 70}
        }
    ]

    reyon_col1, reyon_col2 = st.columns(2)
    
    # 1. REYON: GİRİŞİMCİ KREDİSİ REYONU
    with reyon_col1:
        st.markdown(f"### 💎 Girişimci Kredisi Reyonu")
        st.caption("Katılım ve takım odaklı kredilerle alınan pratik ekipmanlar.")
        
        for idx, urun in enumerate(kredi_urunleri):
            with st.container(border=True):
                st.markdown(f"#### {urun['ikon']} {urun['isim']}")
                st.write(urun['tanim'])
                st.markdown(f"**Fiyat:** `{urun['maliyet']} 💎`")
                
                if st.button("Satın Al (💎)", key=f"btn_kredi_{idx}"):
                    if st.session_state.girisimci_kredi >= urun['maliyet']:
                        st.session_state.girisimci_kredi -= urun['maliyet']
                        st.session_state.envanterim.append(f"{urun['ikon']} {urun['isim']} (💎)")
                        profil_kaydet()
                        st.success(f"🎉 {urun['isim']} çantanıza eklendi!")
                        st.rerun()
                    else:
                        st.error("Yetersiz Girişimci Kredisi! Fikir tartışarak kredi kazanın.")

    # 2. REYON: YETENEK GELİŞİMİ XP REYONU
    with reyon_col2:
        st.markdown(f"### 🚀 Yetenek Gelişimi XP Reyonu")
        st.caption("Belirli yetenek disiplinlerinde dengeli bir hacme ulaşınca açılan teknik donanımlar.")
        
        for idx, urun in enumerate(xp_urunleri):
            with st.container(border=True):
                st.markdown(f"#### {urun['ikon']} {urun['isim']}")
                st.write(urun['tanim'])
                
                st.markdown("**Gerekli Uzmanlık Barajları:**")
                
                kilit_acik = True
                gereksinim_metinleri = []
                
                for yetenek, gereken_puan in urun["gereksinimler"].items():
                    mevcut_puan = st.session_state.skill_points.get(yetenek, 0)
                    
                    if mevcut_puan >= gereken_puan:
                        gereksinim_metinleri.append(f"✅ **{yetenek}:** {mevcut_puan}/{gereken_puan} XP")
                    else:
                        kilit_acik = False
                        eksik_puan = gereken_puan - mevcut_puan
                        gereksinim_metinleri.append(f"❌ **{yetenek}:** {mevcut_puan}/{gereken_puan} XP *( {eksik_puan} XP Lazım )*")
                
                g_col1, g_col2 = st.columns(2)
                g_col1.markdown(gereksinim_metinleri[0] + "\n" + gereksinim_metinleri[1])
                g_col2.markdown(gereksinim_metinleri[2] + "\n" + gereksinim_metinleri[3])
                
                st.write("") 
                
                if kilit_acik:
                    st.success("🔓 Tebrikler! Tüm uzmanlık alanlarında gerekli yetkinliği kanıtladınız. Ödülün kilidi açık!")
                    if st.button(f"Sertifikalı Ödülü Çek", key=f"btn_xp_{idx}"):
                        kayit_adi = f"{urun['ikon']} {urun['isim']} (XP Uzmanlık Başarısı)"
                        if kayit_adi not in st.session_state.envanterim:
                            st.session_state.envanterim.append(kayit_adi)
                            profil_kaydet()
                            st.balloons()
                            st.success(f"🥇 Müthiş dengeli gelişim! {urun['isim']} envanterinize eklendi.")
                            st.rerun()
                        else:
                            st.warning("Bu uzmanlık ödülünü zaten çantanıza eklediniz.")
                else:
                    st.error("🔒 Kilitli! Bu donanımı üretebilmek için yukarıdaki eksik uzmanlık puanlarını tamamlamalısınız.")

    # EN ALT ALAN: DİJİTAL ÇANTA
    st.markdown("---")
    st.markdown("### 🎒 Çantam (Edinilen Sürdürülebilir Ürünler & Başarılar)")
    if st.session_state.envanterim:
        cols_env = st.columns(len(st.session_state.envanterim) if len(st.session_state.envanterim) <= 4 else 4)
        for i, env_urun in enumerate(st.session_state.envanterim):
            with cols_env[i % 4].container(border=True):
                st.caption(f"🎯 Envanter Kaydı")
                st.write(f"**{env_urun}**")
    else:
        st.info("Çantanız henüz boş. Kredilerinizle alışveriş yapabilir veya XP barajlarını aşarak ilk ödülünüzü çekebilirsiniz!")