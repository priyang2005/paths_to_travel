"""
Paths to Travel — AI-Powered Intelligent Tour Planner (Light Edition)
Tagline: Your Journey, Intelligently Planned.

Single-file Streamlit application integrating:
- Light-themed UI with Plus Jakarta Sans & Inter typography and high-contrast text
- Slow 10-second crossfading background slideshow using your 5 provided image URLs
- Lighter, faster, to-the-point Groq AI prompt (exact model: openai/gpt-oss-20b)
- No dynamic image fetching from the web (zero Wikimedia/external image API overhead)
- Pandas-backed budget breakdown & clean 4-tab workspace
- Clean ReportLab downloadable PDF travel plan (in-memory io.BytesIO) + JSON export
- Lightweight context-aware AI follow-up assistant

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import copy
import html
import io
import json
import os
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# Graceful optional import so static checks run even before `pip install groq`
try:
    from groq import Groq
except ImportError:
    Groq = None  # type: ignore


# =============================================================================
# 1. ENVIRONMENT, CONSTANTS & PAGE CONFIG
# =============================================================================
load_dotenv()

st.set_page_config(
    page_title="Paths to Travel",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="expanded",
)

GROQ_MODEL = "openai/gpt-oss-20b"
APP_NAME = "Paths to Travel"
APP_TAGLINE = "Your Journey, Intelligently Planned."
SIDEBAR_TAGLINE = "Your Personal AI Travel Studio"

# Exact 5 background images provided by the user (10s each = 50s smooth loop)
BACKGROUND_IMAGES: List[str] = [
    "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRjGiv9erpXZ8oCc_Ns4nPjWBzW8mvGTEXqInVb7VzH8g&s=10",
    "https://www.tourmyindia.com/blog//wp-content/uploads/2019/02/Wengen-Switzerland.jpg",
    "https://hblimg.mmtcdn.com/content/hubble/img/new_dest_imagemar/mmt/activities/t_ufs/m_Srinagar_4_l_800_1200.jpg",
    "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSIqStzEO2OtX7Ajqe-H3ClwUfu_SHACCCclgOgjUKL04I6kffxQRU15bDR&s=10",
    "https://media.istockphoto.com/id/491391396/photo/venice.jpg?s=612x612&w=0&k=20&c=PPRqUgndF6QDuwnDDiE4Ff_BzKg9rchHbbgeX1sPO50=",
]

# Light theme palette with strong WCAG-friendly text contrast
THEME = {
    "surface": "rgba(255, 255, 255, 0.90)",
    "surface_solid": "#FFFFFF",
    "surface_soft": "rgba(248, 250, 252, 0.92)",
    "sidebar_bg": "rgba(255, 255, 255, 0.94)",
    "accent_primary": "#0D9488",      # Rich teal
    "accent_primary_dark": "#0F766E",
    "accent_secondary": "#0284C7",    # Crisp ocean blue
    "accent_highlight": "#B45309",    # Warm amber
    "text_primary": "#000000",        # Pure bold black ink
    "text_secondary": "#000000",      # Pure bold black body
    "text_muted": "#111827",          # Solid crisp dark ink
    "border": "#CBD5E1",
}

CURRENCY_SYMBOLS = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
}

PDF_CURRENCY_LABELS = {
    "INR": "INR ",
    "USD": "$",
    "EUR": "EUR ",
    "GBP": "GBP ",
}


def get_groq_client() -> Tuple[Optional[Any], Optional[str]]:
    """Safely initialize the Groq client using GROQ_API_KEY from .env."""
    if Groq is None:
        return None, (
            "The `groq` Python package is not installed. "
            "Run `pip install -r requirements.txt` and restart the app."
        )
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key == "your_groq_api_key_here":
        return None, (
            "Missing `GROQ_API_KEY`. Please add your valid Groq API key to `.env` "
            "as `GROQ_API_KEY=your_key_here` and restart the app."
        )
    try:
        return Groq(api_key=api_key), None
    except Exception as exc:
        return None, f"Failed to initialize Groq client: {exc}"


# =============================================================================
# 2. LIGHT-THEME CSS + 10-SECOND SLOW BACKGROUND SLIDESHOW
# =============================================================================
def inject_light_theme_css() -> None:
    """Inject light-themed CSS with the 5-image 10s crossfade background slideshow."""
    slides_html = "\n".join(
        f'<div class="ptt-bg-slide" style="background-image: url(\'{url}\'); '
        f'animation-delay: {idx * 10}s;"></div>'
        for idx, url in enumerate(BACKGROUND_IMAGES)
    )
    st.markdown(
        f"""
        <div class="ptt-bg-slideshow" aria-hidden="true">
            {slides_html}
            <div class="ptt-bg-scrim"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    css = f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

    :root {{
        --accent-primary: {THEME['accent_primary']};
        --accent-primary-dark: {THEME['accent_primary_dark']};
        --accent-secondary: {THEME['accent_secondary']};
        --accent-highlight: {THEME['accent_highlight']};
        --text-primary: {THEME['text_primary']};
        --text-secondary: {THEME['text_secondary']};
        --text-muted: {THEME['text_muted']};
        --border: {THEME['border']};
        color-scheme: light;
    }}

    /* Full-viewport fixed background slideshow (5 images x 10s = 50s loop) */
    .ptt-bg-slideshow {{
        position: fixed;
        inset: 0;
        width: 100vw;
        height: 100vh;
        z-index: 0;
        overflow: hidden;
        pointer-events: none;
        background-color: #E2E8F0;
    }}

    .ptt-bg-slide {{
        position: absolute;
        inset: -2%;
        width: 104%;
        height: 104%;
        background-size: cover;
        background-position: center center;
        background-repeat: no-repeat;
        opacity: 0;
        transform: scale(1.0);
        animation: pttFadeSlide 50s infinite ease-in-out;
        will-change: opacity, transform;
    }}

    /* Each slide holds cleanly for ~10s with smooth 2s fade-in/out */
    @keyframes pttFadeSlide {{
        0%    {{ opacity: 0;   transform: scale(1.00); }}
        4%    {{ opacity: 1;   transform: scale(1.01); }}
        20%   {{ opacity: 1;   transform: scale(1.04); }}
        24%   {{ opacity: 0;   transform: scale(1.05); }}
        100%  {{ opacity: 0;   transform: scale(1.05); }}
    }}

    /* Balanced soft veil so background photos stay scenic without overpowering text */
    .ptt-bg-scrim {{
        position: absolute;
        inset: 0;
        background: linear-gradient(
            180deg,
            rgba(255, 255, 255, 0.40) 0%,
            rgba(248, 250, 252, 0.36) 50%,
            rgba(255, 255, 255, 0.46) 100%
        );
    }}

    /* Keep Streamlit app layer above fixed slideshow */
    html, body, .stApp, [data-testid="stAppViewContainer"] {{
        background: transparent !important;
        color: var(--text-primary) !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }}

    [data-testid="stAppViewContainer"] > .main {{
        position: relative;
        z-index: 1;
        background: transparent !important;
    }}

    [data-testid="stHeader"] {{
        background: rgba(255, 255, 255, 0.80) !important;
        backdrop-filter: blur(10px);
        border-bottom: 1px solid rgba(203, 213, 225, 0.85);
        z-index: 2;
    }}

    [data-testid="stToolbar"] button {{
        color: var(--text-primary) !important;
    }}

    .main .block-container {{
        padding-top: 4.2rem !important;
        padding-bottom: 2.5rem !important;
        max-width: 1180px !important;
    }}

    /* Typography — same font family as previous, high-contrast dark ink */
    h1, h2, h3, h4, h5, h6 {{
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        color: var(--text-primary) !important;
        letter-spacing: -0.015em;
    }}

    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li,
    [data-testid="stMarkdownContainer"] span {{
        color: #000000;
        font-weight: 600;
        line-height: 1.65;
        font-size: 0.96rem;
    }}

    [data-testid="stMarkdownContainer"] strong {{
        color: var(--text-primary) !important;
        font-weight: 600;
    }}

    /* Sidebar — frosted crisp white */
    section[data-testid="stSidebar"],
    section[data-testid="stSidebar"] > div {{
        background: {THEME['sidebar_bg']} !important;
        backdrop-filter: blur(14px);
        border-right: 1px solid #CBD5E1 !important;
        z-index: 3;
    }}

    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
    section[data-testid="stSidebar"] .stMarkdown p {{
        color: #000000 !important;
        font-size: 0.89rem !important;
        font-weight: 700 !important;
    }}

    section[data-testid="stSidebar"] small,
    section[data-testid="stSidebar"] .stCaption {{
        color: #475569 !important;
    }}

    /* Form inputs — crisp light surfaces (overrides Streamlit dark theme wrappers) */
    [data-testid="stTextInput"] div[data-baseweb="input"],
    [data-testid="stTextInput"] div[data-baseweb="base-input"],
    [data-testid="stTextArea"] div[data-baseweb="textarea"],
    [data-testid="stNumberInput"] div[data-baseweb="input"],
    [data-testid="stDateInput"] div[data-baseweb="input"],
    [data-testid="stDateInput"] div[data-baseweb="base-input"],
    [data-testid="stDateInput"] > div > div,
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div {{
        background-color: #FFFFFF !important;
        border-color: #CBD5E1 !important;
        color: #0F172A !important;
    }}

    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stNumberInput"] input,
    [data-testid="stDateInput"] input {{
        background-color: #FFFFFF !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        font-weight: 600 !important;
        border: 1px solid #94A3B8 !important;
        border-radius: 10px !important;
        font-size: 0.92rem !important;
        font-family: 'Inter', sans-serif !important;
    }}

    [data-testid="stTextInput"] input::placeholder,
    [data-testid="stTextArea"] textarea::placeholder,
    [data-testid="stNumberInput"] input::placeholder,
    [data-testid="stDateInput"] input::placeholder {{
        color: #64748B !important;
        -webkit-text-fill-color: #64748B !important;
        opacity: 1 !important;
    }}

    [data-testid="stTextInput"] input:focus,
    [data-testid="stTextArea"] textarea:focus,
    [data-testid="stNumberInput"] input:focus,
    [data-testid="stDateInput"] input:focus {{
        border-color: var(--accent-primary) !important;
        box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.16) !important;
    }}

    [data-testid="stNumberInput"] button {{
        background-color: #F1F5F9 !important;
        color: #0F172A !important;
        border: 1px solid #CBD5E1 !important;
    }}

    [data-testid="stDateInput"] svg {{
        fill: var(--accent-primary) !important;
        color: var(--accent-primary) !important;
    }}

    /* Selectbox & dropdowns */
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div {{
        background-color: #FFFFFF !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 10px !important;
        color: #0F172A !important;
    }}

    [data-testid="stSelectbox"] div[data-baseweb="select"] span,
    [data-testid="stSelectbox"] div[data-baseweb="select"] div {{
        color: #0F172A !important;
    }}

    div[data-baseweb="popover"],
    div[data-baseweb="menu"],
    ul[role="listbox"] {{
        background-color: #FFFFFF !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 10px !important;
        color: #0F172A !important;
        box-shadow: 0 12px 28px rgba(15, 23, 42, 0.14) !important;
    }}

    ul[role="listbox"] li,
    li[role="option"] {{
        background-color: #FFFFFF !important;
        color: #0F172A !important;
    }}

    ul[role="listbox"] li:hover,
    li[role="option"]:hover,
    li[role="option"][aria-selected="true"] {{
        background-color: #CCFBF1 !important;
        color: #0F766E !important;
    }}

    /* Exact User-Requested Date Input & Calendar Styling:
       - Start/End Date input text: BLACK (#000000) on WHITE (#FFFFFF)
       - Calendar popup background: BLACK (#000000)
       - Calendar fonts (month, year, weekdays, dates, arrows): WHITE (#FFFFFF)
       - Selected date: RED box (#DC2626) with crisp WHITE text (#FFFFFF) */

    /* 1. Start Date & End Date input boxes: crisp white with BLACK text */
    html body [data-testid="stDateInput"] div[data-baseweb="input"],
    html body [data-testid="stDateInput"] div[data-baseweb="base-input"],
    html body [data-testid="stDateInput"] > div > div {{
        background-color: #FFFFFF !important;
        border: 1px solid #94A3B8 !important;
        border-radius: 10px !important;
    }}

    html body [data-testid="stDateInput"] input,
    html body [data-testid="stDateInput"] input[type="text"],
    html body [data-testid="stDateInput"] [data-baseweb="input"] input,
    html body [data-testid="stDateInput"] [data-baseweb="base-input"] input {{
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        background-color: #FFFFFF !important;
        opacity: 1 !important;
        font-weight: 700 !important;
        caret-color: #000000 !important;
    }}

    html body [data-testid="stDateInput"] input::placeholder {{
        color: #475569 !important;
        -webkit-text-fill-color: #475569 !important;
        opacity: 1 !important;
    }}

    /* 2. Calendar popup background: VERY VERY LIGHT SEA GREEN (#E6F9F5) */
    html body [data-baseweb="popover"],
    html body [data-baseweb="popover"] > div,
    html body [data-baseweb="popover"] > div > div,
    html body [data-testid="stDateInputPopover"],
    html body [data-testid="stDateInputPopover"] > div,
    html body [data-baseweb="calendar"],
    html body [data-baseweb="calendar"] > div,
    html body [data-baseweb="datepicker"],
    html body [data-baseweb="calendar"] [data-baseweb="calendar-header"],
    html body [data-baseweb="calendar"] [role="dialog"],
    html body [data-baseweb="calendar"] [role="grid"],
    html body [data-baseweb="calendar"] [role="row"],
    html body [data-baseweb="calendar"] [role="rowgroup"] {{
        background-color: #E6F9F5 !important;
        background: #E6F9F5 !important;
        color: #000000 !important;
    }}

    html body [data-baseweb="calendar"] {{
        border: 1px solid #99E2D2 !important;
        border-radius: 14px !important;
        padding: 10px !important;
        box-shadow: 0 16px 36px rgba(15, 23, 42, 0.20) !important;
    }}

    /* 3. Calendar header (Month, Year, Arrows): bold pure BLACK text */
    html body [data-baseweb="calendar"] button,
    html body [data-baseweb="calendar"] select,
    html body [data-baseweb="calendar"] [data-id="monthYearSelectButton"],
    html body [data-baseweb="calendar"] [data-id="monthYearSelectButton"] *,
    html body [data-baseweb="calendar"] [aria-label*="month"],
    html body [data-baseweb="calendar"] [aria-label*="year"],
    html body [data-baseweb="calendar"] [role="columnheader"],
    html body [data-baseweb="calendar"] [role="columnheader"] * {{
        background-color: #E6F9F5 !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        font-weight: 800 !important;
    }}

    html body [data-baseweb="calendar"] svg {{
        fill: #000000 !important;
        color: #000000 !important;
    }}

    /* 4. Calendar dates: bold pure BLACK text on very light sea green */
    html body [data-baseweb="calendar"] [role="gridcell"],
    html body [data-baseweb="calendar"] [role="gridcell"] > div,
    html body [data-baseweb="calendar"] [role="gridcell"] span,
    html body [data-baseweb="calendar"] [role="gridcell"] button,
    html body [data-testid="stDateInputPopover"] button,
    html body [data-testid="stDateInputPopover"] td,
    html body [data-testid="stDateInputPopover"] th,
    html body [data-testid="stDateInputPopover"] span {{
        background-color: #E6F9F5 !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        font-weight: 800 !important;
        opacity: 1 !important;
        border-radius: 8px !important;
    }}

    /* Hover state on calendar day */
    html body [data-baseweb="calendar"] [role="gridcell"]:hover,
    html body [data-baseweb="calendar"] [role="gridcell"]:hover * {{
        background-color: #B2EDE0 !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
    }}

    /* 5. Selected date: RED box (#DC2626) with bold WHITE visible font */
    html body [data-baseweb="calendar"] [role="gridcell"][aria-selected="true"],
    html body [data-baseweb="calendar"] [role="gridcell"][aria-selected="true"] > div,
    html body [data-baseweb="calendar"] [role="gridcell"][aria-selected="true"] span,
    html body [data-baseweb="calendar"] [role="gridcell"][aria-selected="true"] button,
    html body [data-baseweb="calendar"] [aria-selected="true"],
    html body [data-baseweb="calendar"] [aria-selected="true"] *,
    html body [data-testid="stDateInputPopover"] [aria-selected="true"],
    html body [data-testid="stDateInputPopover"] [aria-selected="true"] * {{
        background-color: #DC2626 !important;
        background: #DC2626 !important;
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        font-weight: 800 !important;
        border: 2px solid #B91C1C !important;
        border-radius: 8px !important;
    }}

    /* Disabled / outside-month dates: readable muted slate on light sea green */
    html body [data-baseweb="calendar"] [role="gridcell"][aria-disabled="true"],
    html body [data-baseweb="calendar"] [role="gridcell"][aria-disabled="true"] * {{
        background-color: #E6F9F5 !important;
        color: #64748B !important;
        -webkit-text-fill-color: #64748B !important;
        opacity: 0.85 !important;
        font-weight: 600 !important;
    }}

    /* Selectbox dropdown menus stay crisp light with black text */
    html body [data-testid="stSelectbox"] div[data-baseweb="select"],
    html body [data-testid="stSelectbox"] div[data-baseweb="select"] > div,
    html body [data-testid="stSelectbox"] div[data-baseweb="select"] > div > div,
    html body [data-testid="stSelectbox"] div[data-baseweb="select"] span {{
        background-color: #FFFFFF !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
    }}

    html body [data-testid="stSelectbox"] svg {{
        fill: #000000 !important;
        color: #000000 !important;
    }}

    html body [data-baseweb="popover"] ul,
    html body [data-baseweb="popover"] li,
    html body [data-baseweb="popover"] li * {{
        background-color: #FFFFFF !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
    }}

    html body [data-baseweb="popover"] li:hover,
    html body [data-baseweb="popover"] li:hover *,
    html body [data-baseweb="popover"] li[aria-selected="true"],
    html body [data-baseweb="popover"] li[aria-selected="true"] * {{
        background-color: #CCFBF1 !important;
        color: #0F766E !important;
        -webkit-text-fill-color: #0F766E !important;
    }}

    /* Buttons */
    .stButton > button,
    .stFormSubmitButton > button,
    .stDownloadButton > button {{
        border-radius: 10px !important;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        font-weight: 600 !important;
        font-size: 0.92rem !important;
        padding: 0.58rem 1.15rem !important;
        border: 1px solid #CBD5E1 !important;
        background-color: rgba(255, 255, 255, 0.95) !important;
        color: #0F172A !important;
        transition: all 0.18s ease !important;
    }}

    .stButton > button:hover,
    .stDownloadButton > button:hover {{
        border-color: var(--accent-primary) !important;
        color: var(--accent-primary-dark) !important;
        transform: translateY(-1px);
    }}

    .stButton > button[kind="primary"],
    .stFormSubmitButton > button[kind="primary"],
    .stDownloadButton > button[kind="primary"] {{
        background: linear-gradient(135deg, #0D9488 0%, #0F766E 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
        font-weight: 700 !important;
        box-shadow: 0 6px 18px rgba(13, 148, 136, 0.28) !important;
    }}

    .stButton > button[kind="primary"] p,
    .stFormSubmitButton > button[kind="primary"] p,
    .stDownloadButton > button[kind="primary"] p {{
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }}

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {{
        gap: 6px;
        background-color: rgba(255, 255, 255, 0.88) !important;
        backdrop-filter: blur(8px);
        padding: 6px !important;
        border-radius: 12px !important;
        border: 1px solid #CBD5E1 !important;
        flex-wrap: wrap;
    }}

    .stTabs [data-baseweb="tab"] {{
        color: #334155 !important;
        font-weight: 600 !important;
        border-radius: 8px !important;
        padding: 8px 16px !important;
        font-size: 0.9rem !important;
    }}

    .stTabs [aria-selected="true"] {{
        background-color: #CCFBF1 !important;
        color: #0F766E !important;
    }}

    .stTabs [data-baseweb="tab-highlight"] {{
        background-color: #0D9488 !important;
    }}

    /* Expanders */
    [data-testid="stExpander"] {{
        background-color: rgba(255, 255, 255, 0.93) !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 12px !important;
        margin-bottom: 0.85rem !important;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
    }}

    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary span,
    [data-testid="stExpander"] summary p {{
        color: #0F172A !important;
        font-weight: 600 !important;
        background-color: transparent !important;
    }}

    [data-testid="stExpander"] [data-testid="stExpanderDetails"] {{
        border-top: 1px solid #E2E8F0 !important;
        padding: 1rem 1.15rem !important;
        background-color: rgba(248, 250, 252, 0.94) !important;
    }}

    /* Metrics */
    [data-testid="stMetric"] {{
        background-color: rgba(255, 255, 255, 0.92) !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 12px !important;
        padding: 1rem 1.1rem !important;
        box-shadow: 0 4px 16px rgba(15, 23, 42, 0.06);
    }}

    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] p {{
        color: #475569 !important;
        font-size: 0.8rem !important;
        font-weight: 700 !important;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}

    [data-testid="stMetricValue"] {{
        color: #000000 !important;
        font-family: 'Plus Jakarta Sans', sans-serif !important;
        font-size: 1.45rem !important;
        font-weight: 800 !important;
    }}

    /* Chat messages */
    [data-testid="stChatMessage"] {{
        background-color: rgba(255, 255, 255, 0.94) !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 14px !important;
        padding: 0.9rem 1.15rem !important;
        margin-bottom: 0.75rem !important;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
    }}

    [data-testid="stChatMessage"] p,
    [data-testid="stChatMessage"] li {{
        color: #0F172A !important;
    }}

    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {{
        border-left: 4px solid #0284C7 !important;
        background-color: rgba(240, 249, 255, 0.95) !important;
    }}

    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {{
        border-left: 4px solid #0D9488 !important;
    }}

    [data-testid="stChatInput"] textarea {{
        background-color: #FFFFFF !important;
        color: #000000 !important;
        -webkit-text-fill-color: #000000 !important;
        font-weight: 600 !important;
        border: 1px solid #94A3B8 !important;
        border-radius: 12px !important;
    }}

    /* Frosted card components */
    .ptt-sidebar-brand {{
        padding: 0.3rem 0 0.95rem 0;
        border-bottom: 1px solid #E2E8F0;
        margin-bottom: 0.95rem;
    }}

    .ptt-sidebar-logo {{
        display: flex;
        align-items: center;
        gap: 10px;
    }}

    .ptt-logo-badge {{
        width: 40px;
        height: 40px;
        border-radius: 12px;
        background: linear-gradient(135deg, #0D9488 0%, #0284C7 100%);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.25rem;
        box-shadow: 0 6px 16px rgba(13, 148, 136, 0.28);
    }}

    .ptt-brand-title {{
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 1.2rem;
        font-weight: 800;
        color: #000000;
        margin: 0;
        line-height: 1.15;
    }}

    .ptt-brand-sub {{
        font-size: 0.78rem;
        color: #0F766E;
        margin: 2px 0 0 0;
        font-weight: 600;
    }}

    .ptt-section-label {{
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 0.74rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.09em;
        color: #0284C7;
        margin: 1rem 0 0.45rem 0;
    }}

    .ptt-hero {{
        background: rgba(255, 255, 255, 0.68);
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
        border: 1px solid rgba(255, 255, 255, 0.85);
        border-radius: 20px;
        padding: 2.2rem 2.4rem;
        margin-bottom: 1.25rem;
        box-shadow: 0 12px 32px rgba(15, 23, 42, 0.14);
    }}

    .ptt-hero-pill {{
        display: inline-block;
        padding: 5px 12px;
        border-radius: 999px;
        background: #CCFBF1;
        border: 1px solid #5EEAD4;
        color: #0F766E;
        font-size: 0.76rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        margin-bottom: 0.9rem;
    }}

    .ptt-hero h1, .ptt-hero-title {{
        font-family: 'Plus Jakarta Sans', sans-serif !important;
        font-size: 2.45rem !important;
        font-weight: 800 !important;
        line-height: 1.18 !important;
        color: #000000 !important;
        margin: 0 0 0.75rem 0 !important;
        text-shadow: 0 1px 0 rgba(255, 255, 255, 0.6);
    }}

    .ptt-hero p {{
        font-size: 1.06rem;
        font-weight: 600;
        color: #000000;
        max-width: 650px;
        margin: 0;
        line-height: 1.65;
    }}

    .ptt-feature-card {{
        background: rgba(255, 255, 255, 0.72);
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
        border: 1px solid rgba(255, 255, 255, 0.88);
        border-radius: 16px;
        padding: 1.2rem 1.15rem;
        height: 100%;
        box-shadow: 0 8px 22px rgba(15, 23, 42, 0.12);
        transition: transform 0.2s ease, border-color 0.2s ease;
    }}

    .ptt-feature-card:hover {{
        transform: translateY(-3px);
        border-color: #0D9488;
    }}

    .ptt-feature-icon {{
        font-size: 1.55rem;
        margin-bottom: 0.65rem;
    }}

    .ptt-feature-title {{
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 1.02rem;
        font-weight: 700;
        color: #000000;
        font-weight: 800;
        margin: 0 0 0.35rem 0;
    }}

    .ptt-feature-desc {{
        font-size: 0.89rem;
        font-weight: 600;
        color: #000000;
        line-height: 1.55;
        margin: 0;
    }}

    .ptt-card {{
        background: rgba(255, 255, 255, 0.92);
        backdrop-filter: blur(10px);
        border: 1px solid #CBD5E1;
        border-radius: 14px;
        padding: 1.2rem 1.4rem;
        margin-bottom: 0.95rem;
        box-shadow: 0 6px 20px rgba(15, 23, 42, 0.06);
    }}

    .ptt-card-teal {{ border-left: 4px solid #0D9488; }}
    .ptt-card-blue {{ border-left: 4px solid #0284C7; }}
    .ptt-card-amber {{ border-left: 4px solid #D97706; }}

    .ptt-card h4 {{
        margin: 0 0 0.45rem 0 !important;
        font-size: 1.04rem !important;
        color: #0F172A !important;
    }}

    .ptt-card p, .ptt-card li {{
        color: #000000 !important;
        font-weight: 600 !important;
        font-size: 0.93rem !important;
        line-height: 1.6 !important;
    }}

    .ptt-slot-badge {{
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        margin-bottom: 0.45rem;
    }}

    .ptt-morning {{ background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; }}
    .ptt-afternoon {{ background: #E0F2FE; color: #075985; border: 1px solid #7DD3FC; }}
    .ptt-evening {{ background: #CCFBF1; color: #115E59; border: 1px solid #5EEAD4; }}

    .ptt-tag {{
        display: inline-block;
        padding: 3px 9px;
        border-radius: 6px;
        font-size: 0.78rem;
        font-weight: 600;
        background: #F1F5F9;
        color: #334155;
        border: 1px solid #CBD5E1;
        margin: 0 6px 6px 0;
    }}

    .ptt-summary-banner {{
        background: rgba(255, 255, 255, 0.92);
        backdrop-filter: blur(14px);
        border: 1px solid #CBD5E1;
        border-radius: 18px;
        padding: 1.6rem 1.8rem;
        margin-bottom: 1.2rem;
        box-shadow: 0 12px 32px rgba(15, 23, 42, 0.09);
    }}

    .ptt-footer {{
        text-align: center;
        color: #000000;
        font-weight: 600;
        background: rgba(255, 255, 255, 0.72);
        backdrop-filter: blur(8px);
        border: 1px solid #CBD5E1;
        border-radius: 12px;
        font-size: 0.82rem;
        padding: 0.9rem 1rem;
        margin-top: 2rem;
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


# =============================================================================
# 3. INPUT VALIDATION
# =============================================================================
def validate_trip_inputs(params: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Validate user trip configuration inputs."""
    errors: List[str] = []
    warnings: List[str] = []

    if len(str(params.get("destination", "")).strip()) < 2:
        errors.append("Please enter a valid destination (at least 2 characters).")

    start_date = params.get("start_date")
    end_date = params.get("end_date")
    today = date.today()
    if not isinstance(start_date, date) or not isinstance(end_date, date):
        errors.append("Please select valid start and end dates.")
    else:
        if start_date < today:
            errors.append(f"Start date cannot be in the past ({today.strftime('%d %b %Y')} or later).")
        if end_date <= start_date:
            errors.append("End date must be after the start date.")
        else:
            days = (end_date - start_date).days + 1
            if days > 14:
                warnings.append(
                    f"You selected {days} days. Concise plans up to 14 days generate fastest on Groq."
                )

    try:
        if int(params.get("travellers", 0)) <= 0:
            errors.append("Number of travellers must be at least 1.")
    except (ValueError, TypeError):
        errors.append("Number of travellers must be a positive number.")

    try:
        if float(params.get("total_budget", 0)) < 0:
            errors.append("Total budget cannot be negative.")
    except (ValueError, TypeError):
        errors.append("Budget must be a valid numeric value.")

    return errors, warnings


# =============================================================================
# 4. BUDGET ENGINE (PANDAS)
# =============================================================================
def parse_amount(value: Any) -> float:
    """Safely convert numbers or currency strings into a non-negative float."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    match = re.search(r"[\d,]+(?:\.\d+)?", str(value))
    if not match:
        return 0.0
    try:
        return max(0.0, float(match.group(0).replace(",", "")))
    except ValueError:
        return 0.0


def format_money(amount: float, currency: str = "INR", pdf_safe: bool = False) -> str:
    symbol = (
        PDF_CURRENCY_LABELS.get(currency, f"{currency} ")
        if pdf_safe
        else CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    )
    return f"{symbol}{amount:,.0f}"


def calculate_budget_metrics(
    plan: Dict[str, Any],
    user_budget: float,
    travellers: int,
    duration_days: int,
    currency: str,
) -> Dict[str, Any]:
    """Compute concise, consistent budget KPIs and DataFrame."""
    block = plan.get("budget", {}) or {}
    items = block.get("items", []) or []

    rows = []
    total = 0.0
    for item in items:
        if not isinstance(item, dict):
            continue
        amt = parse_amount(item.get("estimated_cost", 0))
        total += amt
        rows.append(
            {
                "Category": str(item.get("category", "Misc")),
                "Estimated Cost": amt,
                "Notes": str(item.get("notes", "Estimated")),
            }
        )

    if not rows:
        base = max(float(user_budget or 0), 0.0)
        for cat, w in [
            ("Transportation", 0.25),
            ("Accommodation", 0.30),
            ("Food & Dining", 0.20),
            ("Activities", 0.12),
            ("Local Transit", 0.08),
            ("Buffer", 0.05),
        ]:
            amt = round(base * w, 0)
            total += amt
            rows.append({"Category": cat, "Estimated Cost": amt, "Notes": "Fallback estimate"})

    safe_t = max(int(travellers or 1), 1)
    safe_d = max(int(duration_days or 1), 1)
    remaining = float(user_budget or 0) - total
    util = (total / float(user_budget)) * 100.0 if user_budget and user_budget > 0 else 0.0

    df = pd.DataFrame(rows)
    df["Share (%)"] = df["Estimated Cost"].apply(
        lambda x: round((x / total * 100.0), 1) if total > 0 else 0.0
    )
    df["Formatted Cost"] = df["Estimated Cost"].apply(lambda x: format_money(x, currency))

    return {
        "currency": currency,
        "user_budget": float(user_budget or 0),
        "total_estimated": total,
        "per_person": total / safe_t,
        "daily_average": total / safe_d,
        "remaining": remaining,
        "utilization_pct": util,
        "is_over_budget": (user_budget > 0 and remaining < 0),
        "df": df,
        "saving_tips": block.get("saving_tips", []) or [],
    }


# =============================================================================
# 5. JSON PARSING & LIGHTWEIGHT GROQ AI ENGINE (MODEL: openai/gpt-oss-20b)
# =============================================================================
def extract_and_parse_json(raw_text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Robustly parse JSON from an LLM response (handles code fences & trailing commas)."""
    if not raw_text or not raw_text.strip():
        return None, "The AI returned an empty response."
    text = raw_text.strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed, None
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        try:
            parsed = json.loads(fenced.group(1))
            if isinstance(parsed, dict):
                return parsed, None
        except json.JSONDecodeError:
            text = fenced.group(1)

    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        repaired = re.sub(r",\s*([}\]])", r"\1", text[start : end + 1])
        try:
            parsed = json.loads(repaired)
            if isinstance(parsed, dict):
                return parsed, None
        except json.JSONDecodeError as exc:
            return None, f"Malformed JSON from AI: {exc}"

    return None, "Could not locate valid JSON in the AI response."


def build_concise_prompt(params: Dict[str, Any]) -> Tuple[str, str]:
    """Compact, to-the-point prompt designed to reduce Groq API load and latency."""
    start_date: date = params["start_date"]
    end_date: date = params["end_date"]
    duration = (end_date - start_date).days + 1
    currency = params.get("currency", "INR")
    sym = CURRENCY_SYMBOLS.get(currency, currency)

    system_prompt = (
        "You are a concise, practical travel planner for 'Paths to Travel'. "
        "Keep every entry short, crisp, and actionable. Return ONLY valid JSON — no extra prose. "
        "Mark all costs/timings as estimates; never invent live bookings or fake emergency numbers."
    )

    user_prompt = f"""
Plan a concise, practical trip in STRICT JSON:
- Destination: {params['destination']}
- From: {params.get('starting_location') or 'Not specified'}
- Dates: {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')} ({duration} days)
- Travellers: {params['travellers']} ({params['travelling_with']})
- Style: {params['travel_style']} | Stay: {params['accommodation_pref']} | Transit: {params['transport_pref']}
- Budget: {sym}{params['total_budget']:,.0f} ({currency})
- Diet: {params.get('dietary_pref') or 'Any'} | Mobility: {params.get('accessibility') or 'Standard'}
- Interests/Notes: {params.get('special_interests') or ''} {params.get('places_to_visit') or ''} {params.get('additional_instructions') or ''}
- Avoid: {params.get('places_to_avoid') or 'None'}

Return ONLY this compact JSON structure (all costs plain numbers in {currency}):
{{
  "trip_title": "Short catchy title",
  "summary": "2-sentence overview of the trip and best pacing tip.",
  "weather_note": "1-sentence seasonal weather note.",
  "highlights": ["3-5 crisp highlights"],
  "days": [
    {{
      "day": 1,
      "date": "{start_date.strftime('%Y-%m-%d')}",
      "theme": "Short area theme",
      "morning": "1-2 concise sentences (place, timing, est. fee)",
      "afternoon": "1-2 concise sentences (place, timing, est. fee)",
      "evening": "1-2 concise sentences (place, timing, est. fee)",
      "meals": "Short Breakfast / Lunch / Dinner suggestion",
      "day_cost": 0,
      "backup_plan": "Short indoor/rain alternative"
    }}
  ],
  "transport": {{
    "how_to_reach": "1-2 concise sentences",
    "local_options": ["2-3 short tips"]
  }},
  "stays": [
    {{"tier": "Budget/Mid-Range/Premium", "area": "Area name", "type": "Property type", "est_nightly": 0}}
  ],
  "food": {{
    "must_try": ["4-5 local dishes respecting diet"],
    "tips": "1-2 sentences on where/how to eat smartly"
  }},
  "budget": {{
    "items": [
      {{"category": "Transportation", "estimated_cost": 0, "notes": "Intercity estimate"}},
      {{"category": "Accommodation", "estimated_cost": 0, "notes": "{max(duration - 1, 1)} night(s)"}},
      {{"category": "Food & Dining", "estimated_cost": 0, "notes": "Daily meals"}},
      {{"category": "Attractions", "estimated_cost": 0, "notes": "Tickets & activities"}},
      {{"category": "Local Transit", "estimated_cost": 0, "notes": "City travel"}},
      {{"category": "Emergency Buffer", "estimated_cost": 0, "notes": "Contingency"}}
    ],
    "saving_tips": ["2-3 crisp tips"]
  }},
  "packing": ["6-8 essential items"],
  "safety_tips": ["4-5 practical tips"],
  "booking_checklist": ["4-5 key pre-trip bookings"]
}}
Include all {duration} days concisely.
""".strip()
    return system_prompt, user_prompt


def _call_groq(client: Any, messages: List[Dict[str, str]], max_tokens: int = 3200, temperature: float = 0.4) -> Tuple[Optional[str], Optional[str]]:
    try:
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if not resp or not getattr(resp, "choices", None):
            return None, "Groq API returned an empty response."
        content = resp.choices[0].message.content
        if not content:
            return None, "Groq API returned blank content."
        return content, None
    except Exception as exc:
        low = str(exc).lower()
        if "rate" in low or "429" in low or "overload" in low:
            return None, "Groq API is currently busy/rate-limited. Please wait a few seconds and try again."
        if "auth" in low or "401" in low or "api key" in low:
            return None, "Invalid `GROQ_API_KEY`. Please check your `.env` file."
        return None, f"Groq API error: {exc}"


def normalize_plan(data: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    start_date: date = params["start_date"]
    end_date: date = params["end_date"]
    duration = (end_date - start_date).days + 1

    out = copy.deepcopy(data) if isinstance(data, dict) else {}
    out.setdefault("trip_title", f"{params['destination']} — {duration}-Day Plan")
    out.setdefault("summary", "")
    out.setdefault("weather_note", "")
    out.setdefault("highlights", [])
    out.setdefault("days", [])
    out.setdefault("transport", {"how_to_reach": "", "local_options": []})
    out.setdefault("stays", [])
    out.setdefault("food", {"must_try": [], "tips": ""})
    out.setdefault("budget", {"items": [], "saving_tips": []})
    out.setdefault("packing", [])
    out.setdefault("safety_tips", [])
    out.setdefault("booking_checklist", [])

    out["metadata"] = {
        "destination": params["destination"],
        "starting_location": params.get("starting_location", ""),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "duration_days": duration,
        "travellers": int(params["travellers"]),
        "travelling_with": params["travelling_with"],
        "travel_style": params["travel_style"],
        "currency": params["currency"],
        "total_budget": float(params["total_budget"]),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "model": GROQ_MODEL,
    }
    return out


def generate_travel_plan(params: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    client, err = get_groq_client()
    if err or client is None:
        return None, err

    sys_p, usr_p = build_concise_prompt(params)
    raw, call_err = _call_groq(
        client,
        [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}],
        max_tokens=3200,
        temperature=0.4,
    )
    if call_err or not raw:
        return None, call_err

    parsed, parse_err = extract_and_parse_json(raw)
    if parse_err or parsed is None:
        return None, f"Could not parse AI response as JSON: {parse_err}"
    return normalize_plan(parsed, params), None


def handle_chat_followup(user_query: str, plan: Dict[str, Any]) -> Tuple[str, Optional[Dict[str, Any]], Optional[str]]:
    """Lightweight follow-up assistant that answers briefly or updates the plan JSON."""
    client, err = get_groq_client()
    if err or client is None:
        return "", None, err

    sys_p = (
        "You are a concise travel assistant for 'Paths to Travel'. "
        'Return ONLY valid JSON: {"reply": "short helpful answer", "update_plan": false, "updated_plan": null}. '
        "If the user asks to modify the trip (cheaper, swap day, diet, add day), set update_plan=true "
        "and return the updated concise plan JSON in updated_plan."
    )
    usr_p = f"CURRENT PLAN:\n{json.dumps(plan, ensure_ascii=False)[:9000]}\n\nUSER:\n{user_query}"
    raw, call_err = _call_groq(
        client,
        [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}],
        max_tokens=3000,
        temperature=0.35,
    )
    if call_err or not raw:
        return "", None, call_err

    parsed, parse_err = extract_and_parse_json(raw)
    if parse_err or not parsed:
        return raw.strip(), None, None

    reply = str(parsed.get("reply", "Done!")).strip()
    updated = None
    if parsed.get("update_plan") and isinstance(parsed.get("updated_plan"), dict):
        updated = parsed["updated_plan"]
        updated["metadata"] = copy.deepcopy(plan.get("metadata", {}))
        if isinstance(updated.get("days"), list) and updated["days"]:
            updated["metadata"]["duration_days"] = len(updated["days"])
    return reply, updated, None


# =============================================================================
# 6. LIGHT-THEMED, CLEAN REPORTLAB PDF GENERATOR (IN-MEMORY)
# =============================================================================
def _pdf_safe(text: Any) -> str:
    if text is None:
        return ""
    s = str(text)
    for old, new in [
        ("₹", "INR "), ("€", "EUR "), ("£", "GBP "),
        ("—", " - "), ("–", " - "), ("’", "'"), ("‘", "'"),
        ("“", '"'), ("”", '"'), ("•", "-"), ("→", "->"),
        ("✓", "[x]"), ("★", "*"), ("\u00a0", " "),
    ]:
        s = s.replace(old, new)
    return html.escape(s.encode("latin-1", errors="ignore").decode("latin-1").strip())


def generate_travel_pdf(plan: Dict[str, Any], budget_metrics: Dict[str, Any]) -> bytes:
    """Create a crisp, light-themed, to-the-point travel plan PDF in memory."""
    buf = io.BytesIO()
    page_w, page_h = A4
    margin_x = 16 * mm
    content_w = page_w - 2 * margin_x

    meta = plan.get("metadata", {})
    currency = meta.get("currency", "INR")
    destination = _pdf_safe(meta.get("destination", "Trip"))
    title = _pdf_safe(plan.get("trip_title", f"{destination} Travel Plan"))

    c_ink = colors.HexColor("#0F172A")
    c_body = colors.HexColor("#334155")
    c_muted = colors.HexColor("#64748B")
    c_teal = colors.HexColor("#0D9488")
    c_teal_light = colors.HexColor("#CCFBF1")
    c_border = colors.HexColor("#CBD5E1")
    c_alt = colors.HexColor("#F8FAFC")
    c_white = colors.HexColor("#FFFFFF")

    def draw_chrome(canvas, doc):
        canvas.saveState()
        # Top teal accent stripe
        canvas.setFillColor(c_teal)
        canvas.rect(0, page_h - 6, page_w, 6, fill=1, stroke=0)
        if doc.page > 1:
            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(c_teal)
            canvas.drawString(margin_x, page_h - 22, "PATHS TO TRAVEL")
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(c_muted)
            canvas.drawRightString(page_w - margin_x, page_h - 22, destination[:44])
        # Footer
        canvas.setStrokeColor(c_border)
        canvas.setLineWidth(0.5)
        canvas.line(margin_x, 28, page_w - margin_x, 28)
        canvas.setFont("Helvetica", 7.8)
        canvas.setFillColor(c_muted)
        canvas.drawString(margin_x, 15, f"{APP_NAME}  |  Estimates Only - Verify Live Bookings")
        canvas.drawRightString(page_w - margin_x, 15, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=18 * mm,
        bottomMargin=16 * mm,
        title=f"Paths to Travel - {destination}",
    )

    styles = getSampleStyleSheet()
    s_brand = ParagraphStyle("B", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9.5, textColor=c_teal, spaceAfter=4)
    s_title = ParagraphStyle("T", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=c_ink, alignment=TA_LEFT, spaceAfter=4)
    s_sub = ParagraphStyle("S", parent=styles["Normal"], fontName="Helvetica", fontSize=10, leading=14, textColor=c_muted, spaceAfter=10)
    s_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=c_ink, spaceBefore=12, spaceAfter=4, keepWithNext=True)
    s_body = ParagraphStyle("Bd", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=13, textColor=c_body, spaceAfter=4)
    s_small = ParagraphStyle("Sm", parent=styles["Normal"], fontName="Helvetica", fontSize=8.3, leading=11.5, textColor=c_body)
    s_head = ParagraphStyle("Hd", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8.3, leading=11, textColor=c_white)
    s_bullet = ParagraphStyle("Bu", parent=styles["Normal"], fontName="Helvetica", fontSize=8.8, leading=12.5, textColor=c_body, leftIndent=11, firstLineIndent=-6, spaceAfter=2)

    story: List[Any] = []

    # Header block
    story.append(Paragraph("PATHS TO TRAVEL  |  AI TRAVEL PLAN", s_brand))
    story.append(Paragraph(title, s_title))
    story.append(
        Paragraph(
            f"{_pdf_safe(meta.get('start_date', ''))} to {_pdf_safe(meta.get('end_date', ''))}  |  "
            f"{meta.get('travellers', 1)} Traveller(s) ({_pdf_safe(meta.get('travelling_with', ''))})  |  "
            f"{_pdf_safe(meta.get('travel_style', ''))}",
            s_sub,
        )
    )

    # KPI summary strip
    kpis = [
        [
            Paragraph(f"<b><font color='#0F766E'>DESTINATION</font></b><br/>{destination}", s_small),
            Paragraph(f"<b><font color='#0F766E'>DURATION</font></b><br/>{meta.get('duration_days', 1)} Days", s_small),
            Paragraph(f"<b><font color='#0F766E'>EST. TOTAL</font></b><br/>{_pdf_safe(format_money(budget_metrics['total_estimated'], currency, pdf_safe=True))}", s_small),
            Paragraph(f"<b><font color='#0F766E'>PER PERSON</font></b><br/>{_pdf_safe(format_money(budget_metrics['per_person'], currency, pdf_safe=True))}", s_small),
        ]
    ]
    story.append(
        Table(
            kpis,
            colWidths=[content_w / 4] * 4,
            style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), c_teal_light),
                ("BOX", (0, 0), (-1, -1), 0.7, c_teal),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, c_border),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ]),
        )
    )
    story.append(Spacer(1, 10))

    if plan.get("summary"):
        story.append(Paragraph(_pdf_safe(plan["summary"]), s_body))
    if plan.get("weather_note"):
        story.append(Paragraph(f"<b>Weather Note:</b> {_pdf_safe(plan['weather_note'])}", s_body))

    if plan.get("highlights"):
        story.append(Paragraph("Highlights", s_h2))
        story.append(HRFlowable(width="100%", thickness=1, color=c_teal, spaceAfter=5))
        for h in plan["highlights"]:
            story.append(Paragraph(f"- {_pdf_safe(h)}", s_bullet))

    # Day-by-Day Itinerary
    story.append(Paragraph("Day-by-Day Itinerary", s_h2))
    story.append(HRFlowable(width="100%", thickness=1, color=c_teal, spaceAfter=5))

    d_rows = [[
        Paragraph("Day", s_head),
        Paragraph("Morning / Afternoon / Evening", s_head),
        Paragraph("Meals & Backup", s_head),
        Paragraph("Est. Cost", s_head),
    ]]
    for d in plan.get("days", []):
        if not isinstance(d, dict):
            continue
        sched = (
            f"<b>Morning:</b> {_pdf_safe(d.get('morning', '-'))}<br/>"
            f"<b>Afternoon:</b> {_pdf_safe(d.get('afternoon', '-'))}<br/>"
            f"<b>Evening:</b> {_pdf_safe(d.get('evening', '-'))}"
        )
        extras = (
            f"<b>Meals:</b> {_pdf_safe(d.get('meals', '-'))}<br/>"
            f"<b>Rain Backup:</b> {_pdf_safe(d.get('backup_plan', '-'))}"
        )
        dc = format_money(parse_amount(d.get("day_cost", 0)), currency, pdf_safe=True)
        d_rows.append([
            Paragraph(f"<b>Day {d.get('day', '?')}</b><br/>{_pdf_safe(d.get('date', ''))}<br/><i>{_pdf_safe(d.get('theme', ''))}</i>", s_small),
            Paragraph(sched, s_small),
            Paragraph(extras, s_small),
            Paragraph(_pdf_safe(dc), s_small),
        ])

    story.append(
        Table(
            d_rows,
            colWidths=[content_w * 0.16, content_w * 0.44, content_w * 0.27, content_w * 0.13],
            repeatRows=1,
            style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), c_ink),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [c_white, c_alt]),
                ("GRID", (0, 0), (-1, -1), 0.45, c_border),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]),
        )
    )

    # Budget Breakdown
    story.append(Paragraph("Estimated Budget Breakdown", s_h2))
    story.append(HRFlowable(width="100%", thickness=1, color=c_teal, spaceAfter=5))
    b_rows = [[
        Paragraph("Category", s_head),
        Paragraph("Estimated Cost", s_head),
        Paragraph("Share %", s_head),
        Paragraph("Notes", s_head),
    ]]
    for _, r in budget_metrics["df"].iterrows():
        b_rows.append([
            Paragraph(f"<b>{_pdf_safe(r['Category'])}</b>", s_small),
            Paragraph(_pdf_safe(format_money(float(r["Estimated Cost"]), currency, pdf_safe=True)), s_small),
            Paragraph(f"{r['Share (%)']:.1f}%", s_small),
            Paragraph(_pdf_safe(r["Notes"]), s_small),
        ])
    b_rows.append([
        Paragraph("<b>TOTAL ESTIMATED</b>", s_small),
        Paragraph(f"<b>{_pdf_safe(format_money(budget_metrics['total_estimated'], currency, pdf_safe=True))}</b>", s_small),
        Paragraph("<b>100.0%</b>", s_small),
        Paragraph(f"Daily avg: {_pdf_safe(format_money(budget_metrics['daily_average'], currency, pdf_safe=True))}", s_small),
    ])
    story.append(
        Table(
            b_rows,
            colWidths=[content_w * 0.28, content_w * 0.20, content_w * 0.12, content_w * 0.40],
            repeatRows=1,
            style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), c_teal),
                ("BACKGROUND", (0, -1), (-1, -1), c_teal_light),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [c_white, c_alt]),
                ("GRID", (0, 0), (-1, -1), 0.45, c_border),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]),
        )
    )
    if budget_metrics["saving_tips"]:
        story.append(Spacer(1, 4))
        for tip in budget_metrics["saving_tips"]:
            story.append(Paragraph(f"- Save: {_pdf_safe(tip)}", s_bullet))

    # Transport, Stay & Food
    story.append(Paragraph("Transport, Stay & Local Food", s_h2))
    story.append(HRFlowable(width="100%", thickness=1, color=c_teal, spaceAfter=5))
    tr = plan.get("transport", {}) or {}
    if tr.get("how_to_reach"):
        story.append(Paragraph(f"<b>Getting There:</b> {_pdf_safe(tr['how_to_reach'])}", s_body))
    if tr.get("local_options"):
        story.append(Paragraph("<b>Local Transit:</b> " + "; ".join(_pdf_safe(x) for x in tr["local_options"]), s_body))

    stays = plan.get("stays", []) or []
    if stays:
        s_rows = [[Paragraph("Tier", s_head), Paragraph("Area", s_head), Paragraph("Type", s_head), Paragraph("Est. Nightly", s_head)]]
        for st_item in stays:
            if isinstance(st_item, dict):
                nightly = format_money(parse_amount(st_item.get("est_nightly", 0)), currency, pdf_safe=True)
                s_rows.append([
                    Paragraph(_pdf_safe(st_item.get("tier", "")), s_small),
                    Paragraph(_pdf_safe(st_item.get("area", "")), s_small),
                    Paragraph(_pdf_safe(st_item.get("type", "")), s_small),
                    Paragraph(_pdf_safe(nightly), s_small),
                ])
        story.append(
            Table(
                s_rows,
                colWidths=[content_w * 0.2, content_w * 0.3, content_w * 0.3, content_w * 0.2],
                repeatRows=1,
                style=TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), c_ink),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [c_white, c_alt]),
                    ("GRID", (0, 0), (-1, -1), 0.45, c_border),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]),
            )
        )
        story.append(Spacer(1, 5))

    food = plan.get("food", {}) or {}
    if food.get("must_try"):
        story.append(Paragraph("<b>Must-Try Food:</b> " + ", ".join(_pdf_safe(f) for f in food["must_try"]), s_body))
    if food.get("tips"):
        story.append(Paragraph(f"<b>Food Tips:</b> {_pdf_safe(food['tips'])}", s_body))

    # Essentials
    story.append(Paragraph("Travel Essentials", s_h2))
    story.append(HRFlowable(width="100%", thickness=1, color=c_teal, spaceAfter=5))
    if plan.get("packing"):
        story.append(Paragraph("<b>Packing:</b> " + "  |  ".join(f"[ ] {_pdf_safe(p)}" for p in plan["packing"]), s_body))
    if plan.get("safety_tips"):
        story.append(Paragraph("<b>Safety & Etiquette:</b>", s_small))
        for tip in plan["safety_tips"]:
            story.append(Paragraph(f"- {_pdf_safe(tip)}", s_bullet))
    if plan.get("booking_checklist"):
        story.append(Paragraph("<b>Pre-Departure Bookings:</b> " + "  |  ".join(f"[ ] {_pdf_safe(b)}" for b in plan["booking_checklist"]), s_body))

    doc.build(story, onFirstPage=draw_chrome, onLaterPages=draw_chrome)
    return buf.getvalue()


# =============================================================================
# 7. UI COMPONENTS
# =============================================================================
def init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "travel_plan": None,
        "chat_history": [],
        "pdf_bytes": None,
        "plan_version": 0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def render_sidebar() -> Tuple[bool, Dict[str, Any]]:
    with st.sidebar:
        st.markdown(
            f"""
            <div class="ptt-sidebar-brand">
                <div class="ptt-sidebar-logo">
                    <div class="ptt-logo-badge">🌍</div>
                    <div>
                        <p class="ptt-brand-title">{APP_NAME}</p>
                        <p class="ptt-brand-sub">{SIDEBAR_TAGLINE}</p>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        api_key = os.getenv("GROQ_API_KEY", "").strip()
        if api_key and api_key != "your_groq_api_key_here":
            st.markdown(
                "<span class='ptt-tag' style='background:#CCFBF1;border-color:#5EEAD4;color:#0F766E;'>"
                "Groq Ready · openai/gpt-oss-20b</span>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                "<span class='ptt-tag' style='background:#FEE2E2;border-color:#FCA5A5;color:#991B1B;'>"
                "GROQ_API_KEY Missing in .env</span>",
                unsafe_allow_html=True,
            )

        with st.form("trip_form", clear_on_submit=False):
            st.markdown("<div class='ptt-section-label'>Trip Basics</div>", unsafe_allow_html=True)
            destination = st.text_input("Destination *", placeholder="e.g., Wengen, Switzerland or Srinagar")
            starting_location = st.text_input("Starting Location", placeholder="e.g., Bhubaneswar, India")

            default_start = date.today() + timedelta(days=14)
            default_end = default_start + timedelta(days=3)
            start_date = st.date_input("Start Date *", value=default_start, min_value=date.today())
            end_date = st.date_input("End Date *", value=default_end, min_value=date.today())

            travellers = st.number_input("Travellers *", min_value=1, max_value=50, value=2, step=1)

            st.markdown("<div class='ptt-section-label'>Preferences</div>", unsafe_allow_html=True)
            travelling_with = st.selectbox("Travelling With", ["Solo", "Couple", "Family", "Friends", "Business"], index=1)
            travel_style = st.selectbox(
                "Travel Style",
                ["Adventure", "Relaxation", "Luxury", "Budget", "Cultural", "Nature", "Historical", "Food exploration", "Spiritual", "Mixed"],
                index=9,
            )
            accommodation_pref = st.selectbox(
                "Accommodation",
                ["Budget hotel", "Hostel", "Homestay", "3-star hotel", "4-star hotel", "5-star hotel", "Resort"],
                index=3,
            )
            transport_pref = st.selectbox(
                "Transport",
                ["Public transport", "Train", "Bus", "Flight", "Private cab", "Rental vehicle", "Mixed"],
                index=6,
            )

            st.markdown("<div class='ptt-section-label'>Budget</div>", unsafe_allow_html=True)
            b1, b2 = st.columns([2, 1])
            with b1:
                total_budget = st.number_input("Total Budget", min_value=0, max_value=100000000, value=50000, step=1000)
            with b2:
                currency = st.selectbox("Currency", ["INR", "USD", "EUR", "GBP"], index=0)

            with st.expander("Optional Details", expanded=False):
                dietary_pref = st.text_input("Dietary Preferences", placeholder="e.g., Vegetarian, Vegan")
                accessibility = st.text_input("Accessibility / Mobility", placeholder="e.g., Minimal stairs")
                special_interests = st.text_input("Special Interests", placeholder="e.g., Scenic trains, cafes")
                places_to_visit = st.text_input("Must-Visit Places", placeholder="Optional")
                places_to_avoid = st.text_input("Places to Avoid", placeholder="Optional")
                additional_instructions = st.text_area("Extra Notes", placeholder="Short instructions...", height=65)

            submitted = st.form_submit_button("Create My Travel Plan", type="primary", use_container_width=True)

        if st.session_state["travel_plan"] is not None:
            if st.button("Start New Trip", use_container_width=True):
                st.session_state["travel_plan"] = None
                st.session_state["chat_history"] = []
                st.session_state["pdf_bytes"] = None
                st.rerun()

    return submitted, {
        "destination": destination.strip(),
        "starting_location": starting_location.strip(),
        "start_date": start_date,
        "end_date": end_date,
        "travellers": travellers,
        "travelling_with": travelling_with,
        "travel_style": travel_style,
        "accommodation_pref": accommodation_pref,
        "transport_pref": transport_pref,
        "total_budget": total_budget,
        "currency": currency,
        "dietary_pref": dietary_pref.strip(),
        "accessibility": accessibility.strip(),
        "special_interests": special_interests.strip(),
        "places_to_visit": places_to_visit.strip(),
        "places_to_avoid": places_to_avoid.strip(),
        "additional_instructions": additional_instructions.strip(),
    }


def render_hero() -> None:
    st.markdown(
        """
        <div class="ptt-hero">
            <span class="ptt-hero-pill">Light & Fast AI Travel Planner</span>
            <div class="ptt-hero-title">Discover More. Worry Less.<br/>Travel Better.</div>
            <p>
                Get a clear, concise, to-the-point itinerary with smart pacing, estimated costs,
                local food and stay picks, and a ready-to-download PDF travel guide — powered by Groq.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cols = st.columns(4)
    features = [
        ("⚡", "Fast & Simple", "Streamlined AI prompts keep itineraries crisp, readable, and easy to generate."),
        ("🗺️", "Smart Pacing", "Daily morning, afternoon, and evening stops with rain backups included."),
        ("💰", "Clear Budget", "Estimated cost table with per-person, daily average, and saving tips."),
        ("📄", "Instant PDF", "Download your complete light-themed travel plan directly as a clean PDF."),
    ]
    for col, (icon, title, desc) in zip(cols, features):
        with col:
            st.markdown(
                f"""
                <div class="ptt-feature-card">
                    <div class="ptt-feature-icon">{icon}</div>
                    <p class="ptt-feature-title">{title}</p>
                    <p class="ptt-feature-desc">{desc}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_workspace(plan: Dict[str, Any]) -> None:
    meta = plan.get("metadata", {})
    currency = meta.get("currency", "INR")
    destination = meta.get("destination", "Trip")
    duration = int(meta.get("duration_days", 1))
    travellers = int(meta.get("travellers", 1))
    user_budget = float(meta.get("total_budget", 0))

    metrics = calculate_budget_metrics(plan, user_budget, travellers, duration, currency)

    if st.session_state.get("pdf_bytes") is None:
        try:
            st.session_state["pdf_bytes"] = generate_travel_pdf(plan, metrics)
        except Exception as exc:
            st.warning(f"Could not build PDF: {exc}")

    # Top Summary & PDF Download
    st.markdown(
        f"""
        <div class="ptt-summary-banner">
            <span class="ptt-hero-pill">Your Travel Plan Is Ready</span>
            <h2 style="margin:0 0 0.35rem 0; font-size:1.85rem;">{html.escape(str(plan.get('trip_title', destination)))}</h2>
            <p style="margin:0; color:#334155;">
                📍 <strong>{html.escape(destination)}</strong> &nbsp;·&nbsp;
                📅 {html.escape(str(meta.get('start_date', '')))} → {html.escape(str(meta.get('end_date', '')))} &nbsp;·&nbsp;
                👥 {travellers} Traveller(s) ({html.escape(str(meta.get('travelling_with', '')))}) &nbsp;·&nbsp;
                ✨ {html.escape(str(meta.get('travel_style', '')))}
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Est. Total Cost", format_money(metrics["total_estimated"], currency))
    k2.metric("Per Person", format_money(metrics["per_person"], currency))
    k3.metric("Daily Average", format_money(metrics["daily_average"], currency))
    k4.metric("Trip Duration", f"{duration} Days")

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
    safe_slug = re.sub(r"[^a-zA-Z0-9]+", "_", destination).strip("_") or "Trip"
    dl1, dl2, dl3 = st.columns([2, 1, 1])
    with dl1:
        if st.session_state.get("pdf_bytes"):
            st.download_button(
                "📄 Download My Travel Plan PDF",
                data=st.session_state["pdf_bytes"],
                file_name=f"Paths_to_Travel_{safe_slug}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
            )
    with dl2:
        st.download_button(
            "Download JSON",
            data=json.dumps(plan, indent=2, ensure_ascii=False).encode("utf-8"),
            file_name=f"Paths_to_Travel_{safe_slug}.json",
            mime="application/json",
            use_container_width=True,
        )
    with dl3:
        if st.button("Refresh PDF", use_container_width=True):
            st.session_state["pdf_bytes"] = generate_travel_pdf(plan, metrics)
            st.success("PDF refreshed.")

    st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)

    # Clean 4-Tab Workspace
    tabs = st.tabs(["🗓️ Overview & Itinerary", "💰 Budget", "🏨 Stay, Food & Transit", "🎒 Essentials"])

    with tabs[0]:
        st.markdown(
            f"""
            <div class="ptt-card ptt-card-teal">
                <h4>Trip Overview</h4>
                <p style="margin-bottom:0.4rem;">{html.escape(str(plan.get('summary', '')))}</p>
                <p style="margin:0; color:#475569;"><strong>Weather:</strong> {html.escape(str(plan.get('weather_note', '-')))}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if plan.get("highlights"):
            tags = "".join(f"<span class='ptt-tag'>✨ {html.escape(str(h))}</span>" for h in plan["highlights"])
            st.markdown(f"<div style='margin-bottom:0.9rem;'>{tags}</div>", unsafe_allow_html=True)

        for idx, d in enumerate(plan.get("days", [])):
            if not isinstance(d, dict):
                continue
            dc = format_money(parse_amount(d.get("day_cost", 0)), currency)
            with st.expander(f"Day {d.get('day', idx + 1)} · {d.get('date', '')} — {d.get('theme', '')}  |  Est. {dc}", expanded=(idx == 0)):
                st.markdown(
                    f"""
                    <div class="ptt-card">
                        <span class="ptt-slot-badge ptt-morning">Morning</span>
                        <p style="margin:0 0 0.7rem 0;">{html.escape(str(d.get('morning', '-')))}</p>
                        <span class="ptt-slot-badge ptt-afternoon">Afternoon</span>
                        <p style="margin:0 0 0.7rem 0;">{html.escape(str(d.get('afternoon', '-')))}</p>
                        <span class="ptt-slot-badge ptt-evening">Evening</span>
                        <p style="margin:0 0 0.7rem 0;">{html.escape(str(d.get('evening', '-')))}</p>
                        <p style="margin:0; color:#475569;">
                            <strong>Meals:</strong> {html.escape(str(d.get('meals', '-')))}<br/>
                            <strong>Rain Backup:</strong> {html.escape(str(d.get('backup_plan', '-')))}
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    with tabs[1]:
        if metrics["is_over_budget"]:
            st.warning(
                f"Estimated cost exceeds your budget by {format_money(abs(metrics['remaining']), currency)}."
            )
        df_show = metrics["df"][["Category", "Formatted Cost", "Share (%)", "Notes"]].copy()
        df_show.columns = ["Category", "Estimated Cost", "Share (%)", "Notes"]
        st.dataframe(df_show, use_container_width=True, hide_index=True)

        if metrics["saving_tips"]:
            items = "".join(f"<li>{html.escape(str(t))}</li>" for t in metrics["saving_tips"])
            st.markdown(
                f"<div class='ptt-card ptt-card-amber'><h4>💡 Saving Tips</h4><ul style='margin:0;padding-left:1.2rem;'>{items}</ul></div>",
                unsafe_allow_html=True,
            )

    with tabs[2]:
        c1, c2 = st.columns(2)
        with c1:
            tr = plan.get("transport", {}) or {}
            local_html = "".join(f"<li>{html.escape(str(x))}</li>" for x in tr.get("local_options", []))
            st.markdown(
                f"""
                <div class="ptt-card ptt-card-blue">
                    <h4>🚆 Getting There & Local Transit</h4>
                    <p>{html.escape(str(tr.get('how_to_reach', '-')))}</p>
                    <ul style="margin:0;padding-left:1.2rem;">{local_html}</ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
            food = plan.get("food", {}) or {}
            dishes = ", ".join(str(x) for x in food.get("must_try", []))
            st.markdown(
                f"""
                <div class="ptt-card ptt-card-amber">
                    <h4>🍽️ Local Food Picks</h4>
                    <p><strong>Must try:</strong> {html.escape(dishes or '-')}</p>
                    <p style="margin:0;">{html.escape(str(food.get('tips', '')))}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown("#### 🏨 Stay Suggestions")
            for st_item in plan.get("stays", []):
                if isinstance(st_item, dict):
                    nightly = format_money(parse_amount(st_item.get("est_nightly", 0)), currency)
                    st.markdown(
                        f"""
                        <div class="ptt-card ptt-card-teal">
                            <span class="ptt-slot-badge ptt-evening">{html.escape(str(st_item.get('tier', 'Stay')))} · {html.escape(nightly)}/night (est.)</span>
                            <h4>{html.escape(str(st_item.get('area', '')))}</h4>
                            <p style="margin:0;">{html.escape(str(st_item.get('type', '')))}</p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

    with tabs[3]:
        e1, e2 = st.columns(2)
        with e1:
            st.markdown("#### 🎒 Packing Checklist")
            for idx, item in enumerate(plan.get("packing", [])):
                st.checkbox(str(item), key=f"pack_{st.session_state['plan_version']}_{idx}")
            if plan.get("booking_checklist"):
                st.markdown("#### ✅ Pre-Departure Bookings")
                for b in plan["booking_checklist"]:
                    st.markdown(f"- {b}")
        with e2:
            if plan.get("safety_tips"):
                items = "".join(f"<li>{html.escape(str(s))}</li>" for s in plan["safety_tips"])
                st.markdown(
                    f"<div class='ptt-card ptt-card-blue'><h4>🛡️ Safety & Etiquette</h4><ul style='margin:0;padding-left:1.2rem;'>{items}</ul></div>",
                    unsafe_allow_html=True,
                )

    # Compact AI follow-up chat
    st.markdown("<div style='height:1.2rem;'></div>", unsafe_allow_html=True)
    st.markdown("### 🤖 Quick Trip Adjuster")
    st.caption("Ask a brief follow-up or request a change (e.g., \"Make it cheaper\", \"Swap Day 2 for nature\").")
    for msg in st.session_state["chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    query = st.chat_input("Ask Paths to Travel AI to tweak your plan...")
    if query:
        st.session_state["chat_history"].append({"role": "user", "content": query})
        with st.chat_message("user"):
            st.markdown(query)
        with st.chat_message("assistant"):
            with st.spinner("Updating with Groq AI..."):
                reply, updated, err = handle_chat_followup(query, plan)
            if err:
                st.error(err)
                reply = err
            else:
                st.markdown(reply)
                if updated is not None:
                    st.session_state["travel_plan"] = updated
                    st.session_state["pdf_bytes"] = None
                    st.session_state["plan_version"] = st.session_state.get("plan_version", 0) + 1
        st.session_state["chat_history"].append({"role": "assistant", "content": reply})
        if not err and "updated" in locals() and updated is not None:
            st.rerun()


# =============================================================================
# 8. MAIN ENTRY POINT
# =============================================================================
def main() -> None:
    inject_light_theme_css()
    init_session_state()

    submitted, params = render_sidebar()
    if submitted:
        errors, warnings = validate_trip_inputs(params)
        for w in warnings:
            st.warning(w)
        if errors:
            for e in errors:
                st.error(e)
        else:
            with st.spinner(f"Building your concise {params['destination']} plan with {GROQ_MODEL}..."):
                plan, err = generate_travel_plan(params)
            if err or plan is None:
                st.error(err or "Could not generate the travel plan. Please try again.")
            else:
                st.session_state["travel_plan"] = plan
                st.session_state["chat_history"] = []
                st.session_state["pdf_bytes"] = None
                st.session_state["plan_version"] = st.session_state.get("plan_version", 0) + 1
                st.success(f"Travel plan for **{params['destination']}** is ready!")

    if st.session_state["travel_plan"] is not None:
        render_workspace(st.session_state["travel_plan"])
    else:
        render_hero()

    st.markdown(
        f"<div class='ptt-footer'><strong>{APP_NAME}</strong> — {APP_TAGLINE} · "
        f"Powered by Streamlit, Groq ({GROQ_MODEL}) & ReportLab · Estimates only.</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()