"""PDF -> Markdown çıkarma katmanı.

Strateji:
  1) PDF'te metin katmanı varsa (pdffonts font listeler) -> pdftotext (bedava).
  2) Yoksa (taranmış kamu evrakı, tipik durum) -> sayfa rasterize (pdftoppm)
     -> vision LLM -> yapısal Markdown.

Kritik tasarım kararları:
  - Sayfa BAŞINA disk cache: aynı sayfa için vision'a ikinci kez asla para
    ödenmez; demo cache'ten milisaniyede açılır; yarıda kesilen işlem kaldığı
    sayfadan devam eder.
  - Vision prompt'u iki katı kural içerir: madde numaraları AYNEN korunur
    (citation için) ve bölüm başlıkları '#' ile işaretlenir (splitter için).
  - Sayfa sınırları '<!-- page:N -->' yorumlarıyla korunur; chunk'lara sayfa
    numarası metadata'sı buradan akar.
"""
import base64
import hashlib
import logging
import subprocess
import tempfile
import time
from pathlib import Path
from typing import List, Optional

from config import CACHE_DIR, RASTER_DPI, VISION_MODEL, VISION_COOLDOWN

logger = logging.getLogger(__name__)

VISION_PROMPT = """Bu görüntü, taranmış bir Türkçe kamu ihalesi teknik şartname sayfasıdır.
Sayfayı yapısal Markdown'a çevir. KURALLAR (katı):
1. Madde numaralarını görüntüde YAZDIĞI GİBİ karakteri karakterine kopyala.
   YANLIŞ örnek: görüntüde '6.6. Tip-5 Kamera' yazarken '# 6. Tip-5 Kamera' yazmak.
   DOĞRU: '## 6.6. Tip-5 Kamera'. Segment sayısını asla azaltma veya artırma.
   Numara ile başlık seviyesi çelişse bile numarayı DEĞİŞTİRME; '#' sayısını numaraya uydur.
2. Kalın/koyu bölüm başlıklarını Markdown başlığı yap; '#' sayısı = numaradaki seviye sayısı:
   '6. KAMERALAR' -> '# 6. KAMERALAR'
   '6.9. Tip-8 Kamera' -> '## 6.9. Tip-8 Kamera'
   '6.9.3. Lens ve Dori Mesafeleri' -> '### 6.9.3. Lens ve Dori Mesafeleri'
3. Numaralı gereksinim paragrafları başlık DEĞİLDİR; numarasıyla birlikte düz satır olarak yaz.
   Ayırt etme kuralı: başlık KISA BİR ADDIR ('6.9.3. Lens ve Dori Mesafeleri');
   'olmalıdır/edilmelidir/sağlamalıdır' gibi yüklemle biten TAM CÜMLE başlık olamaz.
   YANLIŞ örnek: '### 3.7. Teklif edilen güvenlik duvarı çözümünün işletim sistemi update,
   hotfix install gibi tüm işlemleri ara yüzünden yapılabilmelidir.' — bu bir gereksinimdir,
   '#' olmadan düz satır yazılır. İçerik numaralarını (örn. 6.6.1.1.) KESİNLİKLE kısaltma.
4. Tabloları Markdown tablosu olarak yaz; hücre değerlerini aynen koru.
5. Sayfa üstbilgisi, altbilgisi, sayfa numarası, kurum logosu, filigran, kaşe ve ıslak imzaları TAMAMEN YOK SAY.
6. Okunamayan karakter için [?] yaz; asla tahmin ederek kelime uydurma.
7. Yalnızca Markdown döndür; açıklama, önsöz veya kod bloğu sarmalayıcısı ekleme."""


def _pdf_has_text_layer(pdf_path: str) -> bool:
    out = subprocess.run(["pdffonts", pdf_path], capture_output=True, text=True)
    lines = [l for l in out.stdout.splitlines() if l.strip()]
    return len(lines) > 2  # başlık + ayraç satırından fazlası = font var


def _page_count(pdf_path: str) -> int:
    out = subprocess.run(["pdfinfo", pdf_path], capture_output=True, text=True)
    for line in out.stdout.splitlines():
        if line.startswith("Pages:"):
            return int(line.split(":")[1].strip())
    raise RuntimeError(f"Sayfa sayısı okunamadı: {pdf_path}")


def _doc_cache_dir(pdf_path: str) -> Path:
    h = hashlib.sha256(Path(pdf_path).read_bytes()).hexdigest()[:16]
    d = CACHE_DIR / h
    d.mkdir(parents=True, exist_ok=True)
    return d


def _rasterize_page(pdf_path: str, page: int, out_dir: Path) -> Path:
    prefix = out_dir / f"p{page:03d}"
    subprocess.run(
        ["pdftoppm", "-jpeg", "-r", str(RASTER_DPI),
         "-f", str(page), "-l", str(page), pdf_path, str(prefix)],
        check=True, capture_output=True,
    )
    imgs = sorted(out_dir.glob(f"p{page:03d}-*.jpg"))
    if not imgs:
        raise RuntimeError(f"Rasterizasyon başarısız: sayfa {page}")
    return imgs[0]


def _vision_page_to_md(image_path: Path) -> str:
    from openai import OpenAI  # lazy: dry-run/offline yollar openai istemez
    from config import VISION_MAX_TOKENS, VISION_TIMEOUT
    client = OpenAI(timeout=VISION_TIMEOUT, max_retries=5)
    b64 = base64.b64encode(image_path.read_bytes()).decode()
    resp = client.chat.completions.create(
        model=VISION_MODEL,
        temperature=0,
        max_tokens=VISION_MAX_TOKENS,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": VISION_PROMPT},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/jpeg;base64,{b64}",
                               "detail": "high"}},
            ],
        }],
    )
    choice = resp.choices[0]
    if choice.finish_reason != "stop":
        # Kesik çıktı cache'e YAZILMAMALI; yoksa hata kalıcılaşır.
        raise RuntimeError(
            f"Vision çıktısı tamamlanmadı (finish_reason="
            f"{choice.finish_reason}); sayfa cache'lenmedi. "
            f"VISION_MAX_TOKENS artırılabilir (şu an {VISION_MAX_TOKENS}).")
    md = choice.message.content or ""
    return md.replace("```markdown", "").replace("```", "").strip()


def extract_pdf_to_markdown(pdf_path: str, pages: Optional[List[int]] = None,
                            progress_cb=None) -> str:
    """PDF'i sayfa-cache'li Markdown'a çevirir; birleşik metni döner."""
    n = _page_count(pdf_path)
    target = pages or list(range(1, n + 1))
    cache = _doc_cache_dir(pdf_path)
    has_text = _pdf_has_text_layer(pdf_path)
    logger.info("PDF: %d sayfa | metin katmanı: %s | cache: %s",
                n, "VAR (pdftotext)" if has_text else "YOK (vision/OCR)",
                cache.name)

    parts: List[str] = []
    for i, page in enumerate(target, 1):
        md_file = cache / f"page_{page:03d}.md"
        if md_file.exists():
            logger.debug("cache hit: sayfa %d", page)
            md = md_file.read_text(encoding="utf-8")
            kaynak = "cache"
        elif has_text:
            out = subprocess.run(
                ["pdftotext", "-layout", "-f", str(page), "-l", str(page),
                 pdf_path, "-"], capture_output=True, text=True, check=True, encoding='utf-8', errors="replace")
            md = out.stdout
            md_file.write_text(md, encoding="utf-8")
            kaynak = "pdftotext"
        else:
            with tempfile.TemporaryDirectory() as tmp:
                img = _rasterize_page(pdf_path, page, Path(tmp))
                logger.info("vision: sayfa %d/%d işleniyor...", page, target[-1])
                md = _vision_page_to_md(img)
            md_file.write_text(md, encoding="utf-8")
            time.sleep(VISION_COOLDOWN)   # RPM freni: sadece vision sonrası
            kaynak = "vision"
        parts.append(f"<!-- page:{page} -->\n{md}")
        if progress_cb:
            progress_cb("extract", i, len(target), f"sayfa {page} ({kaynak})")
    return "\n\n".join(parts)
