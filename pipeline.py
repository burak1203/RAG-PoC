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
from pathlib import Path

import config
import sql_store
from bom import get_bom
from linking import apply_links, link_all
from splitter import level2_sections, make_chunks, slugify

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


def cmd_ingest(args) -> int:
    config.ensure_dirs()
    ikn = args.ikn
    source = args.md or args.pdf
    doc_id = slugify(Path(source).stem)[:40]

    md = _load_markdown(args)

    # 1) Chunk üretimi (madde ağacı)
    chunks = make_chunks(md, ikn=ikn, doc_id=doc_id)
    if not chunks:
        logger.error("Chunk üretilemedi; doküman yapısı okunamamış olabilir.")
        return 1

    # 2) BOM (cetvel > sanal tablo > LLM)
    items = get_bom(md, cetvel_path=args.docx)
    if not items:
        logger.warning("BOM boş: adet soruları cevaplanamaz, özellik araması çalışır.")

    # 3) Linking
    sections = level2_sections(md)
    links = link_all(sections, items, use_llm=not args.no_llm_link)
    apply_links(chunks, links)

    # 4) Kalıcılaştırma
    conn = sql_store.get_conn()
    sql_store.upsert_document(conn, f"{ikn}::{doc_id}", ikn, "sartname", source)
    sql_store.upsert_bom(conn, ikn, items)
    linked_slugs = sorted(set(links.values()))
    sql_store.mark_spec_available(conn, ikn, linked_slugs)

    if args.dry_run:
        logger.warning("--dry-run: embedding/Chroma adımı ATLANDI.")
    else:
        import vector_store
        vector_store.upsert_chunks(vector_store.get_collection(), chunks)

    # 5) Rapor
    n_child = sum(1 for c in chunks if c.metadata["level"] == "child")
    n_linked = sum(1 for c in chunks if c.metadata["linked"])
    print("\n================= INGEST RAPORU =================")
    print(f"İKN / doc_id         : {ikn} / {doc_id}")
    print(f"BOM                  : {len(items)} kalem "
          f"(kaynak: {items[0].source if items else '-'})")
    print(f"Chunk                : {n_child} child + {len(chunks)-n_child} parent")
    print(f"Bölüm eşleşmesi      : {len(links)}/{len(sections)} seviye-2 bölüm")
    print(f"Etiketlenen chunk    : {n_linked}/{len(chunks)}")
    print(f"spec_available       : {len(linked_slugs)} kalem")
    if args.dry_run and chunks:
        sample = next(c for c in chunks
                      if c.metadata["level"] == "child" and c.metadata["linked"])
        print("--- örnek chunk " + "-" * 33)
        print(sample.text[:450])
        print("--- metadata:", {k: sample.metadata[k] for k in
                                ("madde_path", "item_slug", "page", "title_path")})
    print("=================================================\n")
    conn.close()
    return 0


def _detect_item(question: str, conn, ikn: str):
    qs = slugify(question)
    best = None
    for row in sql_store.all_items(conn, ikn):
        if row["slug"] and row["slug"] in qs:
            if best is None or len(row["slug"]) > len(best["slug"]):
                best = row
    return best


def cmd_ask(args) -> int:
    conn = sql_store.get_conn()
    item = _detect_item(args.q, conn, args.ikn)
    print(f"[router] kalem: {item['name'] if item else 'tespit edilemedi'}"
          f"{' (slug=' + item['slug'] + ')' if item else ''}")
    if item:
        qty = f"{item['quantity']} {item['unit'] or ''}".strip() \
            if item["quantity"] is not None else "miktar belirtilmemiş"
        print(f"[SQL]    {item['name']}: {qty} "
              f"(kaynak: {item['source']}, şartname: "
              f"{'VAR' if item['spec_available'] else 'YOK'})")

    import vector_store
    hits = vector_store.query_chunks(
        vector_store.get_collection(), args.q, ikn=args.ikn,
        item_slug=item["slug"] if item else None, n=args.n)
    for h in hits:
        m = h["metadata"]
        cite = f"md. {m['madde_path']}" if m["madde_path"] else m["section_title"]
        print(f"\n[VEKTÖR] {m['title_path']}  (Kaynak: Teknik Şartname {cite},"
              f" s.{m['page']}, dist={h['distance']})")
        print(h["text"][:400])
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
