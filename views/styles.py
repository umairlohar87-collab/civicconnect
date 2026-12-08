"""Unified civic-tech design system, smooth CSS animations, and UI card/badge helpers."""

from __future__ import annotations

import html
import re
import streamlit as st

from civicconnect.constants import (
    PRIORITY_BADGE_COLORS,
    PRIORITY_LABELS,
    ROLE_LABELS,
    STATUS_BADGE_COLORS,
    STATUS_SHORT,
)

ROLE_BADGE_STYLES: dict[str, tuple[str, str, str]] = {
    "CITIZEN": ("#ECFDF5", "#065F46", "#A7F3D0"),
    "EMPLOYEE": ("#F5F3FF", "#5B21B6", "#DDD6FE"),
    "DEPT_ADMIN": ("#EEF2FF", "#3730A3", "#C7D2FE"),
    "MONITOR": ("#FFFBEB", "#92400E", "#FDE68A"),
    "SUPER_ADMIN": ("#EFF6FF", "#1E3A8A", "#BFDBFE"),
}


def _route_slug(route_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", route_name.lower()).strip("_")
    return slug or "home"


def inject_css(active_route: str = "Home") -> None:
    slug = _route_slug(active_route)
    anim_enter = f"ccPageEnter_{slug}"
    anim_card = f"ccCardRise_{slug}"

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        /* Hide default Streamlit chrome */
        #MainMenu,
        header[data-testid="stHeader"],
        footer,
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        section[data-testid="stSidebar"],
        [data-testid="collapsedControl"] {{
            display: none !important;
            visibility: hidden !important;
        }}

        /* Route-scoped entrance keyframes (re-triggers cleanly on route switch) */
        @keyframes {anim_enter} {{
            0% {{
                opacity: 0;
                transform: translateY(10px);
            }}
            100% {{
                opacity: 1;
                transform: translateY(0);
            }}
        }}

        @keyframes {anim_card} {{
            0% {{
                opacity: 0;
                transform: translateY(8px) scale(0.992);
            }}
            100% {{
                opacity: 1;
                transform: translateY(0) scale(1);
            }}
        }}

        @keyframes ccTabFade {{
            0% {{
                opacity: 0;
                transform: translateY(5px);
            }}
            100% {{
                opacity: 1;
                transform: translateY(0);
            }}
        }}

        @keyframes ccBadgeIn {{
            0% {{
                opacity: 0;
                transform: scale(0.95);
            }}
            100% {{
                opacity: 1;
                transform: scale(1);
            }}
        }}

        html, body, [class*="css"] {{
            font-family: 'Inter', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
            color: #0F172A;
        }}

        .stApp {{
            background-color: #F8FAFC;
        }}

        .block-container {{
            padding-top: 1.05rem !important;
            padding-bottom: 2.5rem !important;
            padding-left: 2rem !important;
            padding-right: 2rem !important;
            max-width: 1320px !important;
        }}

        /* Top Brand & Navigation */
        .cc-brand {{
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }}

        .cc-brand-logo {{
            width: 38px;
            height: 38px;
            border-radius: 10px;
            background: linear-gradient(135deg, #0F172A 0%, #1D4ED8 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            color: #FFFFFF;
            font-weight: 800;
            font-size: 1.05rem;
            box-shadow: 0 3px 8px rgba(37, 99, 235, 0.25);
            flex-shrink: 0;
            transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.2s ease;
        }}

        .cc-brand:hover .cc-brand-logo {{
            transform: translateY(-1px) scale(1.03);
            box-shadow: 0 5px 14px rgba(37, 99, 235, 0.32);
        }}

        .cc-brand-title {{
            font-size: 1.12rem;
            font-weight: 800;
            color: #0F172A;
            letter-spacing: -0.02em;
            line-height: 1.15;
        }}

        .cc-brand-sub {{
            font-size: 0.75rem;
            color: #64748B;
            font-weight: 500;
        }}

        .cc-user-meta {{
            display: flex;
            align-items: center;
            justify-content: flex-end;
            gap: 0.5rem;
            flex-wrap: wrap;
        }}

        .cc-user-name {{
            font-size: 0.86rem;
            font-weight: 700;
            color: #0F172A;
        }}

        .cc-notif-pill {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            padding: 3px 10px;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 700;
            background: #FEF2F2;
            color: #B91C1C;
            border: 1px solid #FECACA;
            transition: transform 0.18s ease, box-shadow 0.18s ease;
        }}

        .cc-notif-pill:hover {{
            transform: translateY(-1px);
            box-shadow: 0 2px 6px rgba(185, 28, 28, 0.15);
        }}

        .cc-notif-pill-clear {{
            background: #F1F5F9;
            color: #475569;
            border: 1px solid #E2E8F0;
        }}

        .cc-nav-divider {{
            height: 1px;
            background: #E2E8F0;
            margin: 0.25rem 0 0.85rem 0;
        }}

        /* Hero / Page Header Banner */
        .cc-header {{
            background: linear-gradient(135deg, #0F172A 0%, #1E293B 55%, #1E3A8A 100%);
            color: #FFFFFF;
            padding: 1.35rem 1.65rem;
            border-radius: 14px;
            margin-bottom: 1.25rem;
            box-shadow: 0 8px 22px rgba(15, 23, 42, 0.1);
            border: 1px solid rgba(255, 255, 255, 0.08);
            animation: {anim_enter} 240ms cubic-bezier(0.22, 1, 0.36, 1) both;
        }}

        .cc-header-kicker {{
            font-size: 0.72rem;
            text-transform: uppercase;
            letter-spacing: 0.09em;
            color: #93C5FD;
            font-weight: 700;
            margin-bottom: 0.25rem;
        }}

        .cc-header h1 {{
            margin: 0;
            font-size: 1.48rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            color: #FFFFFF;
        }}

        .cc-header p {{
            margin: 0.35rem 0 0 0;
            font-size: 0.9rem;
            color: #CBD5E1;
        }}

        /* KPI Cards with Smooth Entrance & Hover Elevation */
        .cc-kpi {{
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 13px;
            padding: 1rem 1.15rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            margin-bottom: 0.75rem;
            animation: {anim_card} 260ms cubic-bezier(0.22, 1, 0.36, 1) both;
            transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.2s ease,
                        border-color 0.2s ease;
        }}

        .cc-kpi:hover {{
            transform: translateY(-2px);
            box-shadow: 0 10px 22px rgba(15, 23, 42, 0.08);
            border-color: #CBD5E1;
        }}

        .cc-kpi-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 0.45rem;
        }}

        .cc-kpi-label {{
            font-size: 0.75rem;
            font-weight: 700;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}

        .cc-kpi-icon {{
            width: 30px;
            height: 30px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.95rem;
            font-weight: 700;
            transition: transform 0.2s ease;
        }}

        .cc-kpi:hover .cc-kpi-icon {{
            transform: scale(1.08);
        }}

        .cc-kpi-value {{
            font-size: 1.65rem;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.15;
            letter-spacing: -0.02em;
        }}

        .cc-kpi-sub {{
            font-size: 0.77rem;
            color: #64748B;
            margin-top: 0.25rem;
        }}

        /* Feature, Section, & Step Cards */
        .cc-card {{
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 13px;
            padding: 1.15rem 1.3rem;
            margin-bottom: 0.9rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            animation: {anim_card} 260ms cubic-bezier(0.22, 1, 0.36, 1) both;
            transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.2s ease,
                        border-color 0.2s ease;
        }}

        .cc-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(15, 23, 42, 0.07);
            border-color: #CBD5E1;
        }}

        .cc-card h4 {{
            margin: 0 0 0.5rem 0;
            color: #0F172A;
            font-size: 0.98rem;
            font-weight: 700;
        }}

        .cc-card p, .cc-card li {{
            color: #475569;
            font-size: 0.87rem;
            line-height: 1.55;
        }}

        .cc-step-card {{
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.8rem 0.85rem;
            transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1),
                        background-color 0.2s ease,
                        border-color 0.2s ease,
                        box-shadow 0.2s ease;
        }}

        .cc-step-card:hover {{
            transform: translateY(-2px);
            background: #FFFFFF;
            border-color: #93C5FD;
            box-shadow: 0 6px 16px rgba(37, 99, 235, 0.08);
        }}

        .cc-section-title {{
            font-size: 1.04rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0.25rem 0 0.15rem 0;
            letter-spacing: -0.01em;
        }}

        .cc-section-cap {{
            font-size: 0.82rem;
            color: #64748B;
            margin-bottom: 0.75rem;
        }}

        .cc-timeline-item {{
            border-left: 3px solid #2563EB;
            padding: 0.45rem 0.85rem;
            margin-bottom: 0.45rem;
            background: #F8FAFC;
            border-radius: 0 8px 8px 0;
            transition: background-color 0.18s ease, transform 0.18s ease;
        }}

        .cc-timeline-item:hover {{
            background: #EFF6FF;
            transform: translateX(2px);
        }}

        /* Semantic Pills / Badges */
        .cc-badge {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            padding: 3px 10px;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
            border: 1px solid transparent;
            margin-right: 5px;
            line-height: 1.35;
            animation: ccBadgeIn 180ms cubic-bezier(0.22, 1, 0.36, 1) both;
            transition: transform 0.16s ease, box-shadow 0.16s ease;
        }}

        .cc-badge:hover {{
            transform: translateY(-1px);
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.08);
        }}

        .cc-badge-dot {{
            width: 6px;
            height: 6px;
            border-radius: 9999px;
            display: inline-block;
        }}

        /* Streamlit Bordered Containers & Forms */
        [data-testid="stVerticalBlockBorderWrapper"] {{
            background: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 13px !important;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            transition: box-shadow 0.2s ease, border-color 0.2s ease;
        }}

        /* Animate page content containers smoothly on route changes (keep first navbar wrapper steady) */
        .main .block-container > div > div > [data-testid="stVerticalBlock"] > [data-testid="stVerticalBlockBorderWrapper"]:not(:first-child),
        [data-testid="stForm"] {{
            animation: {anim_enter} 240ms cubic-bezier(0.22, 1, 0.36, 1) both;
        }}

        [data-testid="stForm"] {{
            background: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 13px !important;
            padding: 1.2rem 1.3rem !important;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        }}

        [data-testid="stMetric"] {{
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 3px solid #2563EB;
            border-radius: 12px;
            padding: 0.85rem 1rem;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
            animation: {anim_card} 250ms cubic-bezier(0.22, 1, 0.36, 1) both;
        }}

        /* Buttons & Navigation Pills Micro-Interactions */
        .stButton > button,
        .stFormSubmitButton > button,
        .stDownloadButton > button {{
            border-radius: 9px !important;
            font-weight: 600 !important;
            font-size: 0.84rem !important;
            padding: 0.44rem 0.85rem !important;
            transition: transform 0.18s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.2s ease,
                        background-color 0.2s ease,
                        border-color 0.2s ease,
                        color 0.2s ease !important;
            white-space: nowrap !important;
        }}

        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"] {{
            background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%) !important;
            border: 1px solid #1D4ED8 !important;
            color: #FFFFFF !important;
            box-shadow: 0 3px 10px rgba(37, 99, 235, 0.24) !important;
        }}

        .stButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primary"]:hover {{
            background: linear-gradient(135deg, #1E40AF 0%, #1D4ED8 100%) !important;
            transform: translateY(-1px) !important;
            box-shadow: 0 6px 16px rgba(37, 99, 235, 0.34) !important;
        }}

        .stButton > button[kind="secondary"],
        .stDownloadButton > button {{
            background: #FFFFFF !important;
            border: 1px solid #CBD5E1 !important;
            color: #1E293B !important;
        }}

        .stButton > button[kind="secondary"]:hover,
        .stDownloadButton > button:hover {{
            background: #F1F5F9 !important;
            border-color: #93C5FD !important;
            color: #0F172A !important;
            transform: translateY(-1px) !important;
            box-shadow: 0 3px 8px rgba(15, 23, 42, 0.06) !important;
        }}

        .stButton > button:active,
        .stFormSubmitButton > button:active,
        .stDownloadButton > button:active {{
            transform: translateY(0) scale(0.982) !important;
        }}

        /* Inputs & Dropzones */
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input,
        [data-testid="stDateInput"] input {{
            background-color: #FFFFFF !important;
            border-radius: 9px !important;
            border-color: #CBD5E1 !important;
            transition: border-color 0.18s ease, box-shadow 0.18s ease !important;
        }}

        [data-testid="stFileUploaderDropzone"] {{
            background-color: #F8FAFC !important;
            border: 1.5px dashed #93C5FD !important;
            border-radius: 12px !important;
            transition: border-color 0.2s ease, background-color 0.2s ease !important;
        }}

        [data-testid="stFileUploaderDropzone"]:hover {{
            background-color: #EFF6FF !important;
            border-color: #2563EB !important;
        }}

        /* Tabs & Tab Panels */
        .stTabs [data-baseweb="tab-list"] {{
            gap: 6px;
            background: #F1F5F9;
            padding: 5px;
            border-radius: 11px;
            border: 1px solid #E2E8F0;
        }}

        .stTabs [data-baseweb="tab"] {{
            background-color: transparent;
            border: none !important;
            border-radius: 8px;
            padding: 7px 14px;
            font-weight: 600;
            color: #475569;
            font-size: 0.85rem;
            transition: all 0.2s ease !important;
        }}

        .stTabs [data-baseweb="tab"]:hover {{
            color: #0F172A;
            background-color: rgba(255, 255, 255, 0.65);
        }}

        .stTabs [aria-selected="true"] {{
            background-color: #FFFFFF !important;
            color: #0F172A !important;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.08);
        }}

        .stTabs [data-baseweb="tab-panel"] {{
            animation: ccTabFade 200ms cubic-bezier(0.22, 1, 0.36, 1) both;
        }}

        /* DataFrames, Expanders & Alerts */
        [data-testid="stDataFrame"] {{
            border: 1px solid #E2E8F0;
            border-radius: 11px;
            overflow: hidden;
            animation: {anim_card} 250ms cubic-bezier(0.22, 1, 0.36, 1) both;
        }}

        [data-testid="stExpander"] {{
            background: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 12px !important;
            transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }}

        [data-testid="stAlert"] {{
            border-radius: 10px !important;
            animation: ccTabFade 200ms cubic-bezier(0.22, 1, 0.36, 1) both;
        }}

        /* Accessibility: Respect prefers-reduced-motion */
        @media (prefers-reduced-motion: reduce) {{
            *,
            *::before,
            *::after {{
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
                scroll-behavior: auto !important;
            }}
            .cc-kpi:hover,
            .cc-card:hover,
            .cc-step-card:hover,
            .cc-badge:hover,
            .stButton > button:hover,
            .stFormSubmitButton > button:hover {{
                transform: none !important;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str, kicker: str = "CivicConnect Portal") -> None:
    st.markdown(
        f"""
        <div class="cc-header">
            <div class="cc-header-kicker">{html.escape(kicker)}</div>
            <h1>{html.escape(title)}</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kpi_card(
    label: str,
    value: str | int,
    icon: str = "•",
    accent: str = "#2563EB",
    tint: str = "#EFF6FF",
    subtext: str | None = None,
) -> None:
    sub_html = f'<div class="cc-kpi-sub">{html.escape(subtext)}</div>' if subtext else ""
    st.markdown(
        f"""
        <div class="cc-kpi" style="border-top: 3px solid {accent};">
            <div class="cc-kpi-top">
                <span class="cc-kpi-label">{html.escape(label)}</span>
                <span class="cc-kpi-icon" style="background:{tint};color:{accent};">{html.escape(icon)}</span>
            </div>
            <div class="cc-kpi-value">{html.escape(str(value))}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_header(title: str, caption: str | None = None) -> None:
    st.markdown(f'<div class="cc-section-title">{html.escape(title)}</div>', unsafe_allow_html=True)
    if caption:
        st.markdown(f'<div class="cc-section-cap">{html.escape(caption)}</div>', unsafe_allow_html=True)


def info_card(title: str, items: list[str]) -> None:
    lis = "".join(f"<li>{html.escape(it)}</li>" for it in items)
    st.markdown(
        f"""
        <div class="cc-card">
            <h4>{html.escape(title)}</h4>
            <ul style="margin:0;padding-left:1.15rem;">{lis}</ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def role_badge(role: str) -> str:
    bg, fg, border = ROLE_BADGE_STYLES.get(role, ("#F1F5F9", "#1E293B", "#CBD5E1"))
    label = ROLE_LABELS.get(role, role)
    return (
        f'<span class="cc-badge" style="background:{bg};color:{fg};border-color:{border};">'
        f'<span class="cc-badge-dot" style="background:{fg};"></span>{html.escape(label)}</span>'
    )


def status_badge(status: str) -> str:
    bg, fg, border = STATUS_BADGE_COLORS.get(status, ("#f1f5f9", "#1e293b", "#cbd5e1"))
    label = STATUS_SHORT.get(status, status)
    return (
        f'<span class="cc-badge" style="background:{bg};color:{fg};border-color:{border};">'
        f'<span class="cc-badge-dot" style="background:{fg};"></span>{html.escape(label)}</span>'
    )


def priority_badge(priority: str) -> str:
    bg, fg, border = PRIORITY_BADGE_COLORS.get(priority, ("#f8fafc", "#334155", "#cbd5e1"))
    label = PRIORITY_LABELS.get(priority, priority)
    return f'<span class="cc-badge" style="background:{bg};color:{fg};border-color:{border};">{html.escape(label)} Priority</span>'


def overdue_badge() -> str:
    return (
        '<span class="cc-badge" style="background:#FEF2F2;color:#991B1B;border-color:#FCA5A5;">'
        '<span class="cc-badge-dot" style="background:#DC2626;"></span>OVERDUE</span>'
    )
