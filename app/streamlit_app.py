"""Hong Kong Cross-Border Flow & Retail Leakage Engine — Bilingual Streamlit App (EN / 繁體中文)."""

from __future__ import annotations

import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import (
    DUCKDB_PATH,
    MANIFEST_PATH,
    MODEL_DIR,
    PBI_EXPORT_DIR,
    REOPENING_DATE,
    RETAIL_CATEGORIES,
    SHENZHEN_IVS_RESUMPTION_DATE,
)
from src.i18n import (
    ARCHETYPE_ZH,
    CATEGORY_ZH,
    CHECKPOINT_ZH,
    DECOMP_ZH,
    DOW_ZH,
    PERIOD_ZH,
    POLICY_ZH,
    SHOCK_ZH,
    WEATHER_ZH,
    localize_playbook,
    t,
    translate_label,
)
from src.models.simulator import (
    PERIOD_BORDER_SHOCKS,
    POLICY_REGIMES,
    WEATHER_SHOCKS,
    simulate_store_scenario,
)

st.set_page_config(
    page_title="HK Cross-Border Flow & Retail Leakage Engine",
    page_icon="🇭🇰",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
    div[data-testid="stMetricValue"] { font-size: 1.65rem; font-weight: 700; }
    .provenance-badge {
        padding: 0.55rem 0.8rem;
        border-radius: 8px;
        font-size: 0.82rem;
        line-height: 1.35;
        margin-bottom: 0.75rem;
    }
    .badge-live { background: #0f3d2e; color: #b7f5d8; border: 1px solid #1f7a5c; }
    .badge-demo { background: #3b2a0a; color: #fde68a; border: 1px solid #b45309; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {"data_mode": "unknown", "generated_at_utc": "N/A"}


@st.cache_data(show_spinner=False)
def load_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict], list[dict]]:
    """Load analytical marts from DuckDB (preferred) or Power BI CSV exports (fallback)."""
    daily_df = None
    monthly_df = None
    cp_df = None

    if DUCKDB_PATH.exists():
        try:
            import duckdb

            con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
            try:
                daily_df = con.execute("SELECT * FROM mart_daily_ncpi ORDER BY date").fetchdf()
                monthly_df = con.execute(
                    "SELECT * FROM mart_monthly_retail_panel ORDER BY retail_category, year_month"
                ).fetchdf()
                cp_df = con.execute("SELECT * FROM mart_checkpoint_mix ORDER BY year_month").fetchdf()
            finally:
                con.close()
        except Exception:
            daily_df = None

    if daily_df is None:
        daily_df = pd.read_csv(PBI_EXPORT_DIR / "fact_daily_border_flow.csv")
        monthly_df = pd.read_csv(PBI_EXPORT_DIR / "fact_monthly_retail_ncpi.csv")
        cp_df = pd.read_csv(PBI_EXPORT_DIR / "fact_checkpoint_mix.csv")

    daily_df["date"] = pd.to_datetime(daily_df["date"])

    shocks = json.loads((MODEL_DIR / "daily_causal_shocks.json").read_text(encoding="utf-8"))
    elasts = json.loads((MODEL_DIR / "category_elasticities.json").read_text(encoding="utf-8"))
    return daily_df, monthly_df, cp_df, shocks, elasts


def render_sidebar(
    manifest: dict, daily_df: pd.DataFrame
) -> tuple[str, str, pd.Timestamp, pd.Timestamp]:
    if "lang" not in st.session_state:
        st.session_state["lang"] = "en"
    lang = st.session_state["lang"]

    if st.sidebar.button(t("lang_button", lang), use_container_width=True):
        st.session_state["lang"] = "zh_HK" if lang == "en" else "en"
        st.rerun()

    st.sidebar.title(t("sidebar_title", lang))
    st.sidebar.caption(t("sidebar_caption", lang))

    mode = manifest.get("data_mode", "calibrated_demo")
    if mode == "official_live":
        st.sidebar.markdown(
            f'<div class="provenance-badge badge-live"><b>{t("badge_live_title", lang)}</b><br/>'
            f'{t("badge_live_sub", lang)}<br/>{str(manifest.get("generated_at_utc", ""))[:10]}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.sidebar.markdown(
            f'<div class="provenance-badge badge-demo"><b>{t("badge_demo_title", lang)}</b><br/>'
            f'{t("badge_demo_sub", lang)}</div>',
            unsafe_allow_html=True,
        )

    regime_choice = st.sidebar.radio(
        t("analysis_window", lang),
        options=["post", "full"],
        format_func=lambda v: t("window_post" if v == "post" else "window_full", lang),
        index=0,
    )

    min_dt = daily_df["date"].min().date()
    max_dt = daily_df["date"].max().date()
    default_start = pd.to_datetime(REOPENING_DATE).date() if regime_choice == "post" else min_dt
    date_range = st.sidebar.date_input(
        t("date_range", lang),
        value=(default_start, max_dt),
        min_value=min_dt,
        max_value=max_dt,
    )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_ts, end_ts = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
    else:
        start_ts, end_ts = pd.Timestamp(default_start), pd.Timestamp(max_dt)

    st.sidebar.divider()
    st.sidebar.markdown(t("ncpi_weights_md", lang))
    return lang, regime_choice, start_ts, end_ts


def render_executive_brief(
    daily_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    elasts: list[dict],
    regime_choice: str,
    lang: str,
) -> None:
    post_daily = daily_df[daily_df["date"] >= REOPENING_DATE]
    latest_90 = post_daily.tail(90)
    prev_90 = post_daily.iloc[-180:-90] if len(post_daily) >= 180 else latest_90

    avg_wknd_nb = latest_90[latest_90["is_fri_to_sun"] == 1]["northbound_res_dep"].mean()
    prev_wknd_nb = prev_90[prev_90["is_fri_to_sun"] == 1]["northbound_res_dep"].mean()
    avg_ncpi = latest_90["ncpi_raw"].mean()
    offset_ratio = latest_90["tourism_offset_ratio"].mean()

    all_retail = monthly_df[monthly_df["retail_category"] == "All Retail Outlets"].copy()
    latest_retail = all_retail.iloc[-1]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        t("kpi_wknd_nb", lang),
        f"{avg_wknd_nb:,.0f}/d" if lang == "en" else f"{avg_wknd_nb:,.0f} 人次/日",
        delta=f"{100 * (avg_wknd_nb - prev_wknd_nb) / max(1, prev_wknd_nb):+.1f}% {t('kpi_wknd_delta', lang)}",
        delta_color="inverse",
    )
    c2.metric(
        t("kpi_ncpi", lang),
        f"{avg_ncpi:+,.0f}",
        delta=t("kpi_ncpi_pos" if avg_ncpi > 0 else "kpi_ncpi_neg", lang),
    )
    c3.metric(
        t("kpi_offset", lang),
        f"{offset_ratio:.2f}x",
        delta=t("kpi_offset_sub", lang),
    )
    c4.metric(
        f"{t('kpi_retail_rec', lang)} ({latest_retail['year_month']})",
        f"{100 * latest_retail['precovid_sales_recovery_ratio']:.1f}%",
        delta=f"HK${latest_retail['sales_value_hkd_m']:,.0f}M/mo",
    )

    st.divider()
    col_left, col_right = st.columns([1.2, 1.0])

    with col_left:
        st.subheader(t("chart_retail_title", lang))
        plot_df = (
            all_retail[all_retail["regime"] == "post_reopening"]
            if regime_choice == "post"
            else all_retail
        )
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=plot_df["year_month"],
                y=plot_df["sales_value_hkd_m"],
                mode="lines+markers",
                name=t("chart_retail_actual", lang),
                line=dict(color="#2563eb", width=2.5),
            )
        )
        fig.add_trace(
            go.Scatter(
                x=plot_df["year_month"],
                y=plot_df["precovid_avg_sales_hkd_m"],
                mode="lines",
                name=t("chart_retail_bench", lang),
                line=dict(color="#94a3b8", width=2, dash="dash"),
            )
        )
        fig.update_layout(
            height=380,
            margin=dict(l=10, r=10, t=25, b=20),
            yaxis_title=t("chart_retail_y", lang),
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
        )
        st.plotly_chart(fig, use_container_width=True)

    with col_right:
        st.subheader(t("chart_quad_title", lang))
        el_df = pd.DataFrame([e for e in elasts if e["retail_category"] != "All Retail Outlets"])
        el_df["cat_label"] = el_df["retail_category"].map(
            lambda v: translate_label(str(v), CATEGORY_ZH, lang)
        )
        el_df["arch_label"] = el_df["demand_archetype"].map(
            lambda v: translate_label(str(v), ARCHETYPE_ZH, lang)
        )
        fig_q = px.scatter(
            el_df,
            x="nb_leakage_elasticity",
            y="inbound_vis_elasticity",
            size="avg_monthly_sales_hkd_m",
            color="arch_label",
            text="cat_label",
            hover_data=["r2", "precovid_recovery_ratio"],
            labels={
                "nb_leakage_elasticity": t("chart_quad_x", lang),
                "inbound_vis_elasticity": t("chart_quad_y", lang),
            },
        )
        fig_q.update_traces(textposition="top center", textfont_size=10)
        fig_q.add_vline(x=el_df["nb_leakage_elasticity"].median(), line_dash="dot", line_color="#64748b")
        fig_q.add_hline(y=el_df["inbound_vis_elasticity"].median(), line_dash="dot", line_color="#64748b")
        fig_q.update_layout(
            height=380,
            margin=dict(l=10, r=10, t=25, b=20),
            legend_title=t("archetype_legend", lang),
        )
        st.plotly_chart(fig_q, use_container_width=True)

    st.info(t("exec_insight", lang))


def render_border_radar(
    daily_df: pd.DataFrame,
    cp_df: pd.DataFrame,
    start_ts: pd.Timestamp,
    end_ts: pd.Timestamp,
    lang: str,
) -> None:
    sub = daily_df[(daily_df["date"] >= start_ts) & (daily_df["date"] <= end_ts)].copy()

    st.subheader(t("chart_ncpi_title", lang))
    fig_ncpi = go.Figure()
    fig_ncpi.add_trace(
        go.Bar(
            x=sub["date"],
            y=sub["ncpi_raw"],
            name=t("chart_ncpi_raw", lang),
            marker_color=["#10b981" if v >= 0 else "#ef4444" for v in sub["ncpi_raw"]],
            opacity=0.35,
        )
    )
    fig_ncpi.add_trace(
        go.Scatter(
            x=sub["date"],
            y=sub["ncpi_7d_ma"],
            mode="lines",
            name=t("chart_ncpi_7d", lang),
            line=dict(color="#2563eb", width=2),
        )
    )
    fig_ncpi.add_trace(
        go.Scatter(
            x=sub["date"],
            y=sub["ncpi_30d_ma"],
            mode="lines",
            name=t("chart_ncpi_30d", lang),
            line=dict(color="#f59e0b", width=2.5),
        )
    )
    if start_ts <= pd.Timestamp(SHENZHEN_IVS_RESUMPTION_DATE) <= end_ts:
        fig_ncpi.add_vline(
            x=pd.Timestamp(SHENZHEN_IVS_RESUMPTION_DATE).timestamp() * 1000,
            line_dash="dash",
            line_color="#8b5cf6",
            annotation_text=t("ivs_annotation", lang),
        )
    fig_ncpi.update_layout(
        height=390,
        margin=dict(l=10, r=10, t=25, b=20),
        yaxis_title=t("chart_ncpi_y", lang),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig_ncpi, use_container_width=True)

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader(t("chart_cp_title", lang))
        cp_sub = cp_df[
            (cp_df["year_month"] >= start_ts.strftime("%Y-%m"))
            & (cp_df["year_month"] <= end_ts.strftime("%Y-%m"))
        ].copy()
        top_cps = (
            cp_sub.groupby("control_point")["hk_res_dep"]
            .sum()
            .sort_values(ascending=False)
            .head(7)
            .index.tolist()
        )
        cp_plot = cp_sub[cp_sub["control_point"].isin(top_cps)].copy()
        cp_plot["cp_label"] = cp_plot["control_point"].map(
            lambda v: translate_label(str(v), CHECKPOINT_ZH, lang)
        )
        fig_cp = px.area(
            cp_plot,
            x="year_month",
            y="share_hk_res_dep_pct",
            color="cp_label",
            labels={"share_hk_res_dep_pct": t("chart_cp_y", lang), "year_month": ""},
        )
        fig_cp.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=20), legend_title="")
        st.plotly_chart(fig_cp, use_container_width=True)

    with col_b:
        st.subheader(t("chart_hm_title", lang))
        post_sub = sub[sub["regime"] == "post_reopening"] if (sub["regime"] == "post_reopening").any() else sub
        dow_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        heat = (
            post_sub.pivot_table(
                index="year",
                columns="day_name",
                values="northbound_res_dep",
                aggfunc="mean",
            )
            .reindex(columns=dow_order)
            .round(0)
        )
        if lang == "zh_HK":
            heat.columns = [DOW_ZH[c] for c in heat.columns]
        fig_h = px.imshow(
            heat,
            text_auto=",.0f",
            color_continuous_scale="YlOrRd",
            aspect="auto",
            labels=dict(
                x=t("chart_hm_x", lang),
                y=t("chart_hm_y", lang),
                color=t("chart_hm_color", lang),
            ),
        )
        fig_h.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=20))
        st.plotly_chart(fig_h, use_container_width=True)


def render_causal_lab(shocks: list[dict], elasts: list[dict], lang: str) -> None:
    st.subheader(t("shock_header", lang))
    by_id = {s["shock_id"]: s for s in shocks}

    def _shock_title(sid: str) -> str:
        if lang == "zh_HK" and sid in SHOCK_ZH:
            return SHOCK_ZH[sid]["title"]
        return str(by_id[sid]["title"])

    chosen_id = st.selectbox(
        t("shock_select", lang),
        options=list(by_id.keys()),
        format_func=_shock_title,
    )
    shock = by_id[chosen_id]
    metric_label = (
        SHOCK_ZH[chosen_id]["metric_label"]
        if (lang == "zh_HK" and chosen_id in SHOCK_ZH)
        else str(shock["metric_label"])
    )
    narrative = (
        SHOCK_ZH[chosen_id]["narrative"]
        if (lang == "zh_HK" and chosen_id in SHOCK_ZH)
        else str(shock["narrative"])
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(t("shock_actual", lang), f"{shock['daily_avg_actual']:,.0f}")
    m2.metric(t("shock_cf", lang), f"{shock['daily_avg_counterfactual']:,.0f}")
    m3.metric(
        t("shock_eff", lang),
        f"{shock['daily_avg_effect']:+,.0f}",
        delta=f"{shock['pct_effect']:+.1f}% | p={shock['p_value']:.4f}",
    )
    m4.metric(
        f"{t('shock_cum', lang)} ({shock['shock_days']}d)",
        f"{shock['cumulative_effect']:+,.0f}",
        delta=f"{shock['method']}",
    )
    st.caption(narrative)

    s_df = pd.DataFrame(shock["daily_series"])
    s_df["date"] = pd.to_datetime(s_df["date"])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=s_df["date"],
            y=s_df["ci_90_high"],
            mode="lines",
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=s_df["date"],
            y=s_df["ci_90_low"],
            mode="lines",
            line=dict(width=0),
            fill="tonexty",
            fillcolor="rgba(148, 163, 184, 0.25)",
            name=t("shock_ci", lang),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=s_df["date"],
            y=s_df["counterfactual"],
            mode="lines",
            name=t("shock_cf", lang),
            line=dict(color="#64748b", width=2, dash="dash"),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=s_df["date"],
            y=s_df["actual"],
            mode="lines+markers",
            name=metric_label,
            line=dict(color="#2563eb", width=2.5),
            marker=dict(size=4),
        )
    )
    fig.add_vrect(
        x0=pd.Timestamp(shock["window_start"]).timestamp() * 1000,
        x1=pd.Timestamp(shock["window_end"]).timestamp() * 1000,
        fillcolor="rgba(239, 68, 68, 0.12)",
        line_width=0,
        annotation_text=t("shock_win", lang),
        annotation_position="top left",
    )
    fig.update_layout(
        height=390,
        margin=dict(l=10, r=10, t=25, b=20),
        yaxis_title=metric_label,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig, use_container_width=True)

    st.divider()
    st.subheader(t("forest_title", lang))
    el_df = pd.DataFrame(elasts)
    el_df["cat_label"] = el_df["retail_category"].map(
        lambda v: translate_label(str(v), CATEGORY_ZH, lang)
    )

    fig_f = go.Figure()
    fig_f.add_trace(
        go.Scatter(
            x=el_df["nb_leakage_elasticity"],
            y=el_df["cat_label"],
            error_x=dict(
                type="data",
                symmetric=False,
                array=el_df["nb_leakage_ci90_high"] - el_df["nb_leakage_elasticity"],
                arrayminus=el_df["nb_leakage_elasticity"] - el_df["nb_leakage_ci90_low"],
            ),
            mode="markers",
            name=t("forest_nb", lang),
            marker=dict(color="#ef4444", size=10),
        )
    )
    fig_f.add_trace(
        go.Scatter(
            x=el_df["inbound_vis_elasticity"],
            y=el_df["cat_label"],
            error_x=dict(
                type="data",
                symmetric=False,
                array=el_df["inbound_vis_ci90_high"] - el_df["inbound_vis_elasticity"],
                arrayminus=el_df["inbound_vis_elasticity"] - el_df["inbound_vis_ci90_low"],
            ),
            mode="markers",
            name=t("forest_vis", lang),
            marker=dict(color="#10b981", size=10, symbol="diamond"),
        )
    )
    fig_f.add_vline(x=0, line_dash="dot", line_color="#94a3b8")
    fig_f.update_layout(
        height=370,
        margin=dict(l=10, r=10, t=20, b=20),
        xaxis_title=t("forest_x", lang),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig_f, use_container_width=True)

    with st.expander(t("reg_expander", lang)):
        display_df = el_df.copy()
        display_df["retail_category"] = display_df["cat_label"]
        display_df["demand_archetype"] = display_df["demand_archetype"].map(
            lambda v: translate_label(str(v), ARCHETYPE_ZH, lang)
        )
        st.dataframe(
            display_df[
                [
                    "retail_category",
                    "demand_archetype",
                    "n_months",
                    "nb_leakage_elasticity",
                    "nb_leakage_p_value",
                    "inbound_vis_elasticity",
                    "inbound_vis_p_value",
                    "ridge_nb_elasticity",
                    "ridge_vis_elasticity",
                    "r2",
                    "oos_cv_rmse",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )


def render_simulator(elasts: list[dict], lang: str) -> None:
    st.subheader(t("sim_title", lang))
    st.caption(t("sim_caption", lang))

    col_in, col_out = st.columns([1.0, 1.45])
    with col_in:
        category = st.selectbox(
            t("sim_cat", lang),
            options=list(RETAIL_CATEGORIES),
            format_func=lambda v: translate_label(v, CATEGORY_ZH, lang),
            index=0,
        )
        period_type = st.selectbox(
            t("sim_period", lang),
            options=list(PERIOD_BORDER_SHOCKS.keys()),
            format_func=lambda v: translate_label(v, PERIOD_ZH, lang),
            index=2,
        )
        weather_scenario = st.selectbox(
            t("sim_weather", lang),
            options=list(WEATHER_SHOCKS.keys()),
            format_func=lambda v: translate_label(v, WEATHER_ZH, lang),
            index=0,
        )
        policy_regime = st.selectbox(
            t("sim_policy", lang),
            options=list(POLICY_REGIMES.keys()),
            format_func=lambda v: translate_label(v, POLICY_ZH, lang),
            index=0,
        )
        st.markdown(f"##### {t('sim_store_hdr', lang)}")
        weekly_rev = st.number_input(
            t("sim_rev", lang),
            min_value=50_000,
            max_value=20_000_000,
            value=450_000,
            step=25_000,
        )
        base_staff = st.slider(t("sim_staff", lang), min_value=3, max_value=60, value=12)
        perishable_pct = st.slider(t("sim_perish", lang), 0, 100, 35)

    lookup = {str(e["retail_category"]): e for e in elasts}
    sim = simulate_store_scenario(
        retail_category=category,
        period_type=period_type,
        weather_scenario=weather_scenario,
        policy_regime=policy_regime,
        weekly_revenue_hkd=float(weekly_rev),
        baseline_shift_staff=int(base_staff),
        perishable_share_pct=float(perishable_pct),
        elasticity_lookup=lookup,
    )

    with col_out:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(
            t("sim_kpi_sales", lang),
            f"{sim.predicted_sales_pct:+.1f}%",
            delta=f"90% CI [{sim.ci_90_low_pct:+.1f}%, {sim.ci_90_high_pct:+.1f}%]",
        )
        k2.metric(
            t("sim_kpi_rev", lang),
            f"HK${sim.expected_revenue_delta_hkd:+,.0f}",
            delta=f"{t('sim_kpi_traffic', lang)}: {sim.predicted_foot_traffic_pct:+.1f}%",
        )
        k3.metric(
            t("sim_kpi_staff", lang),
            f"{sim.recommended_shift_staff} {t('sim_kpi_staff_unit', lang)}",
            delta=f"{sim.staff_delta:+d} ({t('sim_kpi_baseline', lang)}: {sim.baseline_shift_staff})",
        )
        k4.metric(
            t("sim_kpi_inv", lang),
            f"{sim.recommended_inventory_adj_pct:+.1f}%",
            delta=f"{t('sim_kpi_perish', lang)}: {sim.perishable_order_adj_pct:+.1f}%",
        )

        playbook_txt = localize_playbook(weather_scenario, sim.predicted_sales_pct, lang)
        st.success(f"**{t('sim_playbook_label', lang)}** — {playbook_txt}")

        decomp_keys = [translate_label(k, DECOMP_ZH, lang) for k in sim.decomposition.keys()]
        decomp_vals = list(sim.decomposition.values())
        fig_w = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["relative"] * len(decomp_keys) + ["total"],
                x=decomp_keys + [t("sim_waterfall_total", lang)],
                y=decomp_vals + [sim.predicted_sales_pct],
                text=[f"{v:+.1f}%" for v in decomp_vals] + [f"{sim.predicted_sales_pct:+.1f}%"],
                textposition="outside",
                increasing={"marker": {"color": "#10b981"}},
                decreasing={"marker": {"color": "#ef4444"}},
                totals={"marker": {"color": "#2563eb"}},
            )
        )
        fig_w.update_layout(
            title=t("sim_waterfall_title", lang),
            height=340,
            margin=dict(l=10, r=10, t=40, b=20),
            yaxis_title="%",
        )
        st.plotly_chart(fig_w, use_container_width=True)

        export_df = pd.DataFrame([sim.to_dict()])
        st.download_button(
            t("sim_download", lang),
            data=export_df.to_csv(index=False).encode("utf-8"),
            file_name=f"hk_retail_sim_{category.lower().replace(' ', '_').replace(',', '')}.csv",
            mime="text/csv",
        )


def main() -> None:
    manifest = load_manifest()
    daily_df, monthly_df, cp_df, shocks, elasts = load_tables()
    lang, regime_choice, start_ts, end_ts = render_sidebar(manifest, daily_df)

    st.title(t("page_title", lang))
    tab1, tab2, tab3, tab4 = st.tabs(
        [t("tab_1", lang), t("tab_2", lang), t("tab_3", lang), t("tab_4", lang)]
    )

    with tab1:
        render_executive_brief(daily_df, monthly_df, elasts, regime_choice, lang)
    with tab2:
        render_border_radar(daily_df, cp_df, start_ts, end_ts, lang)
    with tab3:
        render_causal_lab(shocks, elasts, lang)
    with tab4:
        render_simulator(elasts, lang)


if __name__ == "__main__":
    main()
