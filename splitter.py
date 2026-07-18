"""Markdown -> hiyerarşik chunk bölücü (domain bilgisi SIFIR).

Girdi: extract.py'nin ürettiği, başlıkları '#' ile işaretli, madde numaraları
korunmuş Markdown. Bölme sinyali içerik değil YAPIDIR:
  - Başlık seviyesi '#' sayısından değil, madde numarasındaki segment
    sayısından okunur ('6.9.3.' -> seviye 3). '#' sayısı vision hatasına açık,
    numara mevzuat gereği güvenilir. Numarasız başlıkta '#' sayısına düşülür.
  - Her düğümün kendi içeriği (alt başlığa kadar olan satırlar) chunk olur;
    MAX_CHUNK_CHARS aşarsa satır sınırından parçalara ayrılır.
  - Ürün seviyesi (seviye-2) düğümler için ayrıca birleşik PARENT chunk
    üretilir (geniş bağlam retrieval'ı için).
Metadata: madde_path, title_path, sayfa aralığı, level. Citation buradan doğar.
"""
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional

from config import MAX_CHUNK_CHARS

logger = logging.getLogger(__name__)

_PAGE_MARK = re.compile(r"<!--\s*page:(\d+)\s*-->")
_HEADING = re.compile(r"^(#{1,6})\s*(.+?)\s*$")
_NUM_PREFIX = re.compile(r"^(\d+(?:\.\d+)*)\.?\s*(.*)$")
_MAX_RESCUE_TITLE = 60   # kurtarılan başlık için azami uzunluk
_NUM_DOT = re.compile(r"^(\d+(?:\.\d+)*)\.\s+(.*)$")   # kurtarma: nokta ZORUNLU

_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def slugify(name: str) -> str:
    s = name.translate(_TR)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").upper()
    return s[:60] or "BILINMEYEN"

def tok_match(a: str, b: str) -> bool:
    """Türkçe ek toleransı: ortak önek >= 4 (KAMERA~KAMERALAR)."""
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 4

@dataclass
class Node:
    madde_path: str          # "6.9.3" (numarasızsa "")
    title: str               # "Lens ve Dori Mesafeleri"
    level: int
    page_start: int
    own_lines: List[str] = field(default_factory=list)
    children: List["Node"] = field(default_factory=list)
    parent: Optional["Node"] = None

    def title_path(self) -> str:
        parts, n = [], self
        while n is not None:
            parts.append(n.title)
            n = n.parent
        return " > ".join(reversed(parts))


@dataclass
class Chunk:
    chunk_id: str
    text: str
    metadata: dict

def _parse_heading(line: str, cur_page: int):
    """(Node, kalan_metin) döner; başlık değilse (None, None).
    kalan_metin: 'NUM. Kısa Ad: içerik...' deseninde içerik kısmı."""
    m = _HEADING.match(line)
    if m:
        hashes, rest = m.group(1), m.group(2)
        nm = _NUM_PREFIX.match(rest)
        
        if nm and nm.group(2):
            num, title = nm.group(1), nm.group(2).strip()
            level = num.count(".") + 1
        elif nm:
            # başlık satırı SADECE numara ("### 7.2.1.1."): vision'ın
            # paragrafı başlık sanması. madde_path'i KORU ki linking
            # yayılımı ve citation kopmasın; title olarak numarayı kullan.
            num = nm.group(1)
            title, level = num, num.count(".") + 1
        else:
            num, title, level = "", rest.strip(), len(hashes)
            
        return Node(madde_path=num, title=title, level=level,
                    page_start=cur_page), None

    nm = _NUM_DOT.match(line.strip())
    if nm and nm.group(2):
        num, rest = nm.group(1), nm.group(2).strip()
        segments = num.count(".") + 1
        if segments <= 3:
            # Desen A: '#'sız kısa başlık (tamamı başlık)
            if (len(rest) <= _MAX_RESCUE_TITLE and not rest.endswith(".")
                    and len(rest.split()) <= 6):
                logger.debug("başlık kurtarıldı ('#'sız): %s. %s", num, rest)
                return Node(madde_path=num, title=rest, level=segments,
                            page_start=cur_page), None
            # Desen B: 'NUM. Kısa Ad: içerik' (başlık+içerik melezi)
            head, sep, tail = rest.partition(":")
            head = head.strip()
            if (sep and head and tail.strip()               # <- head boş olamaz
                    and len(head) <= _MAX_RESCUE_TITLE
                    and len(head.split()) <= 6):
                logger.debug("başlık kurtarıldı (iki nokta): %s. %s", num, head)
                return Node(madde_path=num, title=head, level=segments,
                            page_start=cur_page), tail.strip()
    return None, None


def build_tree(markdown: str) -> Node:
    root = Node("", "__ROOT__", 0, 1)
    stack = [root]
    page = 1
    for raw in markdown.splitlines():
        line = raw.rstrip()
        pm = _PAGE_MARK.match(line.strip())
        if pm:
            page = int(pm.group(1))
            continue
        node, remainder = _parse_heading(line, page)
        if node:
            while stack and stack[-1].level >= node.level:
                stack.pop()
            node.parent = stack[-1] if stack else root
            node.parent.children.append(node)
            stack.append(node)
            if remainder:
                node.own_lines.append(remainder)
        elif remainder:
            stack[-1].own_lines.append(remainder.strip())
        elif line.strip():
            stack[-1].own_lines.append(line.strip())
    return root


def _split_lines(lines: List[str], limit: int) -> List[List[str]]:
    parts, cur, size = [], [], 0
    for ln in lines:
        if cur and size + len(ln) > limit:
            parts.append(cur)
            cur, size = [], 0
        cur.append(ln)
        size += len(ln) + 1
    if cur:
        parts.append(cur)
    return parts


def _walk(node: Node):
    yield node
    for c in node.children:
        yield from _walk(c)


def _subtree_text(node: Node) -> str:
    out = []
    for n in _walk(node):
        if n.title != "__ROOT__":
            head = f"{n.madde_path}. {n.title}".strip(". ")
            out.append(head)
        out.extend(n.own_lines)
    return "\n".join(out)


def make_chunks(markdown: str, ikn: str, doc_id: str) -> List[Chunk]:
    root = build_tree(markdown)
    chunks: List[Chunk] = []

    for node in _walk(root):
        if node.title == "__ROOT__" or not node.own_lines:
            continue
        ctx = node.title_path().replace("__ROOT__ > ", "")
        prefix = f"[{ctx}]\n"
        for i, part in enumerate(_split_lines(node.own_lines,
                                              MAX_CHUNK_CHARS - len(prefix))):
            cid = f"{ikn}::{doc_id}::{node.madde_path or slugify(node.title)}"
            cid += f"::{i}" if i else ""
            chunks.append(Chunk(
                chunk_id=cid,
                text=prefix + "\n".join(part),
                metadata={
                    "ikn": ikn, "doc_id": doc_id, "level": "child",
                    "madde_path": node.madde_path,
                    "section_title": node.title,
                    "title_path": ctx,
                    "page": node.page_start,
                    "item_slug": "",       # linking dolduracak
                    "linked": False,
                },
            ))

    # Ürün seviyesi (seviye-2) birleşik parent chunk'lar
    for node in _walk(root):
        if node.level != 2 or node.title == "__ROOT__":
            continue
        text = _subtree_text(node)
        if not text.strip():
            continue
        chunks.append(Chunk(
            chunk_id=f"{ikn}::{doc_id}::{node.madde_path or slugify(node.title)}::PARENT",
            text=text[: MAX_CHUNK_CHARS * 4],
            metadata={
                "ikn": ikn, "doc_id": doc_id, "level": "parent",
                "madde_path": node.madde_path,
                "section_title": node.title,
                "title_path": node.title_path().replace("__ROOT__ > ", ""),
                "page": node.page_start,
                "item_slug": "",
                "linked": False,
            },
        ))

    n_child = sum(1 for c in chunks if c.metadata["level"] == "child")
    logger.info("Splitter: %d child + %d parent chunk",
                n_child, len(chunks) - n_child)
    # ID çakışma sigortası: aynı madde numarası dokümanda iki kez
    # başlık olmuşsa (vision tekrarı / gerçek çift numara) ID'ler çakışır.
    # Sessiz ezme yerine benzersizleştir ve logla.
    seen: dict = {}
    for c in chunks:
        if c.chunk_id in seen:
            seen[c.chunk_id] += 1
            logger.warning("Çift chunk_id: %s (madde numarası tekrarı?) "
                           "-> ~%d eki verildi", c.chunk_id, seen[c.chunk_id])
            c.chunk_id += f"~{seen[c.chunk_id]}"
        else:
            seen[c.chunk_id] = 0
    return chunks


def sections_at_level(markdown: str, level: int) -> List[dict]:
    """Linking için: verilen seviyedeki bölüm listesi (madde_path, title)."""
    return [
        {"madde_path": n.madde_path, "title": n.title}
        for n in _walk(build_tree(markdown)) if n.level == level
    ]


def level2_sections(markdown: str) -> List[dict]:
    return sections_at_level(markdown, 2)