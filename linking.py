"""Linking: BOM kalemleri <-> şartname seviye-2 bölümleri eşleştirmesi.

Aşama 1 (deterministik, bedava): normalize edilmiş ad eşitliği/kapsaması.
  'Tip-8 Kamera' (BOM) == 'Tip-8 Kamera' (bölüm 6.9) -> doğrudan eşleşir.
Aşama 2 (LLM, tek batched çağrı): aşama 1'den artakalan bölümler + kalemler
  ID-kısıtlı JSON ile eşleştirilir; model listede olmayan ID üretirse atılır
  (halüsinasyon koruması). Eşleşmeyen eşleşmeden kalır — sistem çökmez.
"""
import json
import logging
from typing import Dict, List

from bom import BomItem
from config import CHEAP_MODEL
from splitter import slugify, tok_match

logger = logging.getLogger(__name__)


def _norm(s: str) -> str:
    return slugify(s)  # aynı normalizasyon iki tarafa da


def deterministic_link(sections: List[dict], items: List[BomItem]) -> Dict[str, str]:
    """{section_madde_path: item_slug}. Eşitlik > kapsama sırasıyla."""
    links: Dict[str, str] = {}
    by_slug = {it.slug: it for it in items}
    for sec in sections:
        s_norm = _norm(sec["title"])
        if s_norm in by_slug:
            links[sec["madde_path"]] = s_norm
            continue
        contains = [slug for slug in by_slug
                    if slug and (slug in s_norm or s_norm in slug)]
        if len(contains) == 1:
            links[sec["madde_path"]] = contains[0]
    logger.info("Linking (deterministik): %d/%d bölüm eşleşti",
                len(links), len(sections))
    return links


_LLM_PROMPT = """Bir kamu ihalesinde alınacak KALEM listesi ile teknik şartname BÖLÜM başlıkları var.
Her bölümün hangi kaleme ait olduğunu eşleştir. SADECE şu şemada JSON döndür:
{"links":[{"section_id":"...","item_id":"..."}]}
Kurallar: yalnızca verilen ID'leri kullan; emin olmadığın bölümü listeye YAZMA; açıklama ekleme.

KALEMLER:
%s

BÖLÜMLER:
%s"""


def llm_link(unmatched_sections: List[dict],
             items: List[BomItem]) -> Dict[str, str]:
    if not unmatched_sections or not items:
        return {}
    from openai import OpenAI
    client = OpenAI()
    item_lines = "\n".join(f"- item_id={it.slug} | {it.name}" for it in items)
    sec_lines = "\n".join(
        f"- section_id={s['madde_path']} | {s['title']}"
        for s in unmatched_sections)
    resp = client.chat.completions.create(
        model=CHEAP_MODEL, temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role": "user",
                   "content": _LLM_PROMPT % (item_lines, sec_lines)}],
    )
    out: Dict[str, str] = {}
    valid_secs = {s["madde_path"] for s in unmatched_sections}
    valid_items = {it.slug for it in items}
    sec_titles = {s["madde_path"]: s["title"] for s in unmatched_sections}
    try:
        for link in json.loads(resp.choices[0].message.content).get("links", []):
            sid, iid = link.get("section_id"), link.get("item_id")
            if sid not in valid_secs or iid not in valid_items:
                continue  # halüsinasyon filtresi: listede olmayan ID
            # anlamsal taşma filtresi: bölüm başlığı ile kalem adı arasında
            # en az bir ortak token (4+ karakter önek eşleşmesi) şart.
            s_toks = [t for t in _norm(sec_titles[sid]).split("_") if len(t) >= 4]
            i_toks = [t for t in iid.split("_") if len(t) >= 4]
            if not any(tok_match(st, it) for st in s_toks for it in i_toks):
                logger.warning("Linking (LLM hakem): '%s' -> '%s' eşleşmesi "
                               "ortak token yok diye REDDEDİLDİ", sid, iid)
                continue
            out[sid] = iid
    except (json.JSONDecodeError, AttributeError) as e:
        logger.error("Linking LLM çıktısı parse edilemedi: %s", e)
    logger.info("Linking (LLM hakem): +%d bölüm eşleşti", len(out))
    return out


def link_all(sections: List[dict], items: List[BomItem],
             use_llm: bool = True) -> Dict[str, str]:
    links = deterministic_link(sections, items)
    if use_llm:
        leftover = [s for s in sections if s["madde_path"] not in links]
        links.update(llm_link(leftover, items))
    return links


def apply_links(chunks, links: Dict[str, str]) -> int:
    """Chunk metadata'sına item_slug yazar; bölüm eşleşmesi madde_path
    öneki üzerinden alt maddelere yayılır (6.9 eşleşmesi 6.9.3'ü kapsar)."""
    n = 0
    sorted_links = sorted(links.items(), key=lambda kv: -len(kv[0]))
    for c in chunks:
        mp = c.metadata.get("madde_path", "")
        for sec_path, slug in sorted_links:
            if sec_path and (mp == sec_path or mp.startswith(sec_path + ".")):
                c.metadata["item_slug"] = slug
                c.metadata["linked"] = True
                n += 1
                break
    logger.info("Linking: %d chunk'a item_slug yazıldı", n)
    return n

def link_deep(markdown_sections_l3: List[dict], items: List[BomItem],
              links: Dict[str, str]) -> Dict[str, str]:
    """Tur 2: seviye-2'de bölüm bulamayan kalemler için seviye-3 başlıklarında
    SADECE deterministik arama. LLM yok (tek-çağrı ilkesi korunur)."""
    linked_slugs = set(links.values())
    leftover_items = [it for it in items if it.slug not in linked_slugs]
    if not leftover_items:
        return {}
    extra = deterministic_link(markdown_sections_l3, leftover_items)
    if extra:
        logger.info("Linking (derin tur, seviye-3): +%d bölüm eşleşti", len(extra))
    return extra
