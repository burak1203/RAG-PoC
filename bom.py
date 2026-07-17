"""BOM (Bill of Materials / alım listesi) katmanı.

Öncelik sırası — ucuzdan pahalıya, deterministikten olasılıksala:
  1) Fiziksel cetvel dosyası verilmişse -> tablo parser (docx_ingest, gelecekte modül olarak eklenecek).
  2) Şartname Markdown'ında 'Birim/Miktar' başlıklı tablo varsa -> deterministik
     Markdown tablo parser'ı (SANAL CETVEL, LLM'siz).
  3) İkisi de yoksa -> ilk sayfalardan tek LLM çağrısıyla JSON çıkarma
     (SANAL CETVEL, LLM'li).
Üç yol da aynı şemaya yazar; sistemin geri kalanı kaynağı bilmek zorunda değil.
"""
import json
import logging
import re
from dataclasses import dataclass
from typing import List, Optional

from config import CHEAP_MODEL
from splitter import slugify

logger = logging.getLogger(__name__)

_QTY = re.compile(r"^\d{1,3}(\.\d{3})*$|^\d+$")
_UNIT_HINTS = {"adet", "set", "takım", "takim", "metre", "mt", "kg", "paket",
               "kutu", "lot", "saat", "ay", "yıl", "yil"}


@dataclass
class BomItem:
    name: str
    slug: str
    unit: Optional[str]
    quantity: Optional[int]
    source: str            # cetvel | virtual_table | virtual_llm
    sira_no: Optional[int] = None


def _parse_qty(s: str) -> Optional[int]:
    s = s.strip()
    return int(s.replace(".", "")) if _QTY.match(s) else None


# ------------------------------------------------ 2) Markdown tablo yolu
def _md_table_rows(markdown: str) -> List[List[str]]:
    rows = []
    for line in markdown.splitlines():
        if line.strip().startswith("|") and line.count("|") >= 3:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r"[-: ]*", c) for c in cells):
                continue  # ayraç satırı
            rows.append(cells)
    return rows


def bom_from_markdown_table(markdown: str) -> List[BomItem]:
    rows = _md_table_rows(markdown)
    items: List[BomItem] = []
    in_bom_table = False
    for cells in rows:
        low = " ".join(cells).lower()
        if ("miktar" in low) and ("birim" in low or "kalem" in low):
            in_bom_table = True
            continue
        if not in_bom_table:
            continue
        # içerik doğrulamalı satır çıkarımı (sütun sırasına güvenme)
        unit_idx = next((i for i, c in enumerate(cells)
                         if c.lower() in _UNIT_HINTS), None)
        if unit_idx is None:
            in_bom_table = False if not any(cells) else in_bom_table
            continue
        qty = next((q for c in cells[unit_idx + 1:]
                    if (q := _parse_qty(c)) is not None), None)
        sira, name = None, ""
        for c in cells[:unit_idx]:
            q = _parse_qty(c)
            if q is not None and len(c) <= 4:
                sira = sira or q
            elif len(c) > len(name):
                name = c
        if qty is None or len(name) < 3:
            continue
        items.append(BomItem(name=name, slug=slugify(name),
                             unit=cells[unit_idx].lower(), quantity=qty,
                             source="virtual_table", sira_no=sira))
    logger.info("BOM (markdown tablo): %d kalem", len(items))
    return items


# ------------------------------------------------ 3) LLM fallback yolu
_LLM_PROMPT = """Aşağıda bir kamu ihalesi dokümanının ilk bölümleri var.
Bu ihalede SATIN ALINACAK kalemleri çıkar. SADECE şu şemada geçerli JSON döndür:
{"items":[{"name":"...","unit":"adet|set|... veya null","quantity": tamsayı veya null}]}
Kurallar:
- Kalem = ihale kapsamında tedarik edilen ürün/hizmet. Genelde bölüm başlıklarında
  geçer (örn. 'TİP-1 GÜVENLİK DUVARI (2 Adet)').
- Cihazın ÖZELLİĞİ veya YETENEĞİ kalem DEĞİLDİR: port sayısı, disk kapasitesi,
  oturum limiti, desteklenen protokol (DHCP, OSPF vb.), oluşturulabilen sanal
  yapılar gibi teknik değerleri listeye ALMA.
- Metinde geçmeyen kalem uydurma; miktar belirsizse null bırak; emin olmadığını
  listeye YAZMA; açıklama ekleme.

DOKÜMAN:
"""


def bom_from_llm(markdown_head: str) -> List[BomItem]:
    from openai import OpenAI
    client = OpenAI()
    resp = client.chat.completions.create(
        model=CHEAP_MODEL, temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role": "user",
                   "content": _LLM_PROMPT + markdown_head[:12000]}],
    )
    try:
        data = json.loads(resp.choices[0].message.content)
        raw = data.get("items", [])
    except (json.JSONDecodeError, AttributeError) as e:
        logger.error("BOM LLM çıktısı parse edilemedi: %s", e)
        return []
    items = []
    for r in raw:
        name = (r.get("name") or "").strip()
        if len(name) < 3:
            continue
        items.append(BomItem(
            name=name, slug=slugify(name),
            unit=(r.get("unit") or None),
            quantity=r.get("quantity") if isinstance(r.get("quantity"), int) else None,
            source="virtual_llm",
        ))
    logger.info("BOM (LLM): %d kalem", len(items))
    return items


# ------------------------------------------------ 1) Fiziksel cetvel yolu
def bom_from_cetvel_docx(path: str) -> List[BomItem]:
    try:
        from docx_ingest import parse_teklif_cetveli
    except ImportError:
        logger.warning("docx_ingest modülü yok; cetvel dosyası atlandı, "
                       "sanal cetvele düşülüyor.")
        return []
    parsed, _ = parse_teklif_cetveli(path)
    items = [BomItem(name=it.item_name, slug=slugify(it.item_name),
                     unit=it.unit, quantity=it.quantity,
                     source="cetvel", sira_no=it.sira_no) for it in parsed]
    logger.info("BOM (cetvel dosyası): %d kalem", len(items))
    return items


# ------------------------------------------------ orkestrasyon
def get_bom(markdown: str, cetvel_path: Optional[str] = None) -> List[BomItem]:
    if cetvel_path:
        items = bom_from_cetvel_docx(cetvel_path)
        if items:
            return items
        logger.warning("Cetvel dosyası boş döndü; sanal cetvele düşülüyor.")
    items = bom_from_markdown_table(markdown)
    if items:
        return items
    logger.warning("Markdown'da BOM tablosu yok; LLM çıkarımına düşülüyor.")
    return bom_from_llm(markdown)
