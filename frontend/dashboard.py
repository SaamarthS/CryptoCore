"""Launch from the repository root with python -m streamlit run frontend/dashboard.py."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st
from crypto.reference import spn_trace
from host.frame import REFERENCE, SIMULATOR
from host.service import execute

st.set_page_config(page_title="CryptoCore", layout="wide")
st.title("CryptoCore")
st.caption("RVCE · Applied Digital Logic & Computer Organization")
with st.sidebar:
    st.header("Co-processor")
    engine = st.radio("Execution mode", [REFERENCE, SIMULATOR])
    algorithm = st.selectbox("Cipher", ["LFSR", "SPN", "AES-128/GCM"])
    action = st.radio("Operation", ["Encrypt", "Decrypt"], horizontal=True)
    st.caption("LFSR and SPN use one-byte teaching keys. AES-GCM uses a 128-bit key and a fresh random nonce per encryption.")
    default = "000102030405060708090a0b0c0d0e0f" if algorithm == "AES-128/GCM" else "01"
    key_text = st.text_input("Cipher key or seed (hex)", value=default, type="password", key="key_" + algorithm)
    mac_text = ""
    if algorithm != "AES-128/GCM":
        mac_text = st.text_input("HMAC key (64 hex digits)", value=bytes(range(32)).hex(), type="password")
    st.caption("Prefilled values are public demonstration keys.")
left, right = st.columns([1, 1])
with left:
    st.subheader("Input")
    source = st.radio("Source", ["Text", "File"] if action == "Encrypt" else ["File"], horizontal=True)
    if source == "Text":
        data = st.text_area("UTF-8 text", "RVCE").encode()
    else:
        upload = st.file_uploader("Input file")
        data = upload.getvalue() if upload is not None else None
    if data is not None:
        st.caption(f"{len(data):,} bytes · first 32 bytes in hex")
        st.code(data[:32].hex(" ") or "(empty)")
    submit = st.button(action, type="primary", disabled=data is None)
with right:
    st.subheader("Output")
    if submit:
        try:
            with st.spinner("Processing bytes"):
                key = bytes.fromhex(key_text)
                result = execute(data, algorithm, key, bytes.fromhex(mac_text), engine, action == "Decrypt")
            st.success(("GCM tag" if algorithm == "AES-128/GCM" else "HMAC-SHA256") +
                       (" verified" if action == "Decrypt" else " generated"))
            st.caption(f"{engine} · {len(result.payload)} payload bytes · {result.seconds:.3f} s end to end")
            block_size = 16 if algorithm == "AES-128/GCM" else 1
            st.caption(f"{(len(result.payload) + block_size - 1) // block_size} payload blocks of up to {block_size} byte(s)")
            if result.simulation.launches:
                st.metric("Measured rising edges", result.simulation.rising_edges)
                st.caption(f"{result.simulation.launches} simulator launches · {result.simulation.simulator_seconds:.3f} s in simulator processes")
            preview = result.data if action == "Decrypt" else result.payload
            st.code(preview[:32].hex(" ") or "(empty)", language=None)
            st.code(" ".join(f"{b:08b}" for b in preview[:8]) or "(empty)", language=None)
            st.download_button("Download " + ("recovered bytes" if action == "Decrypt" else "encrypted frame"),
                               result.data, "recovered.bin" if action == "Decrypt" else "encrypted.ccr",
                               on_click="ignore")
            if algorithm == "SPN" and result.payload:
                first = result.payload[0] if action == "Decrypt" else data[0]
                with st.expander("First block · software round explanation"):
                    for label, state in spn_trace(first, key[0], action == "Decrypt").items():
                        st.text(f"{label:<20} {state:02X}")
        except (ValueError, RuntimeError, OSError) as error:
            st.error(str(error))
    else:
        st.caption("Run the selected operation to inspect and download the result.")
with st.expander("Datapath and clock sequence"):
    st.graphviz_chart('digraph {rankdir=LR; host [label="Python host"]; input [label="Input registers"]; core [label="Clocked cipher"]; done [label="Result pins"]; host -> input -> core -> done; done -> host;}')
    if algorithm == "LFSR":
        st.write("Load seed and byte. Each of eight rising edges XORs Q0 with the next input bit, shifts both registers, and inserts the feedback bit. Done exposes the byte and continuation state.")
    elif algorithm == "SPN":
        st.write("Load the byte and key. The first edge captures the substituted, permuted and mixed state. The second edge captures final substitution and key mixing. Inverse mode reverses these operations.")
    else:
        st.write("Load and whiten 16 bytes. Ten rising edges update AES state and round key. The last bypasses MixColumns. Python handles counters and GHASH. Each AES block launches one JVM.")
