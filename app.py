import streamlit as st

from extract import extract, to_excel

st.set_page_config(page_title="Invoice to Excel", layout="wide")
st.title("Invoice to Excel")
st.caption("Drop invoice PDFs or images. Rows marked CHECK need a human look. Runs on your machine.")

files = st.file_uploader("Invoices", type=["pdf", "png", "jpg", "jpeg"], accept_multiple_files=True)
if files:
    rows = [extract(f.getvalue(), f.name) for f in files]
    flagged = sum(r["status"] == "CHECK" for r in rows)
    st.write(f"**{len(rows)} files, {flagged} to check.**")
    st.dataframe([{k: "" if v is None else str(v) for k, v in r.items()} for r in rows], hide_index=True, width="stretch")
    st.download_button("Download Excel", to_excel(rows), "invoices.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
