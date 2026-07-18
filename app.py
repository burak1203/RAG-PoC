"""İhale Asistanı — demo arayüzü (Streamlit, chat + upload).
Çalıştırma: streamlit run app.py
"""
from pathlib import Path

import streamlit as st
import html as _html
import config
import sql_store
import re as _re
from splitter import slugify, tok_match
from pipeline import answer_question, run_ingest

config.setup_logging()
config.ensure_dirs()
st.set_page_config(page_title="İhale Asistanı PoC", layout="wide")

UPLOAD_DIR = config.BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "active_ikn" not in st.session_state:
    st.session_state.active_ikn = None


def _iknler():
    conn = sql_store.get_conn()
    rows = conn.execute("SELECT DISTINCT ikn FROM documents ORDER BY ikn").fetchall()
    conn.close()
    return [r["ikn"] for r in rows]

_STOP = {"OLMALIDIR", "OLMALI", "OLACAKTIR", "OLACAK", "NEDIR", "KADAR",
         "SAHIP", "HANGI", "MINIMUM", "MAKSIMUM", "ADET", "CIHAZ", "CIHAZI",
         "DESTEKLEMELIDIR", "GEREKLI", "GEREKIR", "SISTEM", "SISTEMI",
         "SISTEMINDE", "TEKLIF", "EDILECEK"}

def _q_tokens(question: str, exclude_slugs=None) -> list:
    toks = [t for t in slugify(question).split("_") if len(t) >= 4 and t not in _STOP]
    if exclude_slugs:
        ex = {t for s in exclude_slugs for t in s.split("_")}
        toks = [t for t in toks
                if not any(tok_match(t, e) for e in ex if len(e) >= 4)]
    return toks


def _line_matches(line: str, q_toks: list) -> bool:
    l_toks = [t for t in slugify(line).split("_") if len(t) >= 4]
    return any(tok_match(lt, qt) for lt in l_toks for qt in q_toks)


def _highlight(text: str, q_toks: list):
    out, hit = [], False
    for line in text.splitlines():
        if line.strip().startswith("["):
            out.append(line)
            continue
        esc = _html.escape(line)
        if line.strip() and _line_matches(line, q_toks):
            out.append(f'<span style="background-color:#5c4d00; color:#ffffff; padding:2px 4px; border-radius:3px; font-weight:bold;">&#9658; {esc}</span>')
            hit = True
        else:
            out.append(esc)
    return "<br>".join(out), hit


def _render_answer(res, question=None):
    """answer_question çıktısını chat balonu içinde çizer."""
    if res["mode"] in ("multi", "general_list"):
        baslik = ("Alım listesi" if res["mode"] == "general_list"
                  else f"{len(res['items'])} kalem eşleşti")
        st.markdown(f"**{baslik} ({len(res['items'])} kalem):**")
        for r in res["items"]:
            qty = (f"{r['quantity']} {r['unit'] or ''}".strip()
                   if r["quantity"] is not None else "miktar belirtilmemiş")
            spec = "✅" if r["spec_available"] else "⚠️ şartname YOK"
            st.markdown(f"- **{r['name']}** — {qty} · `{r['source']}` {spec}")
        st.caption("Özellik detayı için tek kalem sorun.")
        if res["items"]:
            r = res["items"][0]
            qty = (f"{r['quantity']} {r['unit'] or ''}".strip()
                if r["quantity"] is not None else "miktar belirtilmemiş")
            st.success(f"**{r['name']}** — {qty} (kaynak: {r['source']}, "
                    f"şartname: {'VAR' if r['spec_available'] else 'YOK'})")
            if r["source"] == "virtual_llm":
                st.caption("⚠️ Bu kalem LLM çıkarımıdır (dokümanda alım tablosu "
                        "yok); ad ve miktar doğrulanmalıdır.")
        return
    if res["router_note"]:
        st.warning(res["router_note"])
    if res["items"]:
        r = res["items"][0]
        qty = (f"{r['quantity']} {r['unit'] or ''}".strip()
               if r["quantity"] is not None else "miktar belirtilmemiş")
        st.success(f"**{r['name']}** — {qty} (kaynak: {r['source']}, "
                   f"şartname: {'VAR' if r['spec_available'] else 'YOK'})")
        if any(r["source"] == "virtual_llm" for r in res["items"]):
            st.caption("⚠️ `virtual_llm` kaynaklı kalemler LLM çıkarımıdır; "
                       "liste hatalı/eksik olabilir.")
    if res["fallback"]:
        st.warning("Kalem filtresi sonuçsuz kaldı; genel aramadan bulundu.")
    if not res["hits"]:
        st.error("Bu soruya dair içerik dokümanda BULUNAMADI.")
    elif res.get("low_confidence"):
        st.error("Bu soruya GÜVENİLİR cevap bulunamadı. En yakın içerikler "
                 "düşük güvenle aşağıda gösteriliyor.")
    # Soru tokenlarını al, ama eşleşen kalemlerin isimlerini (slug) DAHİL ETME
    q_toks = _q_tokens(question, [r["slug"] for r in res.get("items", [])]) if question else []
    any_hit = False
    for h in res["hits"]:
        m = h["metadata"]
        cite = f"md. {m['madde_path']}" if m["madde_path"] else m["section_title"]
        low = h["distance"] > config.MAX_GOOD_DISTANCE
        title = f"{m['title_path']} — Teknik Şartname {cite}, s.{m['page']}"
        if low:
            title += "  ⚠️ düşük güven"
        text = h["text"]
        if q_toks:
            text, hit = _highlight(text, q_toks)
            any_hit = any_hit or hit
        with st.expander(title, expanded=not low):
            if q_toks:
                st.markdown(text, unsafe_allow_html=True)
            else:
                st.text(text)
    if res["hits"] and q_toks and not any_hit:
        st.warning("Soru terimleri getirilen maddelerde birebir geçmiyor; içerik yine de ilgili olabilir, kontrol edin.")


# ---------------- Sidebar: İhaleler / Yükle ----------------
with st.sidebar:
    st.title("İhale Asistanı")
    tab_ihale, tab_yukle = st.tabs(["İhaleler", "Doküman Yükle"])

    with tab_ihale:
        iknler = _iknler()
        if not iknler:
            st.info("Henüz işlenmiş doküman yok. 'Doküman Yükle' sekmesini kullanın.")
        else:
            secim = st.selectbox("İhale (İKN)", iknler)
            if secim != st.session_state.active_ikn:
                st.session_state.active_ikn = secim
                st.session_state.messages = []   # ihale değişti, sohbet sıfır
            conn = sql_store.get_conn()
            items = sql_store.all_items(conn, secim)
            conn.close()
            st.caption(f"{len(items)} kalem yüklü")
            if items and all(r["source"] == "virtual_llm" for r in items):
                st.warning("Alım listesi dokümanda tablo olarak bulunamadı; "
                           "LLM çıkarımıdır. Kalem listesi hatalı veya eksik "
                           "olabilir.")
            with st.expander("Alım listesi"):
                for r in items:
                    qty = (f"{r['quantity']} {r['unit'] or ''}".strip()
                           if r["quantity"] is not None else "-")
                    st.write(f"• {r['name']}: {qty}")

    with tab_yukle:
        files = st.file_uploader("PDF seçin (birden çok olabilir)",
                                 type="pdf", accept_multiple_files=True)
        for f in files or []:
            with st.container(border=True):
                st.write(f"📄 {f.name}")
                ikn_in = st.text_input("İKN", key=f"ikn_{f.name}",
                                       placeholder="örn. 2026/1042282")
                if st.button("İşle", key=f"go_{f.name}", disabled=not ikn_in):
                    dest = UPLOAD_DIR / f.name
                    dest.write_bytes(f.getbuffer())
                    with st.status(f"{f.name} işleniyor...",
                                   expanded=True) as status:
                        pbar = st.progress(0.0)
                        ptext = st.empty()

                        def cb(stage, done, total, note):
                            oran = done / total if total else 0.0
                            etiket = {"extract": "Sayfa çıkarma",
                                      "split": "Madde ağacı", "bom": "Alım listesi",
                                      "link": "Eşleştirme", "embed": "Embedding"}
                            pbar.progress(min(oran, 1.0))
                            ptext.text(f"{etiket.get(stage, stage)}: "
                                       f"{done}/{total} {note}")

                        try:
                            r = run_ingest(ikn_in, pdf=str(dest), progress_cb=cb)
                        except Exception as e:
                            status.update(label="HATA", state="error")
                            st.error(str(e))
                        else:
                            status.update(label="Tamamlandı", state="complete")
                            st.markdown(
                                f"**{r['n_items']} kalem** ({r['bom_source']}) · "
                                f"**{r['n_linked_chunks']}/{r['n_total']}** chunk "
                                f"etiketli · **{r['n_spec']}** kalem şartnameli")
                            if r["orphan_secs"]:
                                with st.expander(
                                        f"Yetim bölüm ({len(r['orphan_secs'])})"):
                                    st.write(" | ".join(r["orphan_secs"]))
                            if r["no_spec"]:
                                with st.expander(
                                        f"Şartnamesiz kalem ({len(r['no_spec'])})"):
                                    st.write(" | ".join(r["no_spec"]))
                            st.info("'İhaleler' sekmesinden seçip soru sorabilirsiniz.")

# ---------------- Orta alan: chat ----------------
st.title("Şartname Soru-Cevap")
if not st.session_state.active_ikn:
    st.info("Soldan bir ihale seçin veya doküman yükleyin.")
    st.stop()
st.caption(f"Aktif ihale: {st.session_state.active_ikn} — cevaplar yalnızca "
           "doküman içeriğinden gelir, her iddia madde+sayfa kaynaklıdır.")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.write(msg["content"])
        else:
            _render_answer(msg["content"], msg.get("question"))

if q := st.chat_input("örn. Tip-8 kameranın IR mesafesi nedir?"):
    st.session_state.messages.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.write(q)
    with st.chat_message("assistant"):
        with st.spinner("Aranıyor..."):
            res = answer_question(st.session_state.active_ikn, q)
        _render_answer(res, q)
    st.session_state.messages.append(
        {"role": "assistant", "content": res, "question": q})