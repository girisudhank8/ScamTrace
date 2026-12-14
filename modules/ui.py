"""
ScamTrace UI Kit — Shared theme, sidebar, header, cards, and Plotly styling helpers.
"""
import os
import html
import streamlit as st
import config

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS_PATH = os.path.join(BASE_DIR, "assets", "style.css")

PLOTLY_PALETTE = ["#3b82f6", "#14b8a6", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4"]


def inject_css() -> None:
    """Load the shared dark-navy stylesheet into the current Streamlit page."""
    if os.path.exists(CSS_PATH):
        with open(CSS_PATH, encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def render_sidebar(db=None) -> None:
    """Render consistent SCAMTRACE branding, live case telemetry, and compliance notice."""
    with st.sidebar:
        st.markdown(
            f"""
            <div style="padding: 6px 8px 10px; border-bottom: 1px solid #1e293b; margin-bottom: 10px;">
                <div style="display:flex; align-items:center; justify-content:space-between;">
                    <span style="font-size:1.15rem; font-weight:800; color:#f8fafc; letter-spacing:0.08em;">
                        SCAM<span style="color:#14b8a6;">TRACE</span>
                    </span>
                    <span style="font-family:'JetBrains Mono',monospace; font-size:0.65rem;
                                 background:rgba(20,184,166,0.14); color:#2dd4bf;
                                 border:1px solid rgba(20,184,166,0.35); border-radius:999px;
                                 padding:1px 7px;">v{config.VERSION}</span>
                </div>
                <div style="font-size:0.71rem; color:#94a3b8; margin-top:4px; line-height:1.35;">
                    {config.APP_SUBTITLE}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if db is not None:
            try:
                c = db.get_table_counts()
                tx_n = c.get("transactions", 0)
                acc_n = c.get("accounts", 0)
                cmp_n = c.get("complaints", 0)
                ev_n = c.get("evidence", 0)
            except Exception:
                tx_n = acc_n = cmp_n = ev_n = 0

            st.markdown(
                f"""
                <div style="background:#111827; border:1px solid #1e293b; border-radius:8px; padding:10px 12px; margin-bottom:10px;">
                    <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                        <span style="font-size:0.68rem; font-weight:700; color:#94a3b8; text-transform:uppercase; letter-spacing:0.06em;">Case Telemetry</span>
                        <span style="font-size:0.68rem; color:#10b981; font-weight:600;">● LOCAL DB</span>
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;">
                        <div style="background:#0b1120; border:1px solid #1e293b; border-radius:6px; padding:6px 8px;">
                            <div style="font-size:0.64rem; color:#64748b;">TRANSACTIONS</div>
                            <div style="font-size:0.95rem; font-weight:700; color:#e2e8f0; font-variant-numeric:tabular-nums;">{tx_n:,}</div>
                        </div>
                        <div style="background:#0b1120; border:1px solid #1e293b; border-radius:6px; padding:6px 8px;">
                            <div style="font-size:0.64rem; color:#64748b;">ACCOUNTS</div>
                            <div style="font-size:0.95rem; font-weight:700; color:#e2e8f0; font-variant-numeric:tabular-nums;">{acc_n:,}</div>
                        </div>
                        <div style="background:#0b1120; border:1px solid #1e293b; border-radius:6px; padding:6px 8px;">
                            <div style="font-size:0.64rem; color:#64748b;">COMPLAINTS</div>
                            <div style="font-size:0.95rem; font-weight:700; color:#2dd4bf; font-variant-numeric:tabular-nums;">{cmp_n:,}</div>
                        </div>
                        <div style="background:#0b1120; border:1px solid #1e293b; border-radius:6px; padding:6px 8px;">
                            <div style="font-size:0.64rem; color:#64748b;">VAULT FILES</div>
                            <div style="font-size:0.95rem; font-weight:700; color:#93c5fd; font-variant-numeric:tabular-nums;">{ev_n:,}</div>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        dataset_name = (
            os.path.basename(config.DEFAULT_DATASET_PATH)
            if os.path.exists(getattr(config, "DEFAULT_DATASET_PATH", ""))
            else "LOCAL DATASET"
        )
        st.markdown(
            f"""
            <div style="background:rgba(59,130,246,0.07); border:1px solid rgba(59,130,246,0.28);
                        border-radius:8px; padding:9px 10px; font-size:0.70rem; color:#93c5fd; line-height:1.4;">
                <b>Active Dataset:</b> {html.escape(dataset_name)}<br>
                <span style="color:#94a3b8;">Max upload size: {config.MAX_FILE_SIZE_MB} MB (1 GB). Demo auto-load disabled.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_page_header(
    module_tag: str,
    title: str,
    subtitle: str,
    show_risk_disclaimer: bool = False,
    risk_disclaimer_text: str = "",
) -> None:
    """Render a consistent intelligence-platform command header and optional risk disclaimer."""
    dataset_label = (
        os.path.basename(config.DEFAULT_DATASET_PATH).upper()
        if os.path.exists(getattr(config, "DEFAULT_DATASET_PATH", ""))
        else "CUSTOM DATASET"
    )
    st.markdown(
        f"""
        <div class="st-page-header">
            <div>
                <div class="st-module-eyebrow">{html.escape(module_tag)}</div>
                <div class="st-page-title">{html.escape(title)}</div>
                <div class="st-page-subtitle">{html.escape(subtitle)}</div>
            </div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                <span class="st-pill st-pill-live">● LOCAL ENGINE</span>
                <span class="st-pill st-pill-synthetic">{html.escape(dataset_label)}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if show_risk_disclaimer and risk_disclaimer_text:
        st.markdown(
            f"""
            <div class="st-alert-strip critical">
                {html.escape(risk_disclaimer_text)}
            </div>
            """,
            unsafe_allow_html=True,
        )


def init_page(
    db,
    module_tag: str,
    title: str,
    subtitle: str,
    show_risk_disclaimer: bool = False,
    risk_disclaimer_text: str = "",
) -> None:
    """Apply CSS, render unified sidebar, and render page header."""
    inject_css()
    render_sidebar(db)
    render_page_header(
        module_tag=module_tag,
        title=title,
        subtitle=subtitle,
        show_risk_disclaimer=show_risk_disclaimer,
        risk_disclaimer_text=risk_disclaimer_text,
    )


def kpi_card(
    label: str,
    value: str,
    sub: str = "",
    accent: str = "#3b82f6",
    value_color: str = "#f8fafc",
) -> str:
    """Return HTML for a polished KPI metric card."""
    return (
        f'<div class="st-kpi-card">'
        f'<div class="st-kpi-accent" style="background:{accent};"></div>'
        f'<div class="st-kpi-label">{html.escape(str(label))}</div>'
        f'<div class="st-kpi-value" style="color:{value_color};">{html.escape(str(value))}</div>'
        f'<div class="st-kpi-sub">{html.escape(str(sub))}</div>'
        f"</div>"
    )


def status_badge(text: str, variant: str = "info") -> str:
    """Return compact inline HTML badge for risk/status tags."""
    colors = {
        "critical": ("rgba(239,68,68,0.16)", "#fca5a5", "rgba(239,68,68,0.45)"),
        "warning": ("rgba(245,158,11,0.16)", "#fcd34d", "rgba(245,158,11,0.45)"),
        "success": ("rgba(16,185,129,0.16)", "#6ee7b7", "rgba(16,185,129,0.45)"),
        "teal": ("rgba(20,184,166,0.16)", "#5eead4", "rgba(20,184,166,0.45)"),
        "info": ("rgba(59,130,246,0.16)", "#93c5fd", "rgba(59,130,246,0.45)"),
    }
    bg, fg, border = colors.get(variant, colors["info"])
    return (
        f'<span style="background:{bg};color:{fg};border:1px solid {border};'
        f'font-size:0.68rem;font-weight:700;padding:2px 8px;border-radius:999px;'
        f'letter-spacing:0.04em;white-space:nowrap;">{html.escape(str(text))}</span>'
    )


def style_plotly(fig, height: int = 300, title: str | None = None):
    """Apply consistent dark-navy intelligence styling to a Plotly figure."""
    layout_kwargs = dict(
        template="plotly_dark",
        paper_bgcolor="#111827",
        plot_bgcolor="#0b1120",
        height=height,
        font=dict(
            family="Inter, -apple-system, BlinkMacSystemFont, sans-serif",
            color="#cbd5e1",
            size=11,
        ),
        margin=dict(l=14, r=14, t=38 if title else 14, b=14),
        hoverlabel=dict(
            bgcolor="#0f172a",
            bordercolor="#334155",
            font=dict(color="#f8fafc", size=12),
        ),
        legend=dict(
            bgcolor="rgba(17,24,39,0.7)",
            bordercolor="#1e293b",
            borderwidth=1,
            font=dict(size=11, color="#cbd5e1"),
        ),
    )
    if title:
        layout_kwargs["title"] = dict(
            text=title,
            font=dict(size=13, color="#f1f5f9"),
            x=0.01,
            xanchor="left",
        )
    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(gridcolor="#1e293b", zerolinecolor="#1e293b")
    fig.update_yaxes(gridcolor="#1e293b", zerolinecolor="#1e293b")
    return fig
