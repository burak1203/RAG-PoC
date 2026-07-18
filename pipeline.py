"""İhale Veri Emme v2 — CLI orkestratör.

  # 1) Yapı çıkarma (vision, sayfa-cache'li; tekrar koşmak bedava)
  python pipeline.py extract --pdf Teknik_Sartname.pdf

  # 2) Tam ingest (extract'i cache'ten kullanır; --docx opsiyonel)
  python pipeline.py ingest --ikn 2026/1042282 --pdf Teknik_Sartname.pdf
  python pipeline.py ingest --ikn ... --md cikti.md --dry-run   # offline yapı testi

  # 3) Hibrit soru-cevap (SQL adet + vektör özellik + madde citation)
  python pipeline.py ask --ikn 2026/1042282 --q "Tip-8 kameradan kaç adet alınacak ve IR mesafesi nedir"
"""
import argparse
import logging
import sys
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path

import config
import sql_store
from bom import get_bom
from linking import apply_links, link_all, link_deep
from splitter import level2_sections, make_chunks, slugify, tok_match

logger = logging.getLogger("pipeline")


def _load_markdown(args) -> str:
    if args.md:
        return Path(args.md).read_text(encoding="utf-8")
    from extract import extract_pdf_to_markdown
    pages = None
    if args.pages:
        a, b = args.pages.split("-")
        pages = list(range(int(a), int(b) + 1))
    return extract_pdf_to_markdown(args.pdf, pages=pages)


def cmd_extract(args) -> int:
    config.ensure_dirs()
    md = _load_markdown(args)
    out = Path(args.out or "extracted.md")
    out.write_text(md, encoding="utf-8")
    print(f"Markdown yazıldı: {out} ({len(md)} karakter)")
    return 0

def run_ingest(ikn: str, pdf: str = None, md_path: str = None, md_text: str = None,
               docx: str = None, pages=None, use_llm_link: bool = True,
               dry_run: bool = False, progress_cb=None) -> dict:
    """Ingest çekirdeği. CLI ve UI ortak kullanır. Rapor dict'i döner."""
    config.ensure_dirs()
    source = md_path or pdf
    doc_id = slugify(Path(source).stem)[:40]

    if md_text is None:
        if md_path:
            md_text = Path(md_path).read_text(encoding="utf-8")
        else:
            from extract import extract_pdf_to_markdown
            md_text = extract_pdf_to_markdown(pdf, pages=pages,
                                              progress_cb=progress_cb)

    if progress_cb: progress_cb("split", 0, 1, "madde ağacı kuruluyor")
    chunks = make_chunks(md_text, ikn=ikn, doc_id=doc_id)
    from bom import bom_from_markdown_table, get_bom
    bom_logger = logging.getLogger("bom")
    old_level = bom_logger.level
    bom_logger.setLevel(logging.WARNING)
    n_bom_chunks = 0
    for c in chunks:
        is_bom = len(bom_from_markdown_table(c.text)) >= 3
        c.metadata["is_bom_table"] = is_bom
        n_bom_chunks += is_bom
    bom_logger.setLevel(old_level)
    logger.info("BOM tablosu içeren %d chunk işaretlendi", n_bom_chunks)
    if not chunks:
        raise RuntimeError("Chunk üretilemedi; doküman yapısı okunamamış olabilir.")

    if progress_cb: progress_cb("bom", 0, 1, "alım listesi çıkarılıyor")
    items = get_bom(md_text, cetvel_path=docx)
    if not items:
        logger.warning("BOM boş: adet soruları cevaplanamaz, özellik araması çalışır.")

    if progress_cb: progress_cb("link", 0, 1, "kalem-bölüm eşleştirme")
    from splitter import sections_at_level
    sections = level2_sections(md_text)
    links = link_all(sections, items, use_llm=use_llm_link)
    links.update(link_deep(sections_at_level(md_text, 3), items, links))
    links.update(link_deep(sections_at_level(md_text, 1), items, links))
    apply_links(chunks, links)

    conn = sql_store.get_conn()
    sql_store.upsert_document(conn, f"{ikn}::{doc_id}", ikn, "sartname", source)
    sql_store.upsert_bom(conn, ikn, items)
    sql_store.reset_spec_available(conn, ikn)
    linked_slugs = sorted(set(links.values()))
    sql_store.mark_spec_available(conn, ikn, linked_slugs)

    if dry_run:
        logger.warning("--dry-run: embedding/Chroma adımı ATLANDI.")
    else:
        import vector_store
        vector_store.upsert_chunks(vector_store.get_collection(), chunks,
                                   progress_cb=progress_cb)

    l2_paths = {s["madde_path"] for s in sections}
    report = {
        "ikn": ikn, "doc_id": doc_id,
        "n_items": len(items),
        "bom_source": items[0].source if items else "-",
        "n_child": sum(1 for c in chunks if c.metadata["level"] == "child"),
        "n_total": len(chunks),
        "n_l2": sum(1 for p in links if p in l2_paths),
        "n_sections": len(sections),
        "n_links": len(links),
        "n_linked_chunks": sum(1 for c in chunks if c.metadata["linked"]),
        "n_spec": len(linked_slugs),
        "orphan_secs": sorted({c.metadata["section_title"] for c in chunks
                               if not c.metadata["linked"]}),
        "no_spec": [r["name"] for r in sql_store.all_items(conn, ikn)
                    if not r["spec_available"]],
    }
    conn.close()
    return report

def cmd_ingest(args) -> int:
    try:
        r = run_ingest(args.ikn, pdf=args.pdf, md_path=args.md, docx=args.docx,
                       pages=None if not args.pages else list(range(
                           int(args.pages.split("-")[0]),
                           int(args.pages.split("-")[1]) + 1)),
                       use_llm_link=not args.no_llm_link, dry_run=args.dry_run)
    except RuntimeError as e:
        logger.error("%s", e)
        return 1
    print("\n================= INGEST RAPORU =================")
    print(f"İKN / doc_id         : {r['ikn']} / {r['doc_id']}")
    print(f"BOM                  : {r['n_items']} kalem (kaynak: {r['bom_source']})")
    print(f"Chunk                : {r['n_child']} child + {r['n_total']-r['n_child']} parent")
    print(f"Bölüm eşleşmesi      : {r['n_l2']}/{r['n_sections']} seviye-2 "
          f"(+{r['n_links'] - r['n_l2']} derin tur)")
    print(f"Etiketlenen chunk    : {r['n_linked_chunks']}/{r['n_total']}")
    print(f"spec_available       : {r['n_spec']} kalem")
    print("--- YETİM RAPORU " + "-" * 32)
    print(f"Kaleme bağlanamayan bölüm ({len(r['orphan_secs'])}): "
          f"{' | '.join(r['orphan_secs']) or '-'}")
    print(f"Şartnamesi bulunamayan kalem ({len(r['no_spec'])}): "
          f"{' | '.join(r['no_spec']) or '-'}")
    print("=================================================\n")
    return 0

_LIST_INTENT_TOKENS = {
    # alan-bağımsız ihale dili: ürün adı değil, "liste isteme" kalıpları
    "ALINACAK", "ALINIYOR", "ALIM", "KALEM", "KALEMLER",
    "KAPSAM", "KAPSAMINDA", "LISTE", "LISTESI", "NELER",
}

def _is_list_intent(question: str) -> bool:
    q_tokens = set(slugify(question).split("_"))
    return bool(q_tokens & _LIST_INTENT_TOKENS)

def _detect_items(question: str, conn, ikn: str) -> list:
    """(1) tam slug eşleşmesi -> tek kalem, (2) token kapsama -> çok kalem.
    Kapsama kuralı: kalemin TÜM anlamlı tokenları soruda karşılanmalı
    YA DA en az 2 tokeni karşılanmalı. Tek jenerik kelime ('sistemi')
    eşleşme tetikleyemez."""
    qs = slugify(question)
    rows = sql_store.all_items(conn, ikn)

    exact = [r for r in rows if r["slug"] and r["slug"] in qs]
    if exact:
        return [max(exact, key=lambda r: len(r["slug"]))]

    q_tokens = [t for t in qs.split("_") if len(t) >= 4]
    hits = []
    for r in rows:
        i_tokens = [t for t in r["slug"].split("_") if len(t) >= 4]
        if not i_tokens:
            continue
        covered = sum(1 for it in i_tokens
                      if any(tok_match(it, qt) for qt in q_tokens))
        if covered == len(i_tokens) or covered >= 2:
            hits.append(r)
    return hits

def answer_question(ikn: str, q: str, n: int = 3) -> dict:
    """UI'dan bağımsız hibrit cevap: {mode, items, hits, fallback, router_note}."""
    from config import MAX_GOOD_DISTANCE
    import vector_store
    conn = sql_store.get_conn()
    items = _detect_items(q, conn, ikn)
    out = {"mode": "", "items": [dict(r) for r in items],
           "hits": [], "fallback": False, "router_note": ""}
    
    if not items and _is_list_intent(q):
        out["mode"] = "general_list"
        out["items"] = [dict(r) for r in sql_store.all_items(conn, ikn)]
        conn.close()
        return out

    if len(items) > 1:
        out["mode"] = "multi"
        conn.close()
        return out

    out["mode"] = "single"
    item = items[0] if items else None
    if not item:
        out["router_note"] = ("Soru alım listesindeki bir kalemle "
                              "eşleştirilemedi; genel arama yapıldı.")
    col = vector_store.get_collection()
    slug = item["slug"] if item else None
    hits = vector_store.query_chunks(col, q, ikn=ikn, item_slug=slug, n=n)
    weak = bool(hits) and hits[0]["distance"] > MAX_GOOD_DISTANCE
    if (not hits or weak) and slug:
        unf = vector_store.query_chunks(col, q, ikn=ikn, item_slug=None, n=n)
        if unf and (not hits or unf[0]["distance"] < hits[0]["distance"]):
            hits, out["fallback"] = unf, True
    out["low_confidence"] = bool(hits) and hits[0]["distance"] > MAX_GOOD_DISTANCE
    out["hits"] = hits
    conn.close()
    return out

def cmd_ask(args) -> int:
    conn = sql_store.get_conn()
    items = _detect_items(args.q, conn, args.ikn)

    if not items and _is_list_intent(args.q):
        rows = sql_store.all_items(conn, args.ikn)
        print(f"[router] genel liste niyeti — alım listesi dökümü ({len(rows)} kalem):")
        for r in rows:
            qty = (f"{r['quantity']} {r['unit'] or ''}".strip()
                   if r["quantity"] is not None else "miktar belirtilmemiş")
            print(f"  {r['name']}: {qty} [{r['source']}] — şartname: "
                  f"{'VAR' if r['spec_available'] else 'YOK'}")
        conn.close()
        return 0

    # --- Çoğul mod: SQL dökümü, vektör yok ---
    if len(items) > 1:
        print(f"[router] {len(items)} kalem eşleşti — alım listesi dökümü:")
        for r in items:
            qty = (f"{r['quantity']} {r['unit'] or ''}".strip()
                   if r["quantity"] is not None else "miktar belirtilmemiş")
            print(f"  {r['name']}: {qty} [{r['source']}] — şartname: "
                  f"{'VAR' if r['spec_available'] else 'YOK'}")
        print("\nÖzellik detayı için tek kalem sorun "
              "(örn. 'Tip-3 Kamera çözünürlüğü').")
        conn.close()
        return 0

    # --- Tekil / eşleşmesiz mod ---
    item = items[0] if items else None
    if item:
        qty = (f"{item['quantity']} {item['unit'] or ''}".strip()
               if item["quantity"] is not None else "miktar belirtilmemiş")
        print(f"[router] kalem: {item['name']} (slug={item['slug']})")
        print(f"[SQL]    {item['name']}: {qty} (kaynak: {item['source']}, "
              f"şartname: {'VAR' if item['spec_available'] else 'YOK'})")
        if item["source"] == "virtual_llm":
            print("         (UYARI: kalem LLM çıkarımı — dokümanda alım "
                  "tablosu yok; ad/miktar doğrulanmalı)")
    else:
        print("[router] Soru alım listesindeki bir kalemle eşleştirilemedi; "
              "GENEL ARAMA yapılıyor.")

    import vector_store
    from config import MAX_GOOD_DISTANCE
    col = vector_store.get_collection()
    slug = item["slug"] if item else None
    hits = vector_store.query_chunks(col, args.q, ikn=args.ikn,
                                     item_slug=slug, n=args.n)
    fallback = False
    weak = bool(hits) and hits[0]["distance"] > MAX_GOOD_DISTANCE
    if (not hits or weak) and slug:
        logger.warning("Filtreli arama %s; filtresiz yedeğe düşülüyor.",
                       "boş" if not hits else "zayıf")
        unf = vector_store.query_chunks(col, args.q, ikn=args.ikn,
                                        item_slug=None, n=args.n)
        if unf and (not hits or unf[0]["distance"] < hits[0]["distance"]):
            hits, fallback = unf, True

    if not hits:
        print("\n[SONUÇ] Bu soruya dair içerik dokümanda BULUNAMADI.")
    if hits and hits[0]["distance"] > MAX_GOOD_DISTANCE:
        print("\n[SONUÇ] Bu soruya GÜVENİLİR cevap bulunamadı. "
              "En yakın içerikler düşük güvenle aşağıda listelenmiştir:")
    for h in hits:
        m = h["metadata"]
        cite = f"md. {m['madde_path']}" if m["madde_path"] else m["section_title"]
        tags = []
        if fallback:
            tags.append("GENEL ARAMADAN")
        if h["distance"] > MAX_GOOD_DISTANCE:
            tags.append("DÜŞÜK GÜVEN")
        tag = f" [{' · '.join(tags)}]" if tags else ""
        print(f"\n[VEKTÖR]{tag} {m['title_path']}  (Kaynak: Teknik Şartname "
              f"{cite}, s.{h['metadata']['page']}, dist={h['distance']})")
        
        q_toks = [t for t in slugify(args.q).split("_") if len(t) >= 4]
        for ln in h["text"].splitlines():
            l_toks = [t for t in slugify(ln).split("_") if len(t) >= 4]
            mark = "► " if any(tok_match(lt, qt) for lt in l_toks
                               for qt in q_toks) else "  "
            print(mark + ln)
    conn.close()
    return 0


def main() -> int:
    config.setup_logging()
    p = argparse.ArgumentParser(description="İhale Veri Emme v2")
    sub = p.add_subparsers(dest="cmd", required=True)

    pe = sub.add_parser("extract")
    pe.add_argument("--pdf")
    pe.add_argument("--md")
    pe.add_argument("--pages", help="örn. 1-10")
    pe.add_argument("--out")
    pe.set_defaults(fn=cmd_extract)

    pi = sub.add_parser("ingest")
    pi.add_argument("--ikn", required=True)
    pi.add_argument("--pdf")
    pi.add_argument("--md", help="hazır markdown (vision'ı atla)")
    pi.add_argument("--docx", help="fiziksel cetvel (opsiyonel)")
    pi.add_argument("--pages")
    pi.add_argument("--dry-run", action="store_true")
    pi.add_argument("--no-llm-link", action="store_true")
    pi.set_defaults(fn=cmd_ingest)

    pa = sub.add_parser("ask")
    pa.add_argument("--ikn", required=True)
    pa.add_argument("--q", required=True)
    pa.add_argument("--n", type=int, default=3)
    pa.set_defaults(fn=cmd_ask)

    args = p.parse_args()
    if args.cmd in ("extract", "ingest") and not (args.pdf or args.md):
        p.error("--pdf veya --md gerekli")
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
