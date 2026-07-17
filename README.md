# İhale Şartname Asistanı (PoC)

Kamu ihalelerindeki (EKAP) taranmış teknik şartname PDF'lerinden, teklif hazırlama sürecini
hızlandıran soru-cevap asistanı. Her cevap madde numarası ve sayfa ile kaynaklanır;
sistem bulamadığında uydurmaz, "bulunamadı" der.

## Ne yapar

- Taranmış (metin katmanı olmayan) PDF'i vision modeliyle yapısal Markdown'a çevirir;
  metin katmanı varsa bedava yoldan (pdftotext) gider
- Madde numaralarına göre hiyerarşik parçalara (chunk) ayırır — citation buradan doğar
- Alım listesini (ne, kaç adet) tablodan çıkarıp SQL'e yazar
- Teknik gereksinimleri vektör veritabanına yazar, kalem ID'siyle etiketler
- Soru geldiğinde: SQL'den adet + vektörden özellik, tek cevapta, kaynağıyla
- "Ne alınacak?" tipi genel sorularda vektöre hiç gitmeden alım listesi dökümü verir
- Cevap güven eşiğinin altındaysa bunu açıkça söyler ("güvenilir cevap bulunamadı")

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
| `pipeline.py` | Ingest çekirdeği (`run_ingest`) + CLI + soru-cevap mantığı (router, fallback, eşik) |
| `app.py` | Streamlit arayüzü: sohbet + PDF yükleme/işleme (ilerleme ve ingest raporuyla) |
| `test_gold.py` | Vision kalite testi (fikstüre karşı madde numarası ve tablo doğrulaması) |

## Tasarım ilkeleri

- **Alan bilgisi koda gömülmez.** Ontoloji her dokümanın kendi alım listesinden öğrenilir.
  Mal alımı ve bakım/hizmet ihalesinde sıfır kod değişikliğiyle çalışır.
- **Bölme yapıdan yapılır**, karakter sayısından değil — madde numarası hiyerarşisi esas alınır.
- **Deterministik önce.** LLM ancak deterministik yol tükenince, ID-kısıtlı JSON ile ve
  tek toplu çağrıyla devreye girer; listede olmayan ID veya ortak kelimesi olmayan
  eşleşme üretirse filtrelenir.
- **Sessiz hata yok.** Her fallback loglanır; ingest sonunda yetim raporu üretilir.
- **Cache zorunlu.** Aynı sayfa iki kez vision'a gönderilmez; yarım kalan işlem
  kaldığı sayfadan devam eder.

## Kurulum

### Yol A — Docker (önerilen)

```bash
cp .env.example .env    # kendi API anahtarınızı girin
docker build -t ihale-poc .
docker run -p 8501:8501 --env-file .env -v "${PWD}/data:/app/data" ihale-poc
```

Arayüz: http://localhost:8501 — poppler imajın içinde hazır gelir. `data/` volume'u
zorunludur: cache, SQLite ve Chroma burada kalıcılaşır (yoksa her konteyner sıfır başlar).

### Yol B — Yerel Python

Gereksinim: Python 3.10+, poppler-utils (`pdftoppm`, `pdfinfo`, `pdffonts`, `pdftotext`).

- Linux: `apt install poppler-utils`
- macOS: `brew install poppler`
- Windows: [poppler for Windows](https://github.com/oschwartz10612/poppler-windows/releases)
  indirin, arşivdeki `Library/bin` klasörünü PATH'e ekleyin.
  Doğrulama: yeni bir terminalde `pdfinfo -v` çalışmalı.

```bash
pip install -r requirements.txt
cp .env.example .env    # kendi API anahtarınızı girin
```

## Kullanım

### Arayüz

```bash
streamlit run app.py
```

Sol panelde iki sekme: **İhaleler** (işlenmiş dokümanı seç, sohbet et) ve
**Doküman Yükle** (PDF yükle → İKN gir → "İşle"). Yükleme ile işleme ayrı adımlardır;
işleme sırasında sayfa bazlı ilerleme ve sonunda ingest raporu (kalem sayısı, eşleşme,
yetim bölümler) gösterilir.

Not: tarayıcıda otomatik sayfa çevirisi kapalı olmalıdır (arayüz metinlerini bozar).

### CLI

```bash
# 1) PDF → Markdown (vision; sayfa başına cache'lenir, tekrar koşmak bedava)
python pipeline.py extract --pdf data/pdf_data/sartname.pdf --out data/md/sartname.md

# 2) Ingest: chunk + BOM + linking + embedding
python pipeline.py ingest --ikn 2026/12345 --md data/md/sartname.md

# 3) Soru-cevap
python pipeline.py ask --ikn 2026/12345 --q "Tip-8 kameranın IR mesafesi nedir?"
```

`--dry-run` embedding adımını atlar (yapı testi; BOM tablo yolu bulunamazsa yine de
tek LLM çağrısı yapabilir). `--no-llm-link` eşleştirmede LLM hakemi kapatır.

### Vision kalite testi

```bash
python test_gold.py --pdf data/pdf_data/Mugla_Sartname.pdf
```

Elle doğrulanmış fikstürdeki madde numaralarının ve alım listesinin (kalem + miktar)
OCR çıktısında birebir bulunduğunu deterministik olarak doğrular.

## Bilinen sınırlar

- Girdi sınıfı **madde numaralı şartnamelerdir**; tablo-yoğun dokümanlar (ör. inşaat
  poz listeleri) kapsam dışıdır.
- Kısaltmalı sorular (ör. "KGK") router'da kaleme eşleşmez; genel arama yine doğru
  içeriği bulabilir ama "düşük güven" bandıyla gösterilir. Anlamsal router (kalem
  adı embedding'i) denendi ve ölçümle reddedildi: genel embedding modelleri
  Türkçe teknik kısaltma köprüsünü kuramıyor.
- Kalem adının kısa biçimiyle sorulan sorular ("Tip-8 IR mesafesi") router'ı
  ıskalayabilir; tam adla sormak ("Tip-8 kamera...") gerekir.
- Aynı İKN'ye tekrarlanan ingest'ler SQL'de eski kalemleri silmez (DELETE yok);
  temiz test için `data/ihale.db` silinip tek ingest yapılır. Markdown yeniden
  üretildiyse Chroma koleksiyonu da silinmelidir (upsert, ID'si aynı kalan chunk'ın
  metin değişikliğini algılamaz).
- Ayrı cetvel dosyası (DOCX) akışı tasarımda var, PoC'de rafta.

## Durum

PoC. Üç gerçek EKAP dokümanıyla test edildi: mal alımı (taranmış 53 sayfa, 32 kalem,
gold test yeşil), bakım/hizmet ihalesi (metin katmanlı — yabancı doküman dayanıklılık
testi: çökmedi, bulamadığını söyledi, tuzak soruda uydurmadı) ve kapsam dışı ilan
edilen bir tablo-yoğun doküman. Arayüzden yükleme-işleme-sohbet akışı uçtan uca çalışıyor.
