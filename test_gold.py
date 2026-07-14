"""Altın standart OCR testi (yol haritası madde 1).

Fikstür (fixture_mugla.md) = elle doğrulanmış referans. Bu betik aynı
sayfaları gerçek PDF'ten vision'la geçirir ve deterministik karşılaştırır:
  - madde numaraları: fikstürdekiler OCR'da eksiksiz mi (subset kontrolü)
  - alım listesi: kalem->miktar birebir mi (bom parser iki tarafa da)
Kullanım:
  python test_gold.py --pdf Teknik_Sartname.pdf
"""
import argparse
import re
import sys
from pathlib import Path

import config
from bom import bom_from_markdown_table
from extract import extract_pdf_to_markdown

_PAGE = re.compile(r"<!--\s*page:(\d+)\s*-->")
_MADDE = re.compile(r"^#*\s*(\d+(?:\.\d+)+)\.", re.MULTILINE)


def _madde_set(md: str) -> set:
    return set(_MADDE.findall(md))


def main() -> int:
    config.setup_logging()
    config.ensure_dirs()
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--fixture", default="data/md/fixture_mugla.md")
    ap.add_argument("--out", default="data/md/gold_ocr_output.md")
    args = ap.parse_args()

    fixture = Path(args.fixture).read_text(encoding="utf-8")
    pages = sorted({int(p) for p in _PAGE.findall(fixture)})
    print(f"Fikstür sayfaları: {pages}")

    ocr = extract_pdf_to_markdown(args.pdf, pages=pages)
    Path(args.out).write_text(ocr, encoding="utf-8")
    print(f"OCR çıktısı yazıldı: {args.out} (gözle diff için)\n")

    failed = False

    # 1) Madde numaraları: fikstür ⊆ OCR
    missing = _madde_set(fixture) - _madde_set(ocr)
    if missing:
        failed = True
        print(f"[KALDI] Eksik madde numarası ({len(missing)}): "
              f"{sorted(missing)}")
    else:
        print(f"[GEÇTİ] Madde numaraları: fikstürdeki "
              f"{len(_madde_set(fixture))} numaranın tamamı OCR'da var")

    # 2) Alım listesi: ad->miktar birebir
    fix_bom = {it.slug: it.quantity for it in bom_from_markdown_table(fixture)}
    ocr_bom = {it.slug: it.quantity for it in bom_from_markdown_table(ocr)}
    if not fix_bom:
        print("[UYARI] Fikstürden BOM parse edilemedi — betikte sorun var.")
        return 2
    wrong = {s: (q, ocr_bom.get(s)) for s, q in fix_bom.items()
             if ocr_bom.get(s) != q}
    if wrong:
        failed = True
        print(f"[KALDI] Alım listesi uyuşmazlığı ({len(wrong)} kalem):")
        for s, (want, got) in sorted(wrong.items()):
            print(f"    {s}: fikstür={want}  ocr={got}")
    else:
        print(f"[GEÇTİ] Alım listesi: {len(fix_bom)}/{len(fix_bom)} "
              f"kalem, miktarlar birebir")

    print("\nSon adım (manuel): teknik değerleri gözle karşılaştır:")
    print(f"  diff {args.fixture} {args.out}")
    print("  (lux, IR mesafesi, IP67, sıcaklık gibi sayısal değerlere bak)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())