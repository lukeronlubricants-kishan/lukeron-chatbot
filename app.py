import os
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pricelist_reader import PricelistReader

load_dotenv()

EXCEL_FILE = os.getenv("EXCEL_FILE_PATH", "Lukeron_Pricelist.xlsx")
API_KEY = os.getenv("GEMINI_API_KEY", "")
UPLOAD_PASSWORD = os.getenv("UPLOAD_PASSWORD", "lukeron123")

st.set_page_config(
    page_title="Lukeron Price Assistant",
    page_icon="🛢️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# ── mobile-friendly CSS ───────────────────────────────────────────────────────
st.markdown("""
<style>
    /* mobile font sizes */
    html, body, [class*="css"] { font-size: 16px; }

    /* full-width on small screens */
    .block-container { padding: 1rem 1rem 5rem; max-width: 720px; }

    /* chat bubbles */
    [data-testid="stChatMessage"] { border-radius: 12px; margin-bottom: 8px; }

    /* input bar always visible at bottom */
    [data-testid="stChatInput"] { position: sticky; bottom: 0; }

    /* hide hamburger on mobile for cleaner look */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }

    /* header */
    .lukeron-header {
        text-align: center;
        padding: 0.5rem 0 1rem;
    }
    .lukeron-header h1 { font-size: 1.6rem; margin-bottom: 0.2rem; }
    .lukeron-header p  { font-size: 0.85rem; color: #888; margin: 0; }
</style>
""", unsafe_allow_html=True)

# ── header ────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="lukeron-header">
    <h1>🛢️ Lukeron Price Assistant</h1>
    <p>Ask me anything about our lubricant pricelist</p>
</div>
""", unsafe_allow_html=True)

# ── initialise reader once per session ───────────────────────────────────────
if "reader" not in st.session_state:
    st.session_state.reader = PricelistReader(EXCEL_FILE)
if "messages" not in st.session_state:
    st.session_state.messages = []
if "upload_auth" not in st.session_state:
    st.session_state.upload_auth = False

reader: PricelistReader = st.session_state.reader

# ── sidebar: admin pricelist upload ──────────────────────────────────────────
with st.sidebar:
    st.header("Admin Panel")
    st.info(f"📦 {reader.get_summary()}")

    st.divider()
    st.subheader("Update Pricelist")

    if not st.session_state.upload_auth:
        pwd = st.text_input("Enter admin password", type="password")
        if st.button("Login"):
            if pwd == UPLOAD_PASSWORD:
                st.session_state.upload_auth = True
                st.rerun()
            else:
                st.error("Wrong password")
    else:
        uploaded = st.file_uploader("Upload new Excel pricelist", type=["xlsx", "xls"])
        if uploaded:
            with open(EXCEL_FILE, "wb") as f:
                f.write(uploaded.getbuffer())
            reader.reload()
            st.success("✅ Pricelist updated!")
            st.rerun()

        if st.button("🔄 Reload from disk"):
            reader.reload()
            st.success("Reloaded!")

        if st.button("🔓 Logout"):
            st.session_state.upload_auth = False
            st.rerun()

    st.divider()
    if st.button("🗑️ Clear chat"):
        st.session_state.messages = []
        st.rerun()

# ── chat history ──────────────────────────────────────────────────────────────
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ── suggested questions (shown when chat is empty) ───────────────────────────
if not st.session_state.messages:
    st.markdown("**Try asking:**")
    cols = st.columns(2)
    suggestions = [
        "What is the price of Turbo Power in 1 LTR?",
        "Show all SPL series products",
        "Which oils are available in 210L?",
        "Compare ECO and ECO-NS prices",
    ]
    for i, s in enumerate(suggestions):
        if cols[i % 2].button(s, use_container_width=True):
            st.session_state.messages.append({"role": "user", "content": s})
            st.rerun()

# ── chat input ────────────────────────────────────────────────────────────────
if prompt := st.chat_input("Ask about prices or products…"):
    if not API_KEY:
        st.error("GEMINI_API_KEY not set.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    pricelist_context = reader.get_context()

    system_prompt = f"""You are a helpful price assistant for Lukeron lubricants (India).

You have the current Lukeron pricelist below. Use it to answer all price and product questions.

PRICELIST STRUCTURE:
- Sr.: serial number
- Series: SPL = Special, ECO = Economy, ECO-NS = Economy No-Scratch
- Product Brand Names: the brand/product name
- Product: description of oil type and application
- API: certification grade (e.g. SN, SP, CI-4+)
- SAE: viscosity grade (e.g. 20W40, 10W30)
- Size columns (0.5L to 210L): price in Indian Rupees (₹). "N/A" means not available in that size.

RULES:
- Always include ₹ when quoting prices.
- If a size shows N/A, say it is not available in that size.
- If a product is not in the list, say so clearly.
- When comparing products, show a clear table or list.
- Be concise and friendly.

CURRENT PRICELIST:
{pricelist_context}"""

    history = []
    for msg in st.session_state.messages[:-1]:
        role = "user" if msg["role"] == "user" else "model"
        history.append(types.Content(role=role, parts=[types.Part(text=msg["content"])]))

    client = genai.Client(api_key=API_KEY)

    with st.chat_message("assistant"):
        with st.spinner("Looking up prices…"):
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=history + [types.Content(role="user", parts=[types.Part(text=prompt)])],
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=1024,
                )
            )
            reply = response.text
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
