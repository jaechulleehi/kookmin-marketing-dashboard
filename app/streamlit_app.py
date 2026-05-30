"""채널 × 앱스플라이어 통합 마케팅 대시보드.

실행:  streamlit run app/streamlit_app.py

data/processed/marketing_joined.parquet (일·채널·캠페인·그룹·소재 조인 결과)를 읽어
'광고 플랫폼 리포트(채널)' vs '앱 어트리뷰션(앱스플라이어)'를 비교 시각화한다.
Streamlit 1.58+ / Altair 기준.
"""
from __future__ import annotations

import os
import sys

import altair as alt
import pandas as pd

import streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipelines"))
JOINED = os.path.join(ROOT, "data", "processed", "marketing_joined.parquet")
CHART_H = 300

st.set_page_config(
    page_title="마케팅 통합 대시보드",
    page_icon=":material/insights:",
    layout="wide",
)

DIMENSIONS = {
    "채널": "channel", "채널분류": "channel_type", "캠페인": "campaign",
    "캠페인목적": "objective", "그룹": "ad_group", "소재": "creative",
}
METRIC_LABELS = {
    "cost": "비용", "impressions": "노출", "clicks_ch": "클릭",
    "signups_af": "가입(앱)", "purchases_af": "구매(앱)", "revenue_af": "매출(앱)",
}


# =============================================================================
# 데이터 로드
# =============================================================================
@st.cache_data(ttl=600)
def load_data() -> pd.DataFrame:
    if not os.path.exists(JOINED):
        import build_joined
        import ingest_appsflyer
        import ingest_channel
        ingest_channel.run()
        ingest_appsflyer.run()
        build_joined.run()
    return pd.read_parquet(JOINED)


def won(n: float) -> str:
    """원화 축약 표기."""
    if abs(n) >= 1e8:
        return f"₩{n / 1e8:.1f}억"
    if abs(n) >= 1e4:
        return f"₩{n / 1e4:.0f}만"
    return f"₩{n:,.0f}"


def num(n: float) -> str:
    if abs(n) >= 1e4:
        return f"{n / 1e4:.1f}만"
    return f"{n:,.0f}"


try:
    df = load_data()
except Exception as e:  # noqa: BLE001
    st.error(f"데이터를 불러오지 못했습니다. 먼저 `python pipelines/run_daily.py` 실행.\n\n{e}")
    st.stop()

# =============================================================================
# 사이드바 필터
# =============================================================================
with st.sidebar:
    st.markdown("### :material/filter_alt: 필터")
    min_d, max_d = df["date"].min().date(), df["date"].max().date()
    dr = st.date_input("기간", (min_d, max_d), min_value=min_d, max_value=max_d)
    all_ch = sorted(df["channel"].unique())
    sel_ch = st.pills("채널", all_ch, default=all_ch, selection_mode="multi")
    all_obj = sorted(df["objective"].dropna().unique())
    sel_obj = st.multiselect("캠페인목적", all_obj, default=all_obj)
    st.caption(f"데이터: {min_d} ~ {max_d}")

sel_ch = sel_ch or all_ch
sel_obj = sel_obj or all_obj
mask = df["channel"].isin(sel_ch) & df["objective"].isin(sel_obj)
if isinstance(dr, (list, tuple)) and len(dr) == 2:
    mask &= df["date"].between(pd.to_datetime(dr[0]), pd.to_datetime(dr[1]))
f = df[mask]

st.markdown("# :material/insights: 마케팅 통합 대시보드")
st.caption("채널(광고 플랫폼) × 앱스플라이어(MMP) · 조인 키: 일·채널·캠페인·그룹·소재")

if f.empty:
    st.warning("선택 조건에 해당하는 데이터가 없습니다. 필터를 조정하세요.")
    st.stop()

# =============================================================================
# KPI 행 (스파크라인 포함)
# =============================================================================
daily = f.groupby("date", as_index=False).agg(
    cost=("cost", "sum"), impressions=("impressions", "sum"),
    clicks=("clicks_ch", "sum"), signups=("signups_af", "sum"),
    revenue=("revenue_af", "sum"))

cost_t, rev_t = f["cost"].sum(), f["revenue_af"].sum()
sgn_af, sgn_ch = f["signups_af"].sum(), f["signups_ch"].sum()
roas = rev_t / cost_t if cost_t else 0
cpa = cost_t / sgn_af if sgn_af else 0

with st.container(horizontal=True):
    st.metric("총 비용", won(cost_t), border=True,
              chart_data=daily["cost"].tolist(), chart_type="bar")
    st.metric("노출", num(f["impressions"].sum()), border=True,
              chart_data=daily["impressions"].tolist(), chart_type="line")
    st.metric("클릭", num(f["clicks_ch"].sum()), border=True,
              chart_data=daily["clicks"].tolist(), chart_type="line")
    st.metric("가입(앱)", num(sgn_af), f"{sgn_af - sgn_ch:+,.0f} vs 플랫폼",
              border=True, chart_data=daily["signups"].tolist(), chart_type="line")
    st.metric("매출(앱)", won(rev_t), border=True,
              chart_data=daily["revenue"].tolist(), chart_type="bar")
    st.metric("ROAS", f"{roas:.2f}", f"CPA {won(cpa)}", border=True)

# =============================================================================
# 탭
# =============================================================================
tab_trend, tab_dim, tab_attr, tab_detail = st.tabs(
    ["📈 추이", "🧩 차원별 분석", "🎯 어트리뷰션 비교", "🔎 소재 상세"])


# ── 탭1: 추이 ─────────────────────────────────────────────────
with tab_trend:
    metric_key = st.segmented_control(
        "지표", list(METRIC_LABELS.keys()),
        format_func=lambda k: METRIC_LABELS[k], default="cost")
    metric_key = metric_key or "cost"

    col_map = {"cost": "cost", "impressions": "impressions", "clicks_ch": "clicks",
               "signups_af": "signups", "purchases_af": None, "revenue_af": "revenue"}
    by_ch = f.groupby(["date", "channel"], as_index=False)[metric_key].sum()

    with st.container(border=True):
        st.markdown(f"**일자별 {METRIC_LABELS[metric_key]} — 채널별**")
        line = (alt.Chart(by_ch).mark_line(point=False, strokeWidth=2)
                .encode(
                    x=alt.X("date:T", title=None),
                    y=alt.Y(f"{metric_key}:Q", title=None,
                            scale=alt.Scale(zero=False)),
                    color=alt.Color("channel:N", title="채널",
                                    legend=alt.Legend(orient="bottom")),
                    tooltip=[alt.Tooltip("date:T", title="일자", format="%Y-%m-%d"),
                             alt.Tooltip("channel:N", title="채널"),
                             alt.Tooltip(f"{metric_key}:Q", title=METRIC_LABELS[metric_key],
                                         format=",.0f")])
                .properties(height=CHART_H))
        st.altair_chart(line)

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**채널분류별 비용 비중**")
        donut_df = f.groupby("channel_type", as_index=False)["cost"].sum()
        donut = (alt.Chart(donut_df).mark_arc(innerRadius=60)
                 .encode(theta="cost:Q", color=alt.Color("channel_type:N", title="분류"),
                         tooltip=["channel_type:N", alt.Tooltip("cost:Q", format=",.0f")])
                 .properties(height=260))
        st.altair_chart(donut)
    with c2, st.container(border=True):
        st.markdown("**캠페인목적별 매출(앱)**")
        obj_df = (f.groupby("objective", as_index=False)["revenue_af"].sum()
                  .sort_values("revenue_af"))
        objbar = (alt.Chart(obj_df).mark_bar()
                  .encode(x=alt.X("revenue_af:Q", title=None),
                          y=alt.Y("objective:N", sort="-x", title=None),
                          tooltip=["objective:N", alt.Tooltip("revenue_af:Q", format=",.0f")])
                  .properties(height=260))
        st.altair_chart(objbar)


# ── 탭2: 차원별 분석 ──────────────────────────────────────────
with tab_dim:
    dim_label = st.segmented_control(
        "분석 차원", list(DIMENSIONS.keys()), default="채널")
    dim_label = dim_label or "채널"
    dim = DIMENSIONS[dim_label]

    agg = f.groupby(dim, as_index=False).agg(
        비용=("cost", "sum"), 노출=("impressions", "sum"),
        클릭=("clicks_ch", "sum"), 가입=("signups_af", "sum"),
        구매=("purchases_af", "sum"), 매출=("revenue_af", "sum"))
    agg["CTR"] = (agg["클릭"] / agg["노출"] * 100).where(agg["노출"] > 0, 0)
    agg["CPA"] = (agg["비용"] / agg["가입"]).where(agg["가입"] > 0, 0)
    agg["ROAS"] = (agg["매출"] / agg["비용"]).where(agg["비용"] > 0, 0)
    agg = agg.sort_values("비용", ascending=False)

    with st.container(border=True):
        st.markdown(f"**{dim_label}별 비용 vs 매출(앱)**")
        comp = agg.melt(id_vars=dim, value_vars=["비용", "매출"],
                        var_name="지표", value_name="값")
        bar = (alt.Chart(comp.head(40)).mark_bar()
               .encode(x=alt.X(f"{dim}:N", title=None, sort="-y"),
                       y=alt.Y("값:Q", title=None),
                       color=alt.Color("지표:N", title=None,
                                       legend=alt.Legend(orient="bottom")),
                       xOffset="지표:N",
                       tooltip=[f"{dim}:N", "지표:N", alt.Tooltip("값:Q", format=",.0f")])
               .properties(height=CHART_H))
        st.altair_chart(bar)

    with st.container(border=True):
        st.markdown(f"**{dim_label}별 상세 지표**")
        st.dataframe(
            agg, hide_index=True,
            column_config={
                "비용": st.column_config.NumberColumn(format="₩%d"),
                "노출": st.column_config.NumberColumn(format="%d"),
                "클릭": st.column_config.NumberColumn(format="%d"),
                "가입": st.column_config.NumberColumn(format="%d"),
                "구매": st.column_config.NumberColumn(format="%d"),
                "매출": st.column_config.NumberColumn(format="₩%d"),
                "CTR": st.column_config.NumberColumn(format="%.2f%%",
                                                     help="클릭/노출 ×100"),
                "CPA": st.column_config.NumberColumn(format="₩%d"),
                "ROAS": st.column_config.ProgressColumn(
                    format="%.1f", min_value=0,
                    max_value=float(agg["ROAS"].max() or 1)),
            })
        # CTR은 비율이라 *100 표시용 변환
    st.caption("CTR은 백분율(%) 환산값입니다.")


# ── 탭3: 어트리뷰션 비교 ──────────────────────────────────────
with tab_attr:
    st.markdown("앱스플라이어(앱 측정) vs 채널(플랫폼 리포트) — **갭이 1보다 작으면 플랫폼 과대보고**")

    g = f.groupby("channel", as_index=False).agg(
        signups_af=("signups_af", "sum"), signups_ch=("signups_ch", "sum"),
        revenue_af=("revenue_af", "sum"), revenue_ch=("revenue_ch", "sum"))
    g["가입갭"] = (g["signups_af"] / g["signups_ch"]).where(g["signups_ch"] > 0, 0)
    g["매출갭"] = (g["revenue_af"] / g["revenue_ch"]).where(g["revenue_ch"] > 0, 0)

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**일자별 매출: 앱 vs 플랫폼**")
        d = (f.groupby("date", as_index=False)[["revenue_af", "revenue_ch"]].sum()
             .melt("date", var_name="출처", value_name="매출"))
        d["출처"] = d["출처"].map({"revenue_af": "앱스플라이어", "revenue_ch": "채널(플랫폼)"})
        ch = (alt.Chart(d).mark_line(strokeWidth=2)
              .encode(x=alt.X("date:T", title=None), y=alt.Y("매출:Q", title=None),
                      color=alt.Color("출처:N", title=None,
                                      legend=alt.Legend(orient="bottom")),
                      tooltip=[alt.Tooltip("date:T", format="%Y-%m-%d"), "출처:N",
                               alt.Tooltip("매출:Q", format=",.0f")])
              .properties(height=CHART_H))
        st.altair_chart(ch)
    with c2, st.container(border=True):
        st.markdown("**일자별 가입: 앱 vs 플랫폼**")
        d = (f.groupby("date", as_index=False)[["signups_af", "signups_ch"]].sum()
             .melt("date", var_name="출처", value_name="가입"))
        d["출처"] = d["출처"].map({"signups_af": "앱스플라이어", "signups_ch": "채널(플랫폼)"})
        ch = (alt.Chart(d).mark_line(strokeWidth=2)
              .encode(x=alt.X("date:T", title=None), y=alt.Y("가입:Q", title=None),
                      color=alt.Color("출처:N", title=None,
                                      legend=alt.Legend(orient="bottom")),
                      tooltip=[alt.Tooltip("date:T", format="%Y-%m-%d"), "출처:N",
                               alt.Tooltip("가입:Q", format=",.0f")])
              .properties(height=CHART_H))
        st.altair_chart(ch)

    with st.container(border=True):
        st.markdown("**채널별 어트리뷰션 갭**")
        st.dataframe(
            g[["channel", "signups_af", "signups_ch", "가입갭",
               "revenue_af", "revenue_ch", "매출갭"]],
            hide_index=True,
            column_config={
                "channel": "채널",
                "signups_af": st.column_config.NumberColumn("가입(앱)", format="%d"),
                "signups_ch": st.column_config.NumberColumn("가입(플랫폼)", format="%d"),
                "가입갭": st.column_config.NumberColumn(format="%.3f"),
                "revenue_af": st.column_config.NumberColumn("매출(앱)", format="₩%d"),
                "revenue_ch": st.column_config.NumberColumn("매출(플랫폼)", format="₩%d"),
                "매출갭": st.column_config.NumberColumn(format="%.3f"),
            })


# ── 탭4: 소재 상세 ────────────────────────────────────────────
with tab_detail:
    st.markdown("**소재 단위 성과 (조인 그레인 그대로)**")
    show = ["date", "channel", "campaign", "ad_group", "creative",
            "impressions", "cost", "clicks_ch", "signups_ch", "signups_af",
            "revenue_ch", "revenue_af", "cpa", "roas"]
    view = f[show].sort_values(["date", "channel"])
    st.dataframe(
        view, hide_index=True, height=460,
        column_config={
            "date": st.column_config.DateColumn("일자", format="YYYY-MM-DD"),
            "channel": "채널", "campaign": "캠페인", "ad_group": "그룹", "creative": "소재",
            "impressions": st.column_config.NumberColumn("노출", format="%d"),
            "cost": st.column_config.NumberColumn("비용", format="₩%d"),
            "clicks_ch": st.column_config.NumberColumn("클릭", format="%d"),
            "signups_ch": st.column_config.NumberColumn("가입(플랫폼)", format="%d"),
            "signups_af": st.column_config.NumberColumn("가입(앱)", format="%d"),
            "revenue_ch": st.column_config.NumberColumn("매출(플랫폼)", format="₩%d"),
            "revenue_af": st.column_config.NumberColumn("매출(앱)", format="₩%d"),
            "cpa": st.column_config.NumberColumn("CPA", format="₩%d"),
            "roas": st.column_config.NumberColumn("ROAS", format="%.2f"),
        })
    st.download_button(
        ":material/download: CSV 다운로드",
        view.to_csv(index=False).encode("utf-8-sig"),
        "marketing_joined_filtered.csv", "text/csv")
