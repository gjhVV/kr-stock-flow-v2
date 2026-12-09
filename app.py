
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import (
    APP_TITLE,
    APP_ICON,
    PAGE_LAYOUT,
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    STOCK_LIST_FILE,
    INVESTORS,
    MARKETS,
)

from data_processor import (
    prepare_ranking,
    get_latest_ranking,
    get_stock_summary,
    get_consensus_ranking,
    get_investor_ranking,
    get_stock_investor_detail,
)

from pathlib import Path


# ==========================================
# 페이지 설정
# ==========================================

st.set_page_config(
    page_title=APP_TITLE,
    page_icon=APP_ICON,
    layout=PAGE_LAYOUT,
)


# ==========================================
# 디자인
# ==========================================

st.markdown("""
<style>
.stApp {
    background: #f5f7fb;
    color: #172033;
}

.block-container {
    max-width: 1500px;
    padding-top: 1.5rem;
}

.section-title {
    font-size: 19px;
    font-weight: 800;
    margin-top: 25px;
}

.metric-card {
    background: white;
    border: 1px solid #e7ebf2;
    border-radius: 12px;
    padding: 15px;
}

.positive {
    color: #e5484d;
}

.negative {
    color: #2475db;
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# JSON 로딩
# ==========================================

@st.cache_data(ttl=60)
def load_json(path):

    path = Path(path)

    if not path.exists():
        return {}

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    except (OSError, json.JSONDecodeError):
        return {}


ranking_data = load_json(RANKING_FILE)
price_data = load_json(PRICE_HISTORY_FILE)
universe_data = load_json(STOCK_LIST_FILE)


# ==========================================
# 데이터 준비
# ==========================================

rows = ranking_data.get(
    "rows",
    ranking_data.get("stocks", []),
)

if not isinstance(rows, list):
    rows = []

df = prepare_ranking(rows)

prices = price_data.get("stocks", {})

if isinstance(prices, list):
    prices = {
        item["code"]: item
        for item in prices
        if isinstance(item, dict) and item.get("code")
    }

if not isinstance(prices, dict):
    prices = {}

universe = universe_data.get("stocks", [])

if not isinstance(universe, list):
    universe = []


# ==========================================
# 헤더
# ==========================================

st.title(f"{APP_ICON} 국내 주식 수급 분석")

st.caption(
    "KOSPI · KOSDAQ · 외국인 · 기관 · 개인"
)

st.caption(
    f"수급 갱신: {ranking_data.get('updated_at') or '데이터 없음'}"
)

st.caption(
    f"주가 갱신: {price_data.get('updated_at') or '데이터 없음'}"
)


if df.empty:

    st.warning(
        "수급 데이터가 없습니다. 먼저 main.py를 실행해 주세요."
    )

    st.stop()


# ==========================================
# 최신 수급 데이터
# ==========================================

latest = get_latest_ranking(df)

summary = get_stock_summary(df)

consensus = get_consensus_ranking(df)


# ==========================================
# 상단 통계
# ==========================================

total_stocks = len(universe)

if not total_stocks:
    total_stocks = latest["code"].nunique()

multi_buy = (
    int((consensus["buy_count"] >= 2).sum())
    if not consensus.empty else 0
)

all_buy = (
    int((consensus["buy_count"] == len(INVESTORS)).sum())
    if not consensus.empty else 0
)

c1, c2, c3, c4 = st.columns(4)

c1.metric("전체 종목", f"{total_stocks:,}")
c2.metric("수급 데이터 종목", f"{latest['code'].nunique():,}")
c3.metric("2개 이상 동시 순매수", f"{multi_buy:,}")
c4.metric("3개 투자자 동시 순매수", f"{all_buy:,}")


# ==========================================
# 투자자별 랭킹
# ==========================================

st.markdown(
    '<div class="section-title">투자자별 순매수 랭킹</div>',
    unsafe_allow_html=True,
)

c1, c2, c3 = st.columns(3)

with c1:
    investor = st.selectbox(
        "투자자",
        INVESTORS,
    )

with c2:
    market = st.selectbox(
        "시장",
        ["전체"] + MARKETS,
    )

with c3:
    sort_option = st.selectbox(
        "정렬",
        ["순매수 금액", "순매수 수량", "종목명"],
    )


search = st.text_input(
    "종목 검색",
    placeholder="종목명 또는 종목코드",
)

sort_map = {
    "순매수 금액": "net_amount",
    "순매수 수량": "net_quantity",
    "종목명": "name",
}

view = get_investor_ranking(
    df,
    investor,
    market=market,
    sort_by=sort_map[sort_option],
    ascending=(sort_option == "종목명"),
)

if search:

    keyword = search.strip()

    view = view[
        view["name"].astype(str).str.contains(
            keyword,
            case=False,
            na=False,
        )
        |
        view["code"].astype(str).str.contains(
            keyword,
            na=False,
        )
    ]

st.write(f"**검색 결과: {len(view):,}개**")

if not view.empty:

    table = view[
        [
            "code",
            "name",
            "market",
            "net_quantity",
            "net_amount",
            "date",
        ]
    ].copy()

    table.columns = [
        "종목코드",
        "종목명",
        "시장",
        "순매수 수량",
        "순매수 금액",
        "거래일",
    ]

    table["순매수 수량"] = table["순매수 수량"].map(
        lambda x: f"{x:,.0f}"
    )

    table["순매수 금액"] = table["순매수 금액"].map(
        lambda x: f"{x:,.0f}"
    )

    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True,
        height=450,
    )

else:
    st.info("검색 결과가 없습니다.")


# ==========================================
# 동시 순매수 분석
# ==========================================

st.markdown(
    '<div class="section-title">투자자 동시 순매수 분석</div>',
    unsafe_allow_html=True,
)

if not consensus.empty:

    min_buy = st.selectbox(
        "순매수 투자자 수",
        [1, 2, 3],
        index=1,
    )

    consensus_view = consensus[
        consensus["buy_count"] >= min_buy
    ].copy()

    consensus_view = consensus_view.sort_values(
        ["buy_count", "total_net_amount"],
        ascending=[False, False],
    )

    consensus_view = consensus_view.rename(
        columns={
            "code": "종목코드",
            "name": "종목명",
            "market": "시장",
            "date": "거래일",
            "buy_count": "순매수 투자자 수",
            "investor_count": "분석 투자자 수",
            "total_net_amount": "합산 순매수 금액",
        }
    )

    st.dataframe(
        consensus_view,
        use_container_width=True,
        hide_index=True,
    )

else:
    st.info("동시 순매수 데이터가 없습니다.")


# ==========================================
# 종목 상세 분석
# ==========================================

st.markdown(
    '<div class="section-title">종목 상세 분석</div>',
    unsafe_allow_html=True,
)

available_codes = sorted(
    set(latest["code"].tolist())
)

if available_codes:

    name_map = (
        latest.drop_duplicates("code")
        .set_index("code")["name"]
        .to_dict()
    )

    selected = st.selectbox(
        "분석 종목",
        available_codes,
        format_func=lambda code: (
            f"{name_map.get(code, '')} ({code})"
        ),
    )

    stock = prices.get(selected)

    if stock:

        history = stock.get("price_history", [])

        if history:

            price_df = pd.DataFrame(history)

            price_df["date"] = pd.to_datetime(
                price_df["date"],
                errors="coerce",
            )

            price_df["close"] = pd.to_numeric(
                price_df["close"],
                errors="coerce",
            )

            price_df = price_df.dropna(
                subset=["date", "close"]
            ).sort_values("date")

            if len(price_df) >= 2:

                first = price_df.iloc[0]["close"]
                last = price_df.iloc[-1]["close"]

                change_rate = (
                    (last / first - 1) * 100
                    if first > 0 else 0
                )

                c1, c2, c3 = st.columns(3)

                c1.metric(
                    "최근 종가",
                    f"{last:,.0f}원",
                )

                c2.metric(
                    "분석 시작 종가",
                    f"{first:,.0f}원",
                )

                c3.metric(
                    "기간 변동률",
                    f"{change_rate:+.2f}%",
                )

                fig = go.Figure()

                fig.add_trace(
                    go.Scatter(
                        x=price_df["date"],
                        y=price_df["close"],
                        mode="lines",
                        name="종가",
                        line={
                            "color": "#2475db",
                            "width": 2,
                        },
                        fill="tozeroy",
                        fillcolor="rgba(36,117,219,0.08)",
                    )
                )

                fig.update_layout(
                    height=350,
                    template="plotly_white",
                    margin=dict(
                        l=10,
                        r=10,
                        t=20,
                        b=10,
                    ),
                    yaxis_title="종가 (원)",
                    showlegend=False,
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True,
                )

            else:
                st.info("주가 이력이 부족합니다.")

        else:
            st.info("주가 데이터가 없습니다.")

    else:
        st.info("선택 종목의 주가 데이터가 없습니다.")

    # 투자자 상세
    detail = get_stock_investor_detail(
        df,
        selected,
    )

    st.markdown("#### 투자자별 최신 수급")

    if not detail.empty:

        detail_view = detail[
            [
                "investor",
                "net_quantity",
                "net_amount",
                "date",
            ]
        ].copy()

        detail_view.columns = [
            "투자자",
            "순매수 수량",
            "순매수 금액",
            "거래일",
        ]

        st.dataframe(
            detail_view,
            use_container_width=True,
            hide_index=True,
        )

else:
    st.info("상세 분석할 종목이 없습니다.")


# ==========================================
# 시장별 현황
# ==========================================

st.markdown(
    '<div class="section-title">시장별 투자자 수급</div>',
    unsafe_allow_html=True,
)

if not latest.empty:

    market_view = (
        latest.groupby(
            ["market", "investor"],
            as_index=False,
        )
        .agg(
            종목수=("code", "nunique"),
            순매수금액=("net_amount", "sum"),
            순매수수량=("net_quantity", "sum"),
        )
    )

    st.dataframe(
        market_view,
        use_container_width=True,
        hide_index=True,
    )


# ==========================================
# 푸터
# ==========================================

st.divider()

st.caption(
    "본 서비스는 투자 데이터 분석용이며 "
    "투자 권유 또는 매매 추천이 아닙니다. "
    "수집 데이터의 지연 및 누락 가능성이 있습니다."
)
