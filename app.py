"""İhale Asistanı — demo arayüzü (Streamlit).
Çalıştırma: streamlit run app.py
"""
import streamlit as st

import config
import sql_store
from pipeline import answer_question

config.setup_logging()
st.set_page_config(page_title="İhale Asistanı PoC", layout="wide")

# --- Sol panel: işlenmiş doküman seçimi
conn = sql_store.get_conn()
docs = conn.execute(
    "SELECT DISTINCT ikn FROM documents ORDER BY ikn").fetchall()
conn.close()
if not docs:
    st.error("İşlenmiş doküman yok. Önce: python pipeline.py ingest ...")
    st.stop()

st.sidebar.title("İhale Asistanı")
ikn = st.sidebar.selectbox("İhale (İKN)", [d["ikn"] for d in docs])

conn = sql_store.get_conn()
items = sql_store.all_items(conn, ikn)
conn.close()
st.sidebar.caption(f"{len(items)} kalem yüklü")
with st.sidebar.expander("Alım listesi"):
    for r in items:
        qty = f"{r['quantity']} {r['unit'] or ''}".strip() \
            if r["quantity"] is not None else "-"
        st.write(f"• {r['name']}: {qty}")

# --- Ana panel: soru-cevap
st.title("Şartname Soru-Cevap")
st.caption("Cevaplar yalnızca doküman içeriğinden gelir; her iddia "
           "madde numarası ve sayfa ile kaynaklanır.")

q = st.text_input("Sorunuz:", placeholder="örn. Tip-8 kameranın IR mesafesi nedir?")
if q:
    with st.spinner("Aranıyor..."):
        res = answer_question(ikn, q)

    if res["mode"] in ("multi", "general_list"):
        başlık = ("Alım listesi" if res["mode"] == "general_list"
                  else f"{len(res['items'])} kalem eşleşti")
        st.subheader(f"{başlık} ({len(res['items'])} kalem)")
        for r in res["items"]:
            qty = f"{r['quantity']} {r['unit'] or ''}".strip() \
                if r["quantity"] is not None else "miktar belirtilmemiş"
            spec = "✅ şartname VAR" if r["spec_available"] else "⚠️ şartname YOK"
            st.markdown(f"**{r['name']}** — {qty} · `{r['source']}` · {spec}")
        st.info("Özellik detayı için tek kalem sorun.")
    else:
        if res["router_note"]:
            st.warning(res["router_note"])
        if res["items"]:
            r = res["items"][0]
            qty = f"{r['quantity']} {r['unit'] or ''}".strip() \
                if r["quantity"] is not None else "miktar belirtilmemiş"
            spec = "✅ VAR" if r["spec_available"] else "⚠️ YOK"
            st.success(f"**{r['name']}** — {qty} "
                       f"(kaynak: {r['source']}, şartname: {spec})")
        if res["fallback"]:
            st.warning("Kalem filtresi sonuçsuz kaldı; genel aramadan bulundu.")
        if not res["hits"]:
            st.error("Bu soruya dair içerik dokümanda BULUNAMADI.")
        elif res.get("low_confidence"):
            st.error("Bu soruya GÜVENİLİR cevap bulunamadı. En yakın "
                     "içerikler düşük güvenle aşağıda gösteriliyor.")
        for h in res["hits"]:
            m = h["metadata"]
            cite = f"md. {m['madde_path']}" if m["madde_path"] \
                else m["section_title"]
            low = h["distance"] > config.MAX_GOOD_DISTANCE
            title = f"{m['title_path']} — Teknik Şartname {cite}, s.{m['page']}"
            if low:
                title += "  ⚠️ düşük güven"
            with st.expander(title, expanded=not low):
                st.text(h["text"])