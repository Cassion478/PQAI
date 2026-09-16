import streamlit as st

def inject_pqai_theme():
    st.markdown(
        """
        <style>

        /* =====================================================
           GLOBAL
        ===================================================== */

        .stApp {
            background:
                radial-gradient(
                    circle at 80% 0%,
                    rgba(34, 211, 238, 0.055),
                    transparent 28%
                ),
                #0B1020;
        }

        .main .block-container {
            max-width: 1400px;
            padding-top: 2rem;
            padding-bottom: 4rem;
        }

        /* =====================================================
           SIDEBAR
        ===================================================== */

        section[data-testid="stSidebar"] {
            background: #080D19;
            border-right: 1px solid #1E293B;
        }

        section[data-testid="stSidebar"] > div {
            padding-top: 1.5rem;
        }

        /* =====================================================
           HEADINGS
        ===================================================== */

        h1, h2, h3 {
            color: #F8FAFC !important;
            letter-spacing: -0.02em;
        }

        /* =====================================================
           INPUTS
        ===================================================== */

        div[data-baseweb="input"],
        div[data-baseweb="textarea"] {
            background: #111827;
            border: 1px solid #263247;
            border-radius: 12px;
        }

        div[data-baseweb="input"]:focus-within,
        div[data-baseweb="textarea"]:focus-within {
            border-color: #22D3EE;
            box-shadow: 0 0 0 1px rgba(34, 211, 238, 0.18);
        }

        /* =====================================================
           BUTTONS
        ===================================================== */

        .stButton > button {
            border-radius: 10px;
            border: 1px solid #263247;
            background: #111827;
            color: #E2E8F0;
            transition:
                transform 0.15s ease,
                border-color 0.15s ease,
                box-shadow 0.15s ease;
        }

        .stButton > button:hover {
            transform: translateY(-1px);
            border-color: #22D3EE;
            box-shadow:
                0 4px 20px rgba(34, 211, 238, 0.10);
        }

        /* =====================================================
           PAPER CARDS
        ===================================================== */

        .pqai-paper-card {
            background: #111827;
            border: 1px solid #263247;
            border-radius: 14px;
            padding: 1.2rem;
            margin: 0.75rem 0;
            transition:
                transform 0.18s ease,
                border-color 0.18s ease,
                box-shadow 0.18s ease;
        }

        .pqai-paper-card:hover {
            transform: translateY(-2px);
            border-color: rgba(34, 211, 238, 0.55);
            box-shadow:
                0 10px 30px rgba(0, 0, 0, 0.25),
                0 0 20px rgba(34, 211, 238, 0.05);
        }

        .pqai-paper-title {
            font-size: 1.05rem;
            font-weight: 650;
            color: #F8FAFC;
            line-height: 1.4;
            margin-bottom: 0.5rem;
        }

        .pqai-paper-meta {
            color: #94A3B8;
            font-size: 0.85rem;
            margin-bottom: 0.8rem;
        }

        .pqai-paper-abstract {
            color: #CBD5E1;
            font-size: 0.9rem;
            line-height: 1.65;
        }

        /* =====================================================
           TAGS / PILLS
        ===================================================== */

        .pqai-pill {
            display: inline-block;
            padding: 0.22rem 0.55rem;
            margin-right: 0.35rem;
            border-radius: 999px;
            background: rgba(34, 211, 238, 0.08);
            border: 1px solid rgba(34, 211, 238, 0.18);
            color: #67E8F9;
            font-size: 0.72rem;
            font-weight: 600;
        }

        .pqai-pill-purple {
            background: rgba(139, 92, 246, 0.10);
            border-color: rgba(139, 92, 246, 0.20);
            color: #C4B5FD;
        }

        /* =====================================================
           STATUS
        ===================================================== */

        .pqai-status {
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            color: #94A3B8;
            font-size: 0.8rem;
        }

        .pqai-status-dot {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: #34D399;
            box-shadow: 0 0 8px rgba(52, 211, 153, 0.7);
        }

        /* =====================================================
           ANSWER
        ===================================================== */

        .pqai-answer {
            background: rgba(17, 24, 39, 0.72);
            border: 1px solid #263247;
            border-radius: 16px;
            padding: 1.5rem;
            line-height: 1.75;
            margin-bottom: 1.5rem;
        }

        /* =====================================================
           CHAT HISTORY
        ===================================================== */

        .pqai-history-label {
            color: #64748B;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            margin: 1.2rem 0 0.6rem 0;
        }

        /* =====================================================
           DIVIDERS
        ===================================================== */

        hr {
            border-color: #1E293B !important;
        }

        </style>
        """,
        unsafe_allow_html=True,
    )
