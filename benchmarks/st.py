import time

import streamlit as st

s = st.session_state
s.setdefault("n", 0)
if st.button("Increment"):
    s.n += 1
st.text(f"Count: {s.n}")

with st.form("name"):
    name = st.text_input("Name").strip()
    if st.form_submit_button("Submit"):
        st.text("Hello " + name if name else "Required")

west = st.checkbox("West")
st.bar_chart(
    {"Month": ["Jan", "Feb", "Mar"], "Sales": [5, 2, 1] if west else [3, 6, 9]},
    x="Month",
    y="Sales",
)

prompt = st.text_input("Demo prompt")


def stream():
    for token in ("Demo ", "reply: ", prompt):
        time.sleep(0.2)
        yield token


if st.button("Send"):
    st.write_stream(stream)

if st.button("Run"):
    bar = st.progress(0)
    for i in range(10):
        time.sleep(0.1)
        bar.progress((i + 1) / 10)

if st.button("Tool"):
    s.pending = True
if s.get("pending"):
    st.text("Run sum([2, 3])?")
    if st.button("Approve"):
        s.pending = False
        st.text(str(sum([2, 3])))
    elif st.button("Cancel"):
        s.pending = False
        st.text("Cancelled")
