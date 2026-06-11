"""
Streamlit 프론트 — 중고호구탈출.
실행: streamlit run src/ui/app.py   (FastAPI 백엔드가 8500에 떠 있어야 함)
"""
import json
import os
import pathlib
import base64
import re
from html import escape

import requests
import streamlit as st
import streamlit.components.v1 as components

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "data"
ASSET_DIR = pathlib.Path(__file__).resolve().parent / "assets"
ICON_FILE = ASSET_DIR / "app_icon.svg"
API = os.getenv("API_BASE_URL", "http://localhost:8500")

st.set_page_config(page_title="중고호구탈출", page_icon=":material/verified:", layout="wide")

GRADES = ["S", "A", "B", "C"]
PLATFORM_LABELS = {"daangn": "당근마켓", "joongna": "중고나라", "bunjang": "번개장터"}
PLATFORM_ICON_FILES = {
    "daangn": ASSET_DIR / "platform_daangn.svg",
    "joongna": ASSET_DIR / "platform_joongna.png",
    "bunjang": ASSET_DIR / "platform_bunjang.ico",
}


def inject_css():
    st.markdown(
        """
        <style>
        :root {
            --jh-ink: #1f232b;
            --jh-muted: #6f7684;
            --jh-line: #e3e7ed;
            --jh-soft: #f5f7fa;
            --jh-accent: #03c75a;
            --jh-accent-dark: #02a84c;
            --jh-good: #03a64f;
            --jh-warn: #c87900;
            --jh-bad: #d64545;
            --jh-control-h: 44px;
        }
        #MainMenu, footer { visibility: hidden; }
        .block-container {
            max-width: 1260px;
            padding-top: 2.25rem;
            padding-bottom: 4rem;
        }
        section[data-testid="stSidebar"] {
            background: #f5f7fa;
            border-right: 1px solid var(--jh-line);
        }
        section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
        section[data-testid="stSidebar"] .stCaption {
            color: #697080;
        }
        h1, h2, h3, label, .stMarkdown strong {
            color: var(--jh-ink);
        }
        div[data-testid="stTextInput"] div[data-baseweb="input"],
        div[data-testid="stNumberInput"] div[data-baseweb="input"],
        div[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            border-radius: 8px;
            border-color: #e3e6ee;
            background: #f7f9fb;
            min-height: var(--jh-control-h);
            height: var(--jh-control-h);
            box-sizing: border-box;
        }
        div[data-testid="stNumberInput"] div[data-baseweb="input"] {
            margin-top: 2px;
            transform: translateY(1px);
            overflow: hidden;
        }
        div[data-testid="stTextInput"] input,
        div[data-testid="stNumberInput"] input {
            min-height: var(--jh-control-h);
            height: var(--jh-control-h);
            line-height: 1.25;
            padding: 0 .78rem !important;
            box-sizing: border-box;
        }
        div[data-testid="stNumberInput"] button {
            min-height: var(--jh-control-h);
            height: var(--jh-control-h);
        }
        div[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            align-items: center;
        }
        input[type="checkbox"] {
            accent-color: var(--jh-accent);
        }
        .stButton > button,
        .stFormSubmitButton > button {
            border-radius: 8px;
            min-height: var(--jh-control-h);
            height: var(--jh-control-h);
            padding: 0 .9rem;
            font-weight: 700;
            font-size: .95rem;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"] {
            background: var(--jh-accent);
            border-color: var(--jh-accent);
        }
        .stButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primary"]:hover {
            background: var(--jh-accent-dark);
            border-color: var(--jh-accent-dark);
        }
        div[data-testid="stTabs"] button {
            font-weight: 700;
        }
        button[data-testid="stTab"] p {
            color: var(--jh-ink) !important;
        }
        button[data-testid="stTab"][aria-selected="true"] p {
            color: var(--jh-accent) !important;
        }
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
            background: var(--jh-accent);
        }
        div[data-testid="stCheckbox"] label[data-baseweb="checkbox"]:has(input:checked) > span {
            background-color: var(--jh-accent) !important;
            border-color: var(--jh-accent) !important;
        }
        div[data-testid="stCheckbox"] label[data-baseweb="checkbox"]:has(input:checked) > span svg {
            color: #fff !important;
            fill: #fff !important;
        }
        div[data-testid="stCheckbox"] label [data-testid="stMarkdownContainer"] p {
            display: inline-flex;
            align-items: center;
        }
        div[data-testid="stCheckbox"] label img {
            width: 40px !important;
            height: 40px !important;
            min-width: 40px !important;
            min-height: 40px !important;
            max-width: none !important;
            max-height: 40px !important;
            border-radius: 10px;
            display: inline-block !important;
            object-fit: contain !important;
            vertical-align: middle;
            margin: 0 .5rem 0 .35rem;
            box-shadow: 0 4px 10px rgba(31, 35, 43, .12);
        }
        .jh-hero {
            display: grid;
            grid-template-columns: minmax(0, 1fr) auto;
            gap: 1.25rem;
            align-items: center;
            padding: .65rem 0 1.1rem;
            border-bottom: 1px solid var(--jh-line);
            margin-bottom: 1.15rem;
        }
        .jh-brandline {
            display: flex;
            align-items: center;
            gap: .8rem;
        }
        .jh-logo {
            width: 48px;
            height: 48px;
            border-radius: 10px;
            box-shadow: 0 10px 24px rgba(3, 199, 90, .16);
        }
        .jh-title {
            margin: 0;
            font-size: 2.45rem;
            font-weight: 900;
            letter-spacing: 0;
            color: var(--jh-ink);
        }
        .jh-subtitle {
            margin: .55rem 0 0;
            color: var(--jh-muted);
            font-size: .98rem;
            line-height: 1.55;
            white-space: nowrap;
        }
        .jh-stats {
            display: grid;
            grid-template-columns: repeat(3, minmax(104px, 1fr));
            gap: .55rem;
            min-width: min(380px, 100%);
        }
        .jh-stat {
            border: 1px solid var(--jh-line);
            background: #fff;
            border-radius: 8px;
            padding: .62rem .75rem;
        }
        .jh-stat small {
            display: block;
            color: var(--jh-muted);
            font-size: .76rem;
            margin-bottom: .25rem;
        }
        .jh-stat strong {
            color: var(--jh-ink);
            font-size: 1.05rem;
            letter-spacing: 0;
        }
        .jh-q {
            position: relative;
            cursor: help;
            color: #9aa3b2;
            font-size: .66rem;
            font-weight: 700;
            border: 1px solid #cdd3dd;
            border-radius: 50%;
            padding: 0 .32rem;
            margin-left: .2rem;
            vertical-align: middle;
        }
        .jh-q:hover { color: var(--jh-accent); border-color: var(--jh-accent); }
        .jh-q::after {
            content: attr(data-tip);
            position: absolute;
            left: 50%;
            top: 150%;
            transform: translateX(-50%);
            width: 210px;
            background: #1f232b;
            color: #fff;
            font-size: .74rem;
            font-weight: 500;
            line-height: 1.45;
            text-align: left;
            white-space: normal;
            padding: .55rem .65rem;
            border-radius: 8px;
            box-shadow: 0 8px 22px rgba(31, 35, 43, .22);
            opacity: 0;
            visibility: hidden;
            transition: opacity .14s ease;
            z-index: 1000;
        }
        .jh-q:hover::after { opacity: 1; visibility: visible; }
        .jh-section-title {
            margin: .35rem 0 .75rem;
            font-size: 1.55rem;
            font-weight: 850;
            color: var(--jh-ink);
        }
        .jh-section-sub {
            margin: -.3rem 0 1rem;
            color: var(--jh-muted);
            font-size: .88rem;
            line-height: 1.55;
        }
        .jh-price-note {
            margin-top: -.35rem;
            color: var(--jh-muted);
            font-size: .84rem;
        }
        .jh-inline-note {
            margin-top: .2rem;
            color: var(--jh-good);
            font-size: .86rem;
            font-weight: 700;
        }
        .jh-inline-note.is-error {
            color: var(--jh-bad);
        }
        .jh-platform-label {
            margin-top: .6rem;
            color: var(--jh-ink);
            font-size: .92rem;
            font-weight: 800;
        }
        .jh-side-title {
            color: var(--jh-ink);
            font-size: 1.22rem;
            font-weight: 850;
            margin: .35rem 0 1rem;
        }
        .jh-side-kpi {
            border: 1px solid #dfe3eb;
            background: #fff;
            border-radius: 8px;
            padding: .72rem .82rem;
            margin-bottom: .55rem;
            box-shadow: none;
        }
        .jh-side-kpi-head {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: .5rem;
        }
        .jh-side-kpi span {
            color: var(--jh-muted);
            font-size: .76rem;
            font-weight: 750;
        }
        .jh-side-kpi-head small {
            flex: 0 0 auto;
            border-radius: 999px;
            background: #eef8f2;
            color: #047a3b;
            font-size: .68rem;
            font-weight: 800;
            padding: .12rem .42rem;
        }
        .jh-side-kpi strong {
            display: block;
            color: var(--jh-ink);
            margin-top: .18rem;
            font-size: .95rem;
            line-height: 1.35;
        }
        .jh-side-kpi > small {
            display: block;
            color: var(--jh-muted);
            margin-top: .2rem;
            font-size: .72rem;
        }
        .jh-side-section {
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            gap: .5rem;
            color: var(--jh-ink);
            font-size: .88rem;
            font-weight: 800;
            margin: .9rem 0 .45rem;
        }
        .jh-side-section small {
            border-radius: 999px;
            background: #eef2f6;
            color: #697080;
            font-size: .68rem;
            font-weight: 750;
            padding: .12rem .42rem;
        }
        .jh-side-section.is-hot small {
            background: #eef2f6;
            color: #697080;
        }
        .jh-alert-card {
            border: 1px solid #dfe3eb;
            background: #fff;
            border-radius: 8px;
            padding: .56rem .68rem;
            margin-bottom: .32rem;
        }
        .jh-alert-card.is-live {
            border-color: #dfe3eb;
            background: #fff;
        }
        .jh-alert-panel-title {
            display: block;
            color: var(--jh-muted) !important;
            font-size: .74rem;
            font-weight: 750;
            line-height: 1.35;
            text-decoration: none !important;
            cursor: pointer;
            border-radius: 6px;
            border-bottom: 0 !important;
            box-shadow: none !important;
        }
        .jh-alert-panel-title *,
        .jh-alert-panel-title *:hover,
        .jh-alert-panel-title *:visited,
        .jh-alert-panel-title *:active,
        .jh-alert-panel-title *:focus {
            text-decoration: none !important;
            border-bottom: 0 !important;
            box-shadow: none !important;
        }
        .jh-alert-panel-title:visited,
        .jh-alert-panel-title:active,
        .jh-alert-panel-title:focus {
            color: var(--jh-muted) !important;
            text-decoration: none !important;
            outline: none !important;
        }
        .jh-alert-panel-title:hover {
            color: #4f5664 !important;
            text-decoration: none !important;
        }
        .jh-alert-panel-title:hover strong {
            text-decoration: none !important;
        }
        .jh-alert-panel-title strong {
            display: block;
            color: var(--jh-ink) !important;
            font-size: .98rem;
            font-weight: 850;
            margin-top: .06rem;
            text-decoration: none !important;
        }
        .jh-alert-panel-title strong.is-active {
            color: #047a3b !important;
        }
        .jh-alert-panel-title:visited strong,
        .jh-alert-panel-title:active strong,
        .jh-alert-panel-title:focus strong {
            color: var(--jh-ink) !important;
            text-decoration: none !important;
        }
        .jh-alert-panel-title:visited strong.is-active,
        .jh-alert-panel-title:active strong.is-active,
        .jh-alert-panel-title:focus strong.is-active {
            color: #047a3b !important;
        }
        .jh-alert-pill-wrap {
            display: flex;
            justify-content: flex-end;
            align-items: center;
            min-height: 28px;
            margin-bottom: 0;
        }
        .jh-alert-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: .55rem;
        }
        .jh-alert-label {
            display: block;
            color: var(--jh-muted);
            font-size: .74rem;
            font-weight: 750;
        }
        .jh-alert-count {
            display: block;
            color: var(--jh-ink);
            font-size: .96rem;
            font-weight: 850;
            margin-top: .04rem;
        }
        .jh-alert-count.is-active {
            color: #047a3b;
        }
        .jh-alert-pill {
            flex: 0 0 auto;
            border-radius: 999px;
            background: #eef2f6;
            color: #697080;
            font-size: .68rem;
            font-weight: 800;
            padding: .14rem .46rem;
        }
        .jh-alert-pill.is-on {
            background: #eef8f2;
            color: #047a3b;
        }
        .jh-alert-hint {
            margin-top: .24rem;
            color: #697080;
            font-size: .7rem;
            line-height: 1.45;
        }
        .jh-alert-summary {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: .6rem;
            margin: .3rem 0 1rem;
        }
        .jh-alert-summary-card {
            border: 1px solid var(--jh-line);
            background: #fff;
            border-radius: 8px;
            padding: .72rem .82rem;
        }
        .jh-alert-summary-card small {
            display: block;
            color: var(--jh-muted);
            font-size: .76rem;
            margin-bottom: .25rem;
        }
        .jh-alert-summary-card strong {
            color: var(--jh-ink);
            font-size: 1.06rem;
            font-weight: 850;
        }
        .jh-alert-empty {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            border: 1px solid var(--jh-line);
            background: #fff;
            border-radius: 8px;
            padding: 1.05rem 1.1rem;
            margin-top: .35rem;
        }
        .jh-alert-empty strong {
            color: var(--jh-ink);
            font-size: 1.02rem;
            font-weight: 850;
        }
        .jh-alert-empty p {
            color: var(--jh-muted);
            font-size: .88rem;
            line-height: 1.5;
            margin: .25rem 0 0;
        }
        .jh-alert-empty span {
            flex: 0 0 auto;
            border-radius: 999px;
            background: #eef2f6;
            color: #697080;
            font-size: .76rem;
            font-weight: 800;
            padding: .22rem .6rem;
        }
        .jh-alert-meta {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: .75rem;
            border: 1px solid var(--jh-line);
            background: #fff;
            border-radius: 8px;
            padding: .55rem .68rem;
            margin: .75rem 0 .45rem;
        }
        .jh-alert-badge {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            background: #e7f8ef;
            color: #047a3b;
            font-size: .73rem;
            font-weight: 850;
            padding: .16rem .48rem;
            margin-right: .4rem;
        }
        .jh-alert-badge.is-hot {
            background: #fff3dc;
            color: #986000;
        }
        .jh-alert-watch {
            color: var(--jh-ink);
            font-size: .86rem;
            font-weight: 750;
        }
        .jh-alert-time {
            color: var(--jh-muted);
            font-size: .78rem;
            white-space: nowrap;
        }
        .jh-recent {
            color: #5f6676;
            font-size: .86rem;
            line-height: 1.35;
            margin-bottom: .36rem;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            padding-right: .25rem;
        }
        section[data-testid="stSidebar"] hr {
            margin: 1rem 0;
        }
        section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
            gap: .62rem;
        }
        section[data-testid="stSidebar"] .stButton > button {
            min-height: 36px;
            height: 36px;
            justify-content: flex-start;
            border-color: #dfe3eb;
            background: #fff;
            color: #5f6676;
            font-size: .82rem;
            font-weight: 700;
            padding: 0 .75rem;
            box-shadow: none;
        }
        section[data-testid="stSidebar"] [class*="st-key-qk_"] .stButton > button {
            min-height: 36px;
            height: 36px;
            border-color: #dfe3eb;
            background: #fff;
            color: var(--jh-ink);
            font-weight: 720;
            padding-left: .75rem;
            box-shadow: none;
        }
        section[data-testid="stSidebar"] [class*="st-key-qk_"] .stButton > button:hover {
            border-color: #bfead1;
            background: #f7fffa;
            color: #026d34;
        }
        section[data-testid="stSidebar"] [class*="st-key-qk_"] .stButton > button strong {
            color: var(--jh-ink);
            font-weight: 780;
        }
        section[data-testid="stSidebar"] [class*="st-key-rc_"] .stButton > button {
            min-height: 36px;
            height: 36px;
            border-color: #dfe3eb;
            background: #fff;
            color: #687082;
            font-size: .82rem;
            font-weight: 650;
        }
        section[data-testid="stSidebar"] [class*="st-key-rc_"] .stButton > button:hover {
            border-color: #bfead1;
            background: #f7fffa;
            color: #047a3b;
        }
        section[data-testid="stSidebar"] [class*="st-key-clear_notifications_side"] .stButton > button {
            min-width: 28px;
            width: 28px;
            min-height: 28px;
            height: 28px;
            justify-content: center;
            color: #5f6676;
            font-weight: 750;
            background: #fff;
            border-color: #dfe3eb;
            border-radius: 8px;
            padding: 0;
        }
        section[data-testid="stSidebar"] [class*="st-key-clear_notifications_side"] .stButton {
            display: flex;
            justify-content: flex-end;
        }
        section[data-testid="stSidebar"] [class*="st-key-clear_notifications_side"] .stButton > button:hover {
            color: #1f232b;
            background: #f8fafc;
            border-color: #cfd5df;
        }
        section[data-testid="stSidebar"] [class*="st-key-clear_notifications_side"] .stButton > button::before {
            content: "";
            width: 13px;
            height: 13px;
            flex: 0 0 13px;
            background: currentColor;
            -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath fill='black' d='M9 3h6l1 2h5v2H3V5h5l1-2Zm1 6h2v9h-2V9Zm4 0h2v9h-2V9ZM6 9h12l-1 12H7L6 9Z'/%3E%3C/svg%3E") center / contain no-repeat;
            mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath fill='black' d='M9 3h6l1 2h5v2H3V5h5l1-2Zm1 6h2v9h-2V9Zm4 0h2v9h-2V9ZM6 9h12l-1 12H7L6 9Z'/%3E%3C/svg%3E") center / contain no-repeat;
        }
        section[data-testid="stSidebar"] [class*="st-key-clear_notifications_side"] .stButton > button p,
        section[data-testid="stSidebar"] [class*="st-key-clear_notifications_side"] .stButton > button > div,
        section[data-testid="stSidebar"] [class*="st-key-clear_notifications_side"] .stButton > button [data-testid="stMarkdownContainer"] {
            display: none;
        }
        section[data-testid="stSidebar"] .stButton > button:hover {
            border-color: #bfead1;
            background: #f7fffa;
            color: #047a3b;
        }
        section[data-testid="stSidebar"] .stButton > button p {
            width: 100%;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            text-align: left;
        }
        section[data-testid="stSidebar"] .stButton > button > div,
        section[data-testid="stSidebar"] .stButton > button span,
        section[data-testid="stSidebar"] .stButton > button [data-testid="stMarkdownContainer"] {
            width: 100%;
            text-align: left;
        }
        .jh-empty {
            border: 1px dashed #d8dce6;
            border-radius: 8px;
            padding: 1rem;
            color: var(--jh-muted);
            background: #fbfcfe;
        }
        .listing-head {
            display: flex;
            justify-content: space-between;
            gap: 1rem;
            align-items: flex-start;
            margin-bottom: .35rem;
        }
        .listing-title {
            color: var(--jh-ink);
            font-weight: 850;
            font-size: 1.08rem;
            line-height: 1.35;
        }
        .listing-price {
            white-space: nowrap;
            color: var(--jh-ink);
            font-size: 1.35rem;
            font-weight: 900;
        }
        .listing-meta {
            color: var(--jh-muted);
            font-size: .88rem;
            margin-bottom: .45rem;
        }
        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: .25rem;
            border-radius: 999px;
            padding: .22rem .55rem;
            font-size: .78rem;
            font-weight: 800;
            border: 1px solid transparent;
            margin-right: .35rem;
        }
        .badge-hot { background: #e9fbf1; color: #027a3a; border-color: #b9efcf; }
        .badge-match { background: #eefaf4; color: #087a41; border-color: #cbeeda; }
        .badge-plain { background: #f1f3f7; color: #687082; border-color: #e1e5ee; }
        .spec-line {
            color: var(--jh-muted);
            font-size: .86rem;
            margin: .45rem 0 .8rem;
        }
        .metric-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(120px, 1fr));
            gap: .55rem;
            margin: .7rem 0 .8rem;
        }
        .metric-chip {
            border: 1px solid var(--jh-line);
            border-radius: 8px;
            background: #fbfcfe;
            padding: .7rem .75rem;
            min-height: 76px;
        }
        .metric-chip span {
            display: block;
            color: var(--jh-muted);
            font-size: .78rem;
            margin-bottom: .28rem;
        }
        .metric-chip strong {
            display: block;
            color: var(--jh-ink);
            font-size: 1rem;
            line-height: 1.3;
        }
        .metric-chip small {
            color: var(--jh-muted);
        }
        .good { color: var(--jh-good) !important; }
        .warn { color: var(--jh-warn) !important; }
        .bad { color: var(--jh-bad) !important; }
        .jh-watch-row {
            border: 1px solid var(--jh-line);
            border-radius: 8px;
            background: #fff;
            padding: .55rem .75rem;
            margin-bottom: .65rem;
        }
        @media (max-width: 1100px) {
            .jh-hero { grid-template-columns: 1fr; }
            .jh-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            .jh-subtitle { white-space: normal; }
            .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        }
        @media (max-width: 640px) {
            .jh-title { font-size: 2.2rem; }
            .jh-logo { width: 48px; height: 48px; }
            .jh-alert-summary { grid-template-columns: 1fr; }
            .jh-alert-empty { align-items: flex-start; flex-direction: column; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def md_safe(s) -> str:
    """마크다운 특수문자 이스케이프 — '~'(가격범위)가 취소선으로 렌더되는 것 방지."""
    return str(s or "").replace("~", "\\~")


def clean_query_label(s) -> str:
    """사이드바 버튼에 저장된 마크다운 흔적이 그대로 보이지 않게 표시용으로 정리."""
    text = re.sub(r"[*_`]+", "", str(s or ""))
    return re.sub(r"\s+", " ", text).strip()


def money_label(value: int | float | None) -> str:
    value = int(value or 0)
    if value >= 10_000:
        man = value / 10_000
        return f"{man:,.0f}만원" if man.is_integer() else f"{man:,.1f}만원"
    return f"{value:,}원"


def region_display(region: str) -> str:
    """콤마구분 다중 코드 → '구미1동, 정자동' 처럼 동명만."""
    region = (region or "").strip()
    names = []
    for part in region.split(","):
        part = part.strip()
        if not part:
            continue
        names.append(part.split("-", 1)[0] if ("-" in part and not part.startswith("http")) else part)
    return ", ".join(names) or region


def region_payload(region_text: str, saved_region: str) -> str:
    region_text = (region_text or "").strip()
    saved_region = (saved_region or "").strip()
    if region_text and region_text == region_display(saved_region):
        return saved_region
    return region_text or saved_region


def load_ui_stats() -> dict:
    stats = {"total": "-", "available": "-", "platforms": "3개", "knowledge": "-"}
    try:
        listings = json.loads((DATA_DIR / "listings_cache.json").read_text(encoding="utf-8"))
        stats["total"] = f"{len(listings):,}건"
        stats["available"] = f"{sum(1 for x in listings if x.get('status') == 'available'):,}건"
        stats["platforms"] = f"{len({x.get('platform') for x in listings if x.get('platform')}):,}개"
    except Exception:
        pass
    try:
        stats["knowledge"] = f"{len(list(DATA_DIR.parent.joinpath('knowledge').glob('*.md'))):,}개"
    except Exception:
        pass
    return stats


def asset_data_uri(path: pathlib.Path) -> str:
    mime = {
        ".ico": "image/x-icon",
        ".png": "image/png",
        ".svg": "image/svg+xml",
        ".webp": "image/webp",
    }.get(path.suffix.lower(), "application/octet-stream")
    try:
        raw = path.read_bytes()
        return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
    except Exception:
        return ""


def icon_data_uri() -> str:
    return asset_data_uri(ICON_FILE)


def platform_label(key: str, text: str) -> str:
    icon_src = asset_data_uri(PLATFORM_ICON_FILES[key])
    return f"![{text}]({icon_src}) {text}" if icon_src else text


def render_header():
    s = load_ui_stats()
    icon_src = icon_data_uri()
    icon_html = f'<img class="jh-logo" src="{icon_src}" alt="중고호구탈출 아이콘">' if icon_src else ""
    st.markdown(
        f"""
        <div class="jh-hero">
            <div>
                <div class="jh-brandline">
                    {icon_html}
                    <h1 class="jh-title">중고호구탈출</h1>
                </div>
                <p class="jh-subtitle">중고 전자기기 — 시세·상태·사기 위험을 한 번에 판정합니다.</p>
            </div>
            <div class="jh-stats">
                <div class="jh-stat"><small>분석 플랫폼 <span class="jh-q" data-tip="당근·번개·중고나라 3곳을 동시에 수집·분석합니다. 당근은 내 동네 기준, 나머지는 전국.">?</span></small><strong>3곳</strong></div>
                <div class="jh-stat"><small>판정 항목 <span class="jh-q" data-tip="시세·상태·배터리·사기위험을 AI 에이전트가 종합 판정합니다.">?</span></small><strong>4가지</strong></div>
                <div class="jh-stat"><small>RAG 지식 <span class="jh-q" data-tip="맥북 스펙·시세·상태등급·사기패턴 문서를 FAISS로 검색해 판정 근거로 인용합니다.">?</span></small><strong>{s["knowledge"]}</strong></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def verdict_class(verdict: str) -> str:
    return {"저렴": "good", "적정": "good", "비쌈": "bad", "판단보류": "warn"}.get(verdict, "")


def risk_class(risk: str) -> str:
    return {"안전": "good", "주의": "warn", "위험": "bad"}.get(risk, "")


def grade_class(grade: str) -> str:
    return "good" if grade in ("S", "A") else "warn" if grade in ("B", "정보부족") else "bad"


def push_notifications(results: list) -> int:
    """scan 결과에서 🔥역대급/🔔새것을 알림함(session_state)에 누적. 새로 추가된 수 반환."""
    notes = st.session_state.get("notifications", [])
    seen = {(n["r"].get("url"), n["r"].get("price")) for n in notes}
    added = 0
    for o in results:
        for tier, key in (("🔥", "alerts_highlight"), ("💸", "alerts_drop"),
                          ("🚫", "alerts_gone"), ("🔔", "alerts_new")):
            for r in o.get(key, []) or []:
                k = (r.get("url"), r.get("price"))
                if k not in seen:
                    notes.insert(0, {"tier": tier, "r": r, "watch": o.get("watch", {}).get("keywords", "")})
                    seen.add(k)
                    added += 1
    st.session_state["notifications"] = notes[:30]
    return added


def fetch_notifications(timeout: int = 5) -> list:
    return requests.get(f"{API}/api/notifications", timeout=timeout).json().get("notifications", [])


def notification_breakdown(notifs: list) -> tuple[int, int]:
    hot = sum(1 for n in notifs if n.get("tier") == "🔥")
    return max(len(notifs) - hot, 0), hot


def query_value(name: str) -> str:
    try:
        value = st.query_params.get(name)
    except Exception:
        return ""
    if isinstance(value, list):
        return value[0] if value else ""
    return value or ""


def activate_tab(label_prefix: str):
    label = json.dumps(label_prefix)
    components.html(
        f"""
        <script>
        const target = {label};
        function activateTab() {{
          const buttons = window.parent.document.querySelectorAll('button[data-testid="stTab"]');
          for (const button of buttons) {{
            const text = (button.innerText || "").trim();
            if (text.startsWith(target)) {{
              button.click();
              break;
            }}
          }}
          const url = new URL(window.parent.location.href);
          url.searchParams.delete("tab");
          window.parent.history.replaceState(null, "", url.pathname + url.search + url.hash);
        }}
        setTimeout(activateTab, 80);
        setTimeout(activateTab, 260);
        </script>
        """,
        height=0,
        width=0,
    )


def render_sidebar_alert(show_divider: bool = True):
    if show_divider:
        st.divider()
    st.markdown(
        '<div class="jh-side-section"><span>알림</span><small>상태</small></div>',
        unsafe_allow_html=True,
    )

    # 토글 초기값을 서버에서 읽음 (새로고침해도 실제 서버 상태 반영)
    if "auto_scan" not in st.session_state:
        try:
            st.session_state["auto_scan"] = bool(
                requests.get(f"{API}/api/autoscan", timeout=5).json().get("on", False))
        except Exception:
            st.session_state["auto_scan"] = False

    def _sync_autoscan():
        # on_change: 사용자가 토글을 바꿀 때만 호출 → 서버에 정확히 반영(키위젯 prev비교 버그 회피)
        try:
            requests.post(f"{API}/api/autoscan",
                          json={"on": bool(st.session_state.get("auto_scan"))}, timeout=5)
        except Exception:
            pass

    auto_on = st.toggle(
        "자동 스캔 (5분마다)", key="auto_scan", on_change=_sync_autoscan,
        help="켜면 서버가 5분마다 백그라운드로 관심조건을 스캔해 새/역대급 매물을 알림합니다. "
             "화면은 멈추지 않아요. 토큰을 계속 쓰니 필요할 때만 켜세요.")

    @st.fragment(run_every=30)
    def _notif_badge():
        try:
            n = len(fetch_notifications())
        except Exception:
            n = 0
        count_cls = "is-active" if n else ""
        pill_cls = "jh-alert-pill is-on" if auto_on else "jh-alert-pill"
        pill = "켜짐" if auto_on else "꺼짐"
        hint = "알림 탭에서 새 매물을 확인하세요." if n else (
            "조건에 맞는 새 매물이 뜨면 여기에 표시됩니다." if auto_on
            else "자동 스캔을 켜거나 관심목록에서 직접 스캔하세요."
        )
        with st.container(border=True):
            c1, c2, c3 = st.columns([1, .5, .18])
            with c1:
                st.markdown(
                    f'<a class="jh-alert-panel-title" href="?tab=alerts" target="_self">새 알림'
                    f'<strong class="{count_cls}">{n}건</strong></a>',
                    unsafe_allow_html=True,
                )
            with c2:
                st.markdown(
                    f'<div class="jh-alert-pill-wrap"><span class="{pill_cls}">스캔 {pill}</span></div>',
                    unsafe_allow_html=True,
                )
            with c3:
                if n:
                    if st.button("비우기", key="clear_notifications_side"):
                        try:
                            requests.post(f"{API}/api/notifications/clear", timeout=5)
                        except Exception:
                            pass
                        st.rerun()
            st.markdown(f'<div class="jh-alert-hint">{escape(hint)}</div>', unsafe_allow_html=True)
    _notif_badge()


inject_css()
render_header()

# 사이드바: 장기 메모리(최근 검색 + 학습된 선호)
with st.sidebar:
    st.markdown('<div class="jh-side-title">내 기록</div>', unsafe_allow_html=True)
    try:
        mem = requests.get(f"{API}/api/memory", timeout=10).json()
        pref = mem.get("preferences", {})
        # ========== 2) 내 설정 — 내 동네 (당근) ==========
        region = st.session_state.get("daangn_region") or pref.get("daangn_region") or ""
        if region:
            region_codes = [c for c in region.split(",") if c.strip()]
            region_count = f"{len(region_codes)}곳" if region_codes else "설정됨"
            st.markdown(
                f'<div class="jh-side-kpi">'
                f'<div class="jh-side-kpi-head"><span>내 동네</span><small>{region_count}</small></div>'
                f'<strong>{escape(region_display(region))}</strong>'
                f'<small>당근 지역 기준</small></div>',
                unsafe_allow_html=True)
        render_sidebar_alert(show_divider=False)
        # ========== 3) 자주 찾는 키워드 — 클릭하면 바로 재검색 ==========
        qc = pref.get("query_counts", {})
        if qc:
            st.divider()
            st.markdown(
                '<div class="jh-side-section is-hot"><span>자주 찾는 키워드</span><small>TOP 4</small></div>',
                unsafe_allow_html=True,
            )
            for k, v in sorted(qc.items(), key=lambda x: -x[1])[:4]:
                label = clean_query_label(k)
                if st.button(f"**{md_safe(label)}** · {v}회", key=f"qk_{k}", use_container_width=True):
                    st.session_state["quick_search"] = label or k
                    st.rerun()
        # ========== 4) 최근 검색 — 클릭하면 다시 검색 ==========
        st.divider()
        st.markdown(
            '<div class="jh-side-section"><span>최근 검색</span><small>최근 5개</small></div>',
            unsafe_allow_html=True,
        )
        seen_q = set()
        for h in mem.get("recent", []):
            q = (h.get("query") or "").strip()
            if not q or q in seen_q:
                continue
            seen_q.add(q)
            mp = h.get("max_price") or 0
            cap = f"≤{money_label(mp)}" if mp else "가격무관"
            label = clean_query_label(q)
            if st.button(f"{md_safe(label)} · {cap}", key=f"rc_{q}", use_container_width=True):
                st.session_state["quick_search"] = label or q
                st.rerun()
            if len(seen_q) >= 5:
                break
    except Exception:
        st.markdown('<div class="jh-empty">기록 없음</div>', unsafe_allow_html=True)
        render_sidebar_alert(show_divider=False)

    # ========== 5) 거래 전 사기조회 (최하단 — 도구) ==========
    st.divider()
    with st.expander("거래 전 사기조회 (계좌/전화)"):
        import urllib.parse
        q = st.text_input(
            "판매자 계좌번호 또는 전화번호",
            key="fraud_lookup",
            placeholder="예: 110-123-456789",
            help="거래 전 판매자의 계좌번호나 전화번호로 사기 이력을 조회합니다.",
        )
        if q:
            qq = urllib.parse.quote(q.strip())
            st.markdown(f"- [더치트(TheCheat) 조회](https://thecheat.co.kr/rb/?mod=_search&search_word={qq})")
            st.markdown(f"- [구글 '{q.strip()} 사기' 검색](https://www.google.com/search?q={qq}+사기+더치트)")
            st.markdown("- [경찰청 사이버범죄 신고시스템](https://ecrm.police.go.kr/minwon/main)")
            st.caption("거래 전 판매자 계좌·전화로 사기 이력을 확인하세요.")


def render_card(r: dict, idx: int = 0):
    must = r.get("must_buy")
    badge_cls = "badge-hot" if must else ("badge-match" if r.get("match") else "badge-plain")
    badge_txt = "꼭사야돼" if must else ("조건매칭" if r.get("match") else "후보")
    with st.container(border=True):
        cimg, c1, c2 = st.columns([1, 3, 1])
        with cimg:
            gallery = r.get("image_urls") or ([r["image_url"]] if r.get("image_url") else [])
            # 중복 URL 제거 (순서 유지)
            gallery = list(dict.fromkeys(gallery))
            if gallery:
                st.image(gallery[0], use_container_width=True)
                if len(gallery) > 1:
                    with st.expander(f"사진 {len(gallery)}장 더보기",
                                     key=f"photos_{idx}_{r.get('url') or r.get('title')}_{r.get('price')}"):
                        for g in gallery[1:]:   # 메인(0번)은 위에 이미 표시 → 나머지만
                            st.image(g, use_container_width=True)
            else:
                st.markdown('<div class="jh-empty">사진 없음</div>', unsafe_allow_html=True)
        with c1:
            platform = PLATFORM_LABELS.get(r.get("platform"), r.get("platform", "-"))
            title = escape(r.get("title", ""))
            st.markdown(
                f"""
                <div class="listing-head">
                    <div>
                        <span class="status-badge {badge_cls}">{badge_txt}</span>
                        <div class="listing-title">{title}</div>
                    </div>
                </div>
                <div class="listing-meta">플랫폼: {escape(platform)} · <a href="{escape(r.get('url') or '#')}" target="_blank">매물 링크</a></div>
                """,
                unsafe_allow_html=True,
            )
            if r.get("vision_note"):
                st.caption(f"사진분석: {r['vision_note']} ({r.get('vision_adj',0):+d})")
        with c2:
            st.markdown(
                f'<div class="listing-price">{r.get("price", 0):,}원</div>',
                unsafe_allow_html=True,
            )
        # 파싱된 스펙 + 비교군 표시 (스펙이 판정에 쓰임을 가시화) — 카테고리별
        m = r.get("model", {})
        if m.get("category") in ("phone", "tablet"):
            spec_bits = [x for x in [
                m.get("brand") or "",
                m.get("model") or "",
                ("저장 " + m["storage"].upper()) if m.get("storage") else "",
            ] if x]
        elif m.get("category") == "desktop":
            spec_bits = [x for x in [
                "데스크탑",
                (m.get("cpu") or "").upper() if m.get("cpu") else "",
                (m.get("gpu") or "").upper() if m.get("gpu") else "내장그래픽",
                ("RAM " + m["ram"].upper()) if m.get("ram") else "",
                ("SSD " + m["ssd"].upper()) if m.get("ssd") else "",
            ] if x]
        else:
            spec_bits = [x for x in [
                (m.get("chip") or "").upper().replace("_", " "),
                (m.get("size") + "″") if m.get("size") else "",
                (m["year"] + "년형") if m.get("year") else "",   # 윈도우 노트북 연식(맥은 None)
                (m.get("cpu") or "").upper() if m.get("cpu") else "",
                (m.get("gpu") or "").upper() if m.get("gpu") else "",
                ("RAM " + m["ram"].upper()) if m.get("ram") else "",
                ("SSD " + m["ssd"].upper()) if m.get("ssd") else "",
                (str(m["gpu_core"]) + "코어 GPU") if m.get("gpu_core") else "",
            ] if x]
        comp = r.get("price_eval", {}).get("comparable", "")
        if spec_bits or comp:
            spec_txt = " · ".join(spec_bits) or "파싱 정보 적음"
            comp_txt = f" · 비교군: {comp}" if comp else ""
            st.markdown(
                f'<div class="spec-line">{escape(spec_txt + comp_txt)}</div>',
                unsafe_allow_html=True,
            )
        pe, cond, fr = r["price_eval"], r["condition"], r["fraud"]
        st.markdown(
            f"""
            <div class="metric-grid">
                <div class="metric-chip"><span>시세</span><strong class="{verdict_class(pe.get('verdict',''))}">{escape(pe.get('verdict','-'))}</strong></div>
                <div class="metric-chip"><span>상태</span><strong class="{grade_class(cond.get('grade',''))}">{escape(cond.get('grade','-'))}</strong><small>🔋 {escape(r.get('battery_note','-'))} ({r.get('battery_pts',0):+d})</small></div>
                <div class="metric-chip"><span>사기위험</span><strong class="{risk_class(fr.get('risk',''))}">{escape(fr.get('risk','-'))}</strong><small>{fr.get('score',0)}점</small></div>
                <div class="metric-chip"><span>종합</span><strong>{r.get('score',0)}점</strong></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        cs, ps = pe.get("current_stats"), pe.get("past_stats")
        if cs or ps:
            cur_s = f"현재(판매중) 중앙값 {cs['median']:,}원 ({cs['n']}건)" if cs else "현재 표본부족"
            past_s = f"과거(판매완료) 중앙값 {ps['median']:,}원 ({ps['n']}건)" if ps else "과거 표본부족"
            st.caption(f"{cur_s}  ·  {past_s}")
        with st.expander("판정 근거", key=f"why_{idx}_{r.get('url') or r.get('title')}_{r.get('price')}"):
            st.write(f"**적정가:** {md_safe(pe.get('fair_price_range','-'))} — {md_safe(pe.get('reason',''))}")
            st.write(f"**상태:** {md_safe(cond.get('reason',''))} (배터리: {md_safe(cond.get('battery','-'))})")
            st.write(f"**사기위험:** {md_safe(fr.get('reason',''))}")
            st.write(f"**거래 주의:** {md_safe(fr.get('advice',''))}")
            rag_all = list(dict.fromkeys(
                (pe.get("rag") or []) + (cond.get("rag") or []) + (fr.get("rag") or [])))
            if rag_all:
                st.markdown("**RAG 지식 근거** (FAISS 검색→판정에 인용)")
                for s in rag_all:
                    st.caption(f"• {s}")
        _key = f"{idx}_{r.get('url') or r['title']}_{r['price']}"   # idx로 고유화(중복매물 key충돌 방지)
        akey = f"appraisal_{_key}"
        if st.button("A2A 정밀감정", key=f"appr_{_key}"):
            with st.spinner("A2A 감정 에이전트에 자문 중..."):
                try:
                    a = requests.post(f"{API}/api/appraise", json={
                        "title": r["title"], "price": r["price"], "platform": r["platform"],
                        "analysis": {  # 카드에서 이미 분석한 결과 → A2A 일관성
                            "verdict": pe.get("verdict"), "fair_price_range": pe.get("fair_price_range"),
                            "grade": cond.get("grade"), "battery": cond.get("battery"),
                            "battery_note": r.get("battery_note"), "risk": fr.get("risk"),
                            "fraud_score": fr.get("score"), "vision_note": r.get("vision_note"),
                            "current_median": (pe.get("current_stats") or {}).get("median"),
                            "past_median": (pe.get("past_stats") or {}).get("median"),
                        },
                    }, timeout=120).json()
                    st.session_state[akey] = a.get("appraisal", "(응답 없음)")
                except Exception as e:
                    st.session_state[akey] = f"A2A 감정 실패: {e}"
        if st.session_state.get(akey):   # 결과 유지(재실행돼도 사라지지 않게)
            st.info(md_safe(st.session_state[akey]))


try:
    _notif_n = len(fetch_notifications())
except Exception:
    _notif_n = 0
tab1, tab2, tab3 = st.tabs(["실시간 분석", "관심목록", f"알림{f' ({_notif_n})' if _notif_n else ''}"])
if query_value("tab") == "alerts":
    activate_tab("알림")

# ---------- 실시간 분석 ----------
with tab1:
    st.markdown('<div class="jh-section-title">실시간 분석</div>', unsafe_allow_html=True)
    with st.container(border=True):
        nc1, nc2 = st.columns([4, 1])
        nl = nc1.text_input(
            "무엇을 찾으세요?",
            "",
            placeholder="예: 깨끗한 맥북 에어 m2 100만원 이하   /   asus tuf a14 150만원 B급",
            help="자연어로 입력하면 검색을 누를 때 AI가 키워드·가격·등급을 자동 추출합니다. "
                 "정밀 지정은 아래 '세부 조정'에서.",
        )
        with nc2:
            st.markdown("<div style='height: 1.62rem'></div>", unsafe_allow_html=True)
            search_clicked = st.button("분석", type="primary", use_container_width=True)
        st.markdown('<div class="jh-platform-label">플랫폼</div>', unsafe_allow_html=True)
        if "daangn_region" not in st.session_state:
            try:
                st.session_state["daangn_region"] = requests.get(
                    f"{API}/api/region", timeout=10).json().get("region", "역삼동-6035")
            except Exception:
                st.session_state["daangn_region"] = "역삼동-6035"
        p1, p2, p3 = st.columns(3)
        use_daangn = p1.checkbox(
            platform_label("daangn", "당근마켓 (동네)"),
            value=True,
            key="platform_daangn",
            help="체크하면 선택한 당근 동네 기준으로 매물을 검색합니다. 해제하면 당근마켓은 제외됩니다.",
        )
        use_joongna = p2.checkbox(
            platform_label("joongna", "중고나라 (전국)"),
            value=True,
            key="platform_joongna",
            help="체크하면 중고나라 전국 매물을 함께 검색합니다. 해제하면 중고나라는 제외됩니다.",
        )
        use_bunjang = p3.checkbox(
            platform_label("bunjang", "번개장터 (전국)"),
            value=True,
            key="platform_bunjang",
            help="체크하면 번개장터 전국 매물을 함께 검색합니다. 해제하면 번개장터는 제외됩니다.",
        )
        if use_daangn:
            def _set_region(new_codes: str):
                rr = requests.post(f"{API}/api/region", json={"region": new_codes}, timeout=10).json()
                st.session_state["daangn_region"] = rr.get("region", new_codes)

            cur = st.session_state["daangn_region"]
            cur_codes = [c for c in cur.split(",") if c.strip()]
            # 현재 설정된 동네 (항상 잘 보이게)
            st.markdown(
                f'<div class="jh-inline-note">현재 당근 동네: {escape(region_display(cur))} '
                f'({len(cur_codes)}곳)</div>', unsafe_allow_html=True)
            rc1, rc2 = st.columns([3, .82])
            kw_region = rc1.text_input(
                "당근 동네 찾기 (여러 곳 추가 가능)", "",
                placeholder="동네 이름 (예: 구미동, 정자동) — 근처 동네를 추가하면 더 많이 검색",
                help="동네 이름을 넣고 '찾기' → 후보에서 골라 '추가'. 여러 동네를 더하면 그 동네들 + 근처가 함께 검색돼요.",
            )
            with rc2:
                st.markdown("<div style='height: 1.62rem'></div>", unsafe_allow_html=True)
                if st.button("찾기", use_container_width=True):
                    try:
                        res = requests.get(f"{API}/api/region/search",
                                           params={"keyword": kw_region}, timeout=10).json()
                        st.session_state["region_candidates"] = res.get("results", [])
                        if not res.get("results"):
                            st.session_state["region_notice"] = "해당 동네를 못 찾았어요. 정확한 동명으로 다시."
                            st.session_state["region_notice_error"] = True
                    except Exception as e:
                        st.session_state["region_candidates"] = []
                        st.session_state["region_notice"] = f"검색 실패: {e}"
                        st.session_state["region_notice_error"] = True
            cands = st.session_state.get("region_candidates") or []
            if cands:
                pick = st.selectbox("동네 선택 (같은 이름이 여러 곳이면 골라주세요)",
                                    [c["label"] for c in cands], key="region_pick")
                code = next((c["code"] for c in cands if c["label"] == pick), None)
                a1, a2 = st.columns(2)
                if a1.button("이 동네 추가", type="primary", use_container_width=True):
                    if code and code not in cur_codes:
                        _set_region(",".join(cur_codes + [code]))
                    st.session_state["region_candidates"] = []
                    st.session_state["region_notice"] = f"'{pick}' 추가됨"
                    st.session_state["region_notice_error"] = False
                    st.rerun()
                if a2.button("이 동네만 사용", use_container_width=True):
                    if code:
                        _set_region(code)
                    st.session_state["region_candidates"] = []
                    st.session_state["region_notice"] = f"'{pick}'(으)로 설정"
                    st.session_state["region_notice_error"] = False
                    st.rerun()
            if len(cur_codes) > 1 and st.button("동네 전체 비우기 (1곳만 남김)"):
                _set_region(cur_codes[0])
                st.rerun()
            if st.session_state.get("region_notice"):
                notice_class = ("jh-inline-note is-error"
                                if st.session_state.get("region_notice_error") else "jh-inline-note")
                st.markdown(
                    f'<div class="{notice_class}">{escape(st.session_state["region_notice"])}</div>',
                    unsafe_allow_html=True)
        else:
            st.caption("당근마켓을 선택하면 동네 기준 검색을 사용할 수 있습니다.")
        # 세부 조정(선택) — 직접 지정하면 자연어 해석보다 우선
        with st.expander("세부 조정 (선택) — 직접 지정하면 AI 해석보다 우선 적용"):
            sc1, sc2, sc3 = st.columns(3)
            kw_override = sc1.text_input("핵심 키워드", "", placeholder="비우면 자동 추출",
                                         help="입력하면 이 키워드로 검색(자연어 해석 무시).")
            maxp_override = sc2.number_input("최대 가격 (0=자동)", 0, 10_000_000, 0, step=100_000)
            grade_override = sc3.selectbox("최소 등급", ["자동", "S", "A", "B", "C"], index=0)
            st.caption("기본은 위 자연어 문장에서 AI가 자동 추출. 여기서 직접 지정하면 그 값이 우선됩니다.")
    platforms = []
    if use_daangn:
        platforms.append("daangn")
    if use_joongna:
        platforms.append("joongna")
    if use_bunjang:
        platforms.append("bunjang")
    quick = st.session_state.pop("quick_search", None)   # 사이드바 '클릭 재검색'
    if search_clicked or quick:
        # 자연어 → 조건 자동 추출(검색 시 변환), 세부조정 입력이 있으면 그게 우선
        src = (quick or nl).strip()
        parsed = {"keywords": "", "max_price": 0, "min_grade": "C"}
        if src:
            with st.spinner("요청을 해석하는 중..."):
                try:
                    parsed = requests.post(f"{API}/api/parse", json={"text": src}, timeout=30).json()
                except Exception:
                    pass
        if quick:   # 빠른 재검색 = 키워드 그대로(세부조정 무시)
            kw = (parsed.get("keywords") or src).strip()
            maxp = int(parsed.get("max_price") or 0)
            grade = parsed.get("min_grade") or "C"
        else:
            kw = (kw_override.strip() or parsed.get("keywords") or nl).strip()
            maxp = maxp_override if maxp_override > 0 else int(parsed.get("max_price") or 0)
            grade = grade_override if grade_override != "자동" else (parsed.get("min_grade") or "C")
        if not kw:
            st.warning("무엇을 찾을지 입력하세요. (자연어 또는 세부조정의 핵심 키워드)")
            st.session_state["interpretation"] = None
        elif not platforms:
            st.warning("검색할 플랫폼을 하나 이상 선택하세요.")
        else:
            st.session_state["interpretation"] = (
                f"이렇게 해석했어요 — 키워드 **{kw}** · "
                f"{('≤ ' + money_label(maxp)) if maxp else '가격 무관'} · 최소 **{grade}**급")
            with st.spinner("AI 에이전트들이 매물을 수집·분석 중... (시세·상태·배터리·사기)"):
                try:
                    res = requests.post(f"{API}/api/search", json={
                        "request": src, "keywords": kw, "max_price": int(maxp),
                        "min_grade": grade, "platforms": platforms,
                        "daangn_region": st.session_state.get("daangn_region", "역삼동-6035")
                    }, timeout=300).json()
                    st.session_state["search_results"] = res.get("results", [])
                    # 새 분석: 이전 A2A 감정 결과 초기화 + 검색 nonce 증가(카드 key 갱신 → 펼침/감정 리셋)
                    for _k in [k for k in st.session_state if k.startswith("appraisal_")]:
                        del st.session_state[_k]
                    st.session_state["search_nonce"] = st.session_state.get("search_nonce", 0) + 1
                except Exception as e:
                    st.session_state["search_results"] = None
                    st.error(f"오류: {e}  (백엔드 8500 실행 확인)")
    # 해석 결과 표시(변환 투명성) — 재실행돼도 유지
    if st.session_state.get("interpretation"):
        st.info(st.session_state["interpretation"])
    # 결과는 session_state에서 항상 렌더 → 카드 내 버튼(A2A 등) 눌러 재실행돼도 유지
    rows = st.session_state.get("search_results")
    if rows:
        st.success(f"분석 {len(rows)}건 완료 — 점수순 정렬")
        _nonce = st.session_state.get("search_nonce", 0)
        for i, r in enumerate(rows):
            render_card(r, _nonce * 1000 + i)   # 검색마다 고유 key → 이전 펼침/A2A 안 남음
    elif rows == []:
        st.info("조건에 맞는 분석 결과가 없습니다.")

# ---------- 관심목록 ----------
def render_scan(out: dict, base: int):
    """스캔 결과 단계 렌더: 🔥역대급 / 💸가격인하 / 🔔새로뜬 / 🚫구매불가 / 이미본. 1차는 기준선."""
    hl = out.get("alerts_highlight", []) or []
    nw = out.get("alerts_new", []) or []
    dp = out.get("alerts_drop", []) or []
    gn = out.get("alerts_gone", []) or []
    sn = out.get("alerts_seen", []) or []
    if out.get("first_scan"):
        baseline = hl + nw + dp + sn   # 첫 스캔: 현재 좋은 매물 전부가 기준선
        st.info(f"📌 기준선 설정됨 — 현재 괜찮은 매물 {len(baseline)}건. "
                f"**다음 스캔부터** 새로 뜬/가격 인하/구매불가 변동을 알림해요.")
        for i, r in enumerate(baseline):
            render_card(r, base + i)
    else:
        if hl:
            st.markdown('<div style="color:#d83b43;font-weight:850;font-size:1.05rem;margin:.3rem 0">'
                        f'🔥 역대급 매물 {len(hl)}건! (역대 최저가/최고점 갱신)</div>', unsafe_allow_html=True)
            for i, r in enumerate(hl):
                render_card(r, base + i)
        if dp:
            st.markdown('<div style="color:#b8860b;font-weight:850;font-size:1.02rem;margin:.3rem 0">'
                        f'💸 가격 인하 {len(dp)}건! (지켜보던 매물이 더 싸짐)</div>', unsafe_allow_html=True)
            for i, r in enumerate(dp):
                pp = r.get("_prev_price")
                if pp:
                    st.caption(f"이전 {money_label(pp)} → 현재 {money_label(r.get('price',0))}")
                render_card(r, base + 300 + i)
        if nw:
            st.markdown('<div style="color:#10845d;font-weight:850;font-size:1.02rem;margin:.3rem 0">'
                        f'🔔 새로 뜬 괜찮은 매물 {len(nw)}건</div>', unsafe_allow_html=True)
            for i, r in enumerate(nw):
                render_card(r, base + 100 + i)
        if gn:
            st.markdown('<div style="color:#8a8f98;font-weight:800;font-size:1.0rem;margin:.3rem 0">'
                        f'🚫 구매불가 {len(gn)}건 (삭제/판매완료 — 목록에서 제거됨)</div>', unsafe_allow_html=True)
            for r in gn:
                st.caption(f"🚫 {r.get('title','')[:42]} · {money_label(r.get('price',0))} — 더 이상 구매할 수 없어요")
        if not hl and not nw and not dp and not gn:
            st.info("변동 없어요. (새 매물·가격 인하·구매불가 없음)")
    if sn:
        with st.expander(f"이미 본 매물 {len(sn)}건 (현재 판매중)"):
            for i, r in enumerate(sn):
                render_card(r, base + 500 + i)


with tab2:
    st.markdown('<div class="jh-section-title">관심 조건 등록</div>', unsafe_allow_html=True)
    st.caption("조건을 저장하고 스캔하면, 새 매물 중 **AI가 '적정가·안전·좋은 상태'로 판정한 것만** 알림해요. "
               "(비싸거나 하자·위험 매물은 제외 — 양치기 알림 X)")
    with st.form("add_watch", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns([1.6, 1, .8, .8])
        # key 지정 → 재실행(자동스캔 폴링 등) 시에도 입력값 유지(기본값으로 리셋 방지)
        w_kw = c1.text_input("키워드", placeholder="예: 맥북 에어 m2",
                             key="watch_kw", help="반복 스캔할 상품 키워드.")
        w_max = c2.number_input("최대가격", 0, 10_000_000, 1_000_000, step=100_000, key="watch_max")
        c2.markdown(f'<div class="jh-price-note">예산 {money_label(w_max)}</div>', unsafe_allow_html=True)
        w_grade = c3.selectbox("최소등급", GRADES, index=1, key="watch_grade")
        with c4:
            st.markdown("<div style='height: 1.62rem'></div>", unsafe_allow_html=True)
            submitted = st.form_submit_button("추가", use_container_width=True)
        if submitted and w_kw.strip():
            new = requests.post(f"{API}/api/watchlist", json={
                "keywords": w_kw, "max_price": int(w_max), "min_grade": w_grade}).json()
            # 등록 즉시 자동 1차 스캔(기준선) — '추가만 하면' 바로 동작
            with st.spinner("관심조건 등록 + 기준선 스캔 중... (시세·상태·사기)"):
                try:
                    st.session_state[f"scan_{new['id']}"] = requests.post(
                        f"{API}/api/watchlist/{new['id']}/scan", timeout=300).json()
                except Exception as e:
                    st.warning(f"등록은 됐지만 기준선 스캔 실패: {e} (수동 스캔하세요)")
            st.rerun()

    st.divider()
    try:
        items = requests.get(f"{API}/api/watchlist", timeout=10).json()
    except Exception as e:
        items = []
        st.error(f"백엔드 연결 실패: {e}")
    if not items:
        st.info("등록된 관심 조건이 없습니다.")
    else:
        if st.button("전체 스캔", type="primary"):
            with st.spinner("모든 관심조건 스캔 중... (시세·상태·사기 분석)"):
                allout = requests.post(f"{API}/api/watchlist/scan_all", timeout=600).json()
            for o in allout.get("results", []):
                st.session_state[f"scan_{o['watch']['id']}"] = o
            push_notifications(allout.get("results", []))   # 알림함에도 누적
            st.rerun()
    for w in items:
        best = f" · 역대최저 {money_label(w['best_price'])}" if w.get("best_price") else ""
        c1, c2, c3 = st.columns([4, 1, .75])
        c1.markdown(
            f'<div class="jh-watch-row"><strong>{escape(w["keywords"])}</strong> · '
            f'≤{w["max_price"]:,}원 · {w["min_grade"]}급↑{escape(best)}</div>',
            unsafe_allow_html=True)
        if c2.button("스캔", key=f"scan{w['id']}", use_container_width=True):
            with st.spinner("스캔 중... (시세·상태·사기 분석)"):
                out1 = requests.post(f"{API}/api/watchlist/{w['id']}/scan", timeout=300).json()
            st.session_state[f"scan_{w['id']}"] = out1
            push_notifications([out1])   # 알림함에도 누적
            st.rerun()
        if c3.button("삭제", key=f"del{w['id']}", use_container_width=True):
            requests.delete(f"{API}/api/watchlist/{w['id']}")
            st.session_state.pop(f"scan_{w['id']}", None)
            st.rerun()
        if st.session_state.get(f"scan_{w['id']}"):   # 스캔결과 유지(재실행돼도)
            render_scan(st.session_state[f"scan_{w['id']}"], base=10000 + w["id"] * 1000)


# ---------- 알림 ----------
with tab3:
    try:
        notifs = fetch_notifications(timeout=10)
    except Exception as e:
        notifs = []
        st.error(f"알림 불러오기 실패: {e}")

    new_count, hot_count = notification_breakdown(notifs)
    title_col, clear_col = st.columns([5, 1])
    with title_col:
        st.markdown('<div class="jh-section-title">알림 매물</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="jh-section-sub">관심조건에서 새로 떴거나 역대급으로 판정된 매물만 모아둡니다.</div>',
            unsafe_allow_html=True,
        )
    with clear_col:
        if notifs:
            st.markdown("<div style='height:.25rem'></div>", unsafe_allow_html=True)
            if st.button("비우기", key="clear_notifications_main", use_container_width=True):
                try:
                    requests.post(f"{API}/api/notifications/clear", timeout=5)
                except Exception:
                    pass
                st.rerun()

    scan_state = "켜짐" if st.session_state.get("auto_scan") else "꺼짐"
    st.markdown(
        f"""
        <div class="jh-alert-summary">
            <div class="jh-alert-summary-card"><small>새 매물</small><strong>{new_count}건</strong></div>
            <div class="jh-alert-summary-card"><small>역대급</small><strong>{hot_count}건</strong></div>
            <div class="jh-alert-summary-card"><small>자동 스캔</small><strong>{scan_state}</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not notifs:
        st.markdown(
            """
            <div class="jh-alert-empty">
                <div>
                    <strong>아직 알림이 없어요</strong>
                    <p>관심조건을 등록하고 자동 스캔을 켜면 조건을 통과한 매물만 이곳에 쌓입니다.</p>
                </div>
                <span>대기 중</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        for i, n in enumerate(notifs):
            _t = n.get("tier")
            tier_label = {"🔥": "역대급", "💸": "가격 인하", "🚫": "구매불가"}.get(_t, "새 매물")
            tier_cls = "jh-alert-badge is-hot" if _t in ("🔥", "💸", "🚫") else "jh-alert-badge"
            when = n["ts"][:16].replace("T", " ") if n.get("ts") else ""
            watch = escape(n.get("watch", "") or "관심조건")
            st.markdown(
                f"""
                <div class="jh-alert-meta">
                    <div>
                        <span class="{tier_cls}">{tier_label}</span>
                        <span class="jh-alert-watch">{watch}</span>
                    </div>
                    <span class="jh-alert-time">{escape(when)}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            render_card(n["r"], 50000 + i)
