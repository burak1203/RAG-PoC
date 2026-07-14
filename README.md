# İhale Şartname Asistanı (PoC)

Kamu ihalelerindeki (EKAP) taranmış teknik şartname PDF'lerinden, teklif hazırlama sürecini
hızlandıran soru-cevap asistanı. Her cevap madde numarası ve sayfa ile kaynaklanır;
sistem bulamadığında uydurmaz, "bulunamadı" der.

## Ne yapar

- Taranmış (metin katmanı olmayan) PDF'i vision modeliyle yapısal Markdown'a çevirir
- Madde numaralarına göre hiyerarşik parçalara (chunk) ayırır — citation buradan doğar
- Alım listesini (ne, kaç adet) tablodan çıkarıp SQL'e yazar
- Teknik gereksinimleri vektör veritabanına yazar, kalem ID'siyle etiketler
- Soru geldiğinde: SQL'den adet + vektörden özellik, tek cevapta, kaynağıyla

## Mimari

Hibrit RAG: yapısal veri SQLite'ta, yapısal olmayan veri Chroma'da, ikisi ortak kalem
ID'siyle (slug) birleşir. Cevap şablonludur — LLM serbest metin yazmaz, yalnızca
yönlendirir ve eşleştirir.

| Modül | Görevi |
|---|---|
| `extract.py` | PDF → Markdown (vision OCR, sayfa başına disk cache) |
| `splitter.py` | Markdown → madde ağacı ve chunk'lar (seviye, madde numarasından okunur) |
| `bom.py` | Alım listesi çıkarımı: cetvel dosyası > şartname içi tablo > LLM fallback |
| `linking.py` | Kalem ↔ şartname bölümü eşleştirmesi (deterministik + ID-kısıtlı LLM hakem) |
| `sql_store.py` | SQLite: kalemler, adetler, spec_available |
| `vector_store.py` | Chroma: chunk embedding'leri, metadata ön-filtresi |
| `pipeline.py` | CLI orkestratör + soru-cevap mantığı (router, fallback, eşik) |
| `app.py` | Streamlit demo arayüzü |
| `test_gold.py` | Vision kalite testi (fikstüre karşı madde numarası ve tablo doğrulaması) |

## Tasarım ilkeleri

- **Alan bilgisi koda gömülmez.** Ontoloji her dokümanın kendi alım listesinden öğrenilir.
  Mal alımı ve bakım/hizmet ihalesinde sıfır kod değişikliğiyle çalışır.
- **Bölme yapıdan yapılır**, karakter sayısından değil — madde numarası hiyerarşisi esas alınır.
- **Deterministik önce.** LLM ancak deterministik yol tükenince, ID-kısıtlı JSON ile ve
  tek toplu çağrıyla devreye girer; listede olmayan ID üretirse filtrelenir.
- **Sessiz hata yok.** Her fallback loglanır; ingest sonunda yetim raporu üretilir.
- **Cache zorunlu.** Aynı sayfa iki kez vision'a gönderilmez.

## Kurulum

Gereksinim: Python 3.10, poppler-utils (`pdftoppm`, `pdfinfo`, `pdffonts`).

```bash
pip install -r requirements.txt
cp .env.example .env    # kendi API anahtarınızı girin
```

Docker ile:

```bash
docker build -t ihale-poc .
docker run -p 8501:8501 --env-file .env -v "${PWD}/data:/app/data" ihale-poc
```

## Kullanım

```bash
# 1) PDF → Markdown (vision; sayfa başına cache'lenir)
python pipeline.py extract --pdf data/pdf_data/sartname.pdf --out data/md/sartname.md

# 2) Ingest: chunk + BOM + linking + embedding
python pipeline.py ingest --ikn 2026/12345 --md data/md/sartname.md

# 3) Soru-cevap (CLI)
python pipeline.py ask --ikn 2026/12345 --q "Tip-8 kameranın IR mesafesi nedir?"

# veya arayüz
streamlit run app.py
```

`--dry-run` embedding adımını atlar (yapı testi için, API harcamaz).

## Bilinen sınırlar

- Kısaltmalar (ör. "KGK") router tarafından çözülemez — kalem adı tam yazılmalı.
  Çözüm yolu: anlamsal router (kalem adlarının embedding'i ile eşleştirme).
- "Bu ihalede ne var" tipi keşif soruları desteklenmez; sistem spesifik, kaleme yönelik
  sorulara odaklıdır. Çözüm yolu: soru niyeti tespiti → doğrudan SQL özeti.
- Ayrı cetvel dosyası (DOCX) akışı tasarımda var, PoC'de rafta.

## Durum

PoC. İki gerçek EKAP dokümanıyla uçtan uca test edildi: bir mal alımı (32 kalem, 53 sayfa)
ve bir bakım/hizmet ihalesi (41 kalem). Vision kalitesi fikstüre karşı ölçüldü.