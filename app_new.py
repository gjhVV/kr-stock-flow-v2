
import json
import math
from pathlib import Path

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
)

from analyzer import (
    analyze_all,
    get_investor_ranking,
    get_stock_detail if False else get_stock_investor_detail,
    get_investor_trend,
    get_price_analysis,
    get_buy_streak,
)


# ==========================================
# 페이지 설정
# ==========================================

st.set_page_config(
    page_title=APP_TITLE,
    page_icon=APP_ICON,
    layout=PAGE_LAYOUT,
    initial_sidebar_state="collapsed",
)


# ==========================================
# 디자인
# ==========================================

st.markdown("""
<style>
.stApp {
    background: #f4f6fa;
    color: #172033;
}

.block-container {
    max-width: 1550px;
    padding-top: 1.2rem;
    padding-bottom: 3rem;
}

header[data-testid="stHeader"] {
    background: #f4f6fa;
}

.main-title {
    font-size: 28px;
    font-weight: 850;
    letter-spacing: -1px;
}

.sub-title {
    font-size: 12px;
    color: #8993a5;
    margin-bottom: 20px;
}

.metric-box {
    background: white;
    border: 1px solid #e6eaf0;
    border-radius: 14px;
    padding: 15px;
}

.metric-label {
    color: #8993a5;
    font-size: 12px;
}

.metric-number {
    font-size: 25px;
    font-weight: 800;
    margin-top: 5px;
}

.section-heading {
    font-size: 19px;
    font-weight: 800;
    margin-top: 25px;
    margin-bottom: 12px;
}

.positive {
    color: #e5484d;
}

.negative {
    color: #2475db;
}

div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #e6eaf0;
    border-radius: 12px;
    padding: 12px;
}

div[data-testid="stDataFrame"] {
    border-radius: 12px;
}

@media(max-width:600px) {
    .block-container {
        padding: 0.6rem 0.65rem 2rem;
    }

    .main-title {
        font-size: 22px;
    }

    .metric-number {
        font-size: 20px;
    }
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# 데이터 로딩
# ==========================================

@st.cache_data(ttl=60, show_spinner=False)
def load_json(path_string):

    path = Path(path_string)

    if not path.exists():
        return None

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    except (OSError, json.JSONDecodeError):
        return None


@st.cache_data(ttl=60, show_spinner=False)
def load_analysis(ranking_rows, price_data):

    return analyze_all(
        list(ranking_rows),
        price_data,
    )


ranking_data = load_json(str(RANKING_FILE))
price_data = load_json(str(PRICE_HISTORY_FILE))
universe_data = load_json(str(STOCK_LIST_FILE))


# ==========================================
# 데이터 상태
# ==========================================

if not ranking_data or not isinstance(ranking_data, dict):

    st.error("투자자 데이터 파일을 찾을 수 없습니다.")
    st.stop()

ranking_rows = ranking_data.get("stocks", [])

if not isinstance(ranking_rows, list) or not ranking_rows:

    st.warning("수집된 투자자 데이터가 없습니다.")
    st.stop()

prices = (
    price_data.get("stocks", {})
    if isinstance(price_data, dict)
    else {}
)

analysis = load_analysis(
    tuple(
        json.dumps(row, ensure_ascii=False, sort_keys=True)
        for row in ranking_rows
    ),
    prices,
)

df = analysis["ranking"]
latest = analysis["latest"]
summary = analysis["summary"]
consensus = analysis["consensus"]
market_summary = analysis["market_summary"]
flow_score = analysis["flow_score"]

if df.empty:

    st.error("분석 가능한 데이터가 없습니다.")
    st.stop()


# ==========================================
# 헤더
# ==========================================

st.markdown(
    f'<div class="main-title">{APP_ICON} STOCK FLOW</div>',
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="sub-title">'
    'KOREAN STOCK MARKET INVESTOR FLOW ANALYTICS'
    '</div>',
    unsafe_allow_html=True,
)

updated_at = ranking_data.get(
    "updated_at",
    "시간 정보 없음",
)

st.caption(f"최근 데이터 갱신: {updated_at}")

if ranking_data.get("failure_count", 0):

    st.warning(
        f"일부 종목 수집 실패: "
        f"{ranking_data['failure_count']}개"
    )


# ==========================================
# 사이드바 필터
# ==========================================

with st.sidebar:

    st.title("STOCK FLOW")

    market = st.selectbox(
        "시장",
        ["전체", "KOSPI", "KOSDAQ"],
    )

    investor = st.selectbox(
        "투자자",
        INVESTORS,
    )

    search = st.text_input(
        "종목 검색",
        placeholder="종목명 또는 코드",
    )

    st.divider()

    st.caption("데이터는 수집된 거래일 기준입니다.")

    if st.button("데이터 새로고침", use_container_width=True):

        st.cache_data.clear()
        st.rerun()


# ==========================================
# 요약 지표
# ==========================================

total_stocks = (
    len(universe_data.get("stocks", []))
    if isinstance(universe_data, dict)
    and isinstance(universe_data.get("stocks"), list)
    else latest["code"].nunique()
)

multi_buy = (
    int((consensus["buy_count"] >= 2).sum())
    if not consensus.empty
    else 0
)

all_buy = (
    int((consensus["buy_count"] == 3).sum())
    if not consensus.empty
    else 0
)

col1, col2, col3, col4 = st.columns(4)

col1.metric("전체 종목", f"{total_stocks:,}")
col2.metric("분석 종목", f"{latest['code'].nunique():,}")
col3.metric("2개 이상 순매수", f"{multi_buy:,}")
col4.metric("3개 투자자 순매수", f"{all_buy:,}")


# ==========================================
# 탭 구성
# ==========================================

tabs = st.tabs([
    "시장 현황",
    "수급 랭킹",
    "동시 순매수",
    "종목 상세",
    "수급 점수",
])


# ==========================================
# 1. 시장 현황
# ==========================================

with tabs[0]:

    st.markdown(
        '<div class="section-heading">시장별 투자자 수급</div>',
        unsafe_allow_html=True,
    )

    if not market_summary.empty:

        st.dataframe(
            market_summary.rename(
                columns={
                    "market": "시장",
                    "investor": "투자자",
                    "stock_count": "종목 수",
                    "net_amount": "순매수 금액",
                    "net_quantity": "순매수 수량",
                    "buy_count": "순매수 종목",
                    "sell_count": "순매도 종목",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

        fig = go.Figure()

        for investor_name in INVESTORS:

            part = market_summary[
                market_summary["investor"] == investor_name
            ]

            fig.add_trace(
                go.Bar(
                    x=part["market"],
                    y=part["net_amount"],
                    name=investor_name,
                )
            )

        fig.update_layout(
            barmode="group",
            height=350,
            title="시장별 투자자 순매수 금액",
            margin=dict(l=10, r=10, t=45, b=10),
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
        )

    else:

        st.info("시장별 데이터가 없습니다.")


# ==========================================
# 2. 수급 랭킹
# ==========================================

with tabs[1]:

    st.markdown(
        '<div class="section-heading">투자자별 순매수 랭킹</div>',
        unsafe_allow_html=True,
    )

    sort_option = st.selectbox(
        "정렬",
        ["순매수 금액순", "순매수 수량순", "종목명순"],
        key="ranking_sort",
    )

    sort_column = {
        "순매수 금액순": "net_amount",
        "순매수 수량순": "net_quantity",
        "종목명순": "name",
    }[sort_option]

    view = get_investor_ranking(
        df,
        investor,
        market,
        sort_column,
        ascending=(sort_column == "name"),
    )

    if search:

        keyword = search.strip().lower()

        view = view[
            view["name"].str.lower().str.contains(
                keyword,
                na=False,
            )
            |
            view["code"].str.contains(
                keyword,
                na=False,
            )
        ]

    st.write(f"검색 결과: {len(view):,}개")

    display = view[
        [
            "code",
            "name",
            "market",
            "net_quantity",
            "net_amount",
            "date",
        ]
    ].copy()

    display.columns = [
        "종목코드",
        "종목명",
        "시장",
        "순매수 수량",
        "순매수 금액",
        "거래일",
    ]

    st.dataframe(
        display,
        use_container_width=True,
        hide_index=True,
        height=520,
    )

    with st.expander("모바일 종목 카드 보기", expanded=True):

        for _, row in view.head(30).iterrows():

            with st.container(border=True):

                c1, c2 = st.columns([2, 1])

                c1.markdown(
                    f"**{row['name']}**"
                )

                c1.caption(
                    f"{row['code']} · {row['market']}"
                )

                amount = row["net_amount"]

                c2.metric(
                    "순매수 금액",
                    f"{amount:,.0f}",
                )

                st.caption(
                    f"수량 {row['net_quantity']:,.0f}"
                    f" · 거래일 {row['date'].date()}"
                )


# ==========================================
# 3. 동시 순매수
# ==========================================

with tabs[2]:

    st.markdown(
        '<div class="section-heading">투자자 동시 순매수</div>',
        unsafe_allow_html=True,
    )

    if not consensus.empty:

        view = consensus.copy()

        if market != "전체":

            view = view[
                view["market"] == market
            ]

        st.dataframe(
            view.rename(
                columns={
                    "code": "종목코드",
                    "name": "종목명",
                    "market": "시장",
                    "date": "거래일",
                    "buy_count": "순매수 투자자",
                    "investor_count": "분석 투자자",
                    "total_net_amount": "합산 순매수 금액",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("동일 거래일 기준 동시 순매수 데이터가 없습니다.")


# ==========================================
# 4. 종목 상세
# ==========================================

with tabs[3]:

    st.markdown(
        '<div class="section-heading">종목 상세 분석</div>',
        unsafe_allow_html=True,
    )

    if not summary.empty:

        selected_market = summary.copy()

        if market != "전체":

            selected_market = selected_market[
                selected_market["market"] == market
            ]

        if search:

            keyword = search.strip().lower()

            selected_market = selected_market[
                selected_market["name"].str.lower().str.contains(
                    keyword,
                    na=False,
                )
                |
                selected_market["code"].str.contains(
                    keyword,
                    na=False,
                )
            ]

        if not selected_market.empty:

            selected = st.selectbox(
                "분석할 종목",
                selected_market["code"].tolist(),
                format_func=lambda code: (
                    f"{selected_market.loc[selected_market['code'] == code, 'name'].iloc[0]}"
                    f" ({code})"
                ),
            )

            detail = get_stock_investor_detail(
                df,
                selected,
            )

            price_result = get_price_analysis(
                prices,
                selected,
            )

            st.subheader(
                selected_market.loc[
                    selected_market["code"] == selected,
                    "name",
                ].iloc[0]
            )

            if price_result:

                c1, c2, c3 = st.columns(3)

                c1.metric(
                    "최근 종가",
                    f"{price_result['latest_price']:,.0f}원",
                )

                c2.metric(
                    "기간 변동률",
                    f"{price_result['change_rate']:+.2f}%",
                )

                c3.metric(
                    "기간 변동액",
                    f"{price_result['change']:+,.0f}원",
                )

                history = price_result["history"]

                fig = go.Figure()

                fig.add_trace(
                    go.Scatter(
                        x=history["date"],
                        y=history["close"],
                        mode="lines",
                        name="종가",
                        line=dict(
                            color="#2475db",
                            width=2,
                        ),
                    )
                )

                fig.update_layout(
                    height=350,
                    title="주가 추이",
                    margin=dict(l=10, r=10, t=45, b=10),
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True,
                )

            else:

                st.info("주가 이력이 부족합니다.")

            st.markdown("#### 투자자별 수급")

            if not detail.empty:

                detail_display = detail[
                    [
                        "investor",
                        "net_quantity",
                        "net_amount",
                        "date",
                    ]
                ].copy()

                detail_display.columns = [
                    "투자자",
                    "순매수 수량",
                    "순매수 금액",
                    "거래일",
                ]

                st.dataframe(
                    detail_display,
                    use_container_width=True,
                    hide_index=True,
                )

                streak_data = []

                for name in INVESTORS:

                    streak_data.append({
                        "투자자": name,
                        "연속 순매수": get_buy_streak(
                            df,
                            selected,
                            name,
                        ),
                    })

                st.dataframe(
                    pd.DataFrame(streak_data),
                    use_container_width=True,
                    hide_index=True,
                )

        else:

            st.info("선택 조건에 맞는 종목이 없습니다.")


# ==========================================
# 5. 수급 점수
# ==========================================

with tabs[4]:

    st.markdown(
        '<div class="section-heading">종합 수급 점수</div>',
        unsafe_allow_html=True,
    )

    st.caption(
        "외국인·기관·개인의 순매수 방향을 비교한 참고 지표입니다. "
        "수익률 예측이나 매매 추천 점수가 아닙니다."
    )

    if not flow_score.empty:

        score_view = flow_score.copy()

        if market != "전체":

            score_view = score_view[
                score_view["market"] == market
            ]

        if search:

            keyword = search.strip().lower()

            score_view = score_view[
                score_view["name"].str.lower().str.contains(
                    keyword,
                    na=False,
                )
                |
                score_view["code"].str.contains(
                    keyword,
                    na=False,
                )
            ]

        st.dataframe(
            score_view.rename(
                columns={
                    "code": "종목코드",
                    "name": "종목명",
                    "market": "시장",
                    "flow_score": "수급 점수",
                    "investor_count": "분석 투자자 수",
                    "net_amount": "합산 순매수 금액",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("수급 점수를 계산할 데이터가 없습니다.")


# ==========================================
# 푸터
# ==========================================

st.divider()

st.caption(
    "STOCK FLOW · 국내 주식 투자자 수급 분석"
)

st.caption(
    "본 서비스는 데이터 분석용이며 투자 권유가 아닙니다."
)

