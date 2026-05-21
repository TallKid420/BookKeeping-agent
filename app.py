# app.py
import streamlit as st
from agent import ask_user
from tools import generate_report, sql_query

st.title("🧾 My Personal Bookkeeping Bot")

tab1, tab2 = st.tabs(["Ask the Bot", "Live Dashboard"])

with tab1:
    user_q = st.text_input("Ask a question about your finances")
    if st.button("Send"):
        with st.spinner("Thinking…"):
            answer = ask_user(user_q)   # prints to console; modify to return string
            st.markdown(answer)

with tab2:
    period = st.selectbox("Report period", ["last month", "Q1 2024", "January 2024"])
    if st.button("Generate"):
        md = generate_report(period)
        st.markdown(md, unsafe_allow_html=True)