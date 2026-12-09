
import json
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pathlib import Path

from config import (
    APP_TITLE,
    APP_ICON,
    PAGE_LAYOUT,
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    STOCK_LIST_FILE,
    INVESTORS,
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
# 디자인 CSS
# ==========================================

st.markdown("""
<style>
.stApp {
    background: #f5f7fb;
    color: #172033;
}

header[data-testid="stHeader"] {
    background: #f5f7fb;
}

.block-container {
    padding-top: 1.5rem;
    padding-bottom: 3rem;
    max-width: 1500px;
}

.main-title {
    font-size: 27px;
    font-weight: 800;
    color: #172033;
    margin-bottom: 3px;
}

.sub-title {
    color: #718096;
    font-size: 13px;
    margin-bottom: 20px;
}

.metric-card {
    background: white;
    border: 1px solid #e7ebf2;
    border-radius: 12px;
    padding: 16px;
    min-height: 95px;
}

.metric-label {
    color: #718096;
    font-size: 12px;
}

.metric-value {
    color: #172033;
    font-size: 25px;
    font-weight: 800;
    margin-top: 7px;
}

.stock-card {
    background: white;
    border: 1px solid #e7ebf2;
    border-radius: 12px;
    padding: 15px;
    margin-bottom: 11px;
}

.stock-name {
    font-size: 16px;
    font-weight: 800;
    color: #172033;
}

.stock-code {
    font-size: 11px;
    color: #8a94a6;
}

.positive {
    color: #e5484d;
    font-weight: 700;
}

.negative {
    color: #2475db;
    font-weight: 700;
}

.section-title {
    font-size: 18px;
    font-weight: 800;
    margin-top: 22px;
    margin-bottom: 12px;
}

div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #e7ebf2;
    border-radius: 12px;
    padding: 12px;
}

div[data-testid="stDataFrame"] {
    background: white;
    border-radius: 10px;
}

@media (max-width: 600px) {
    .block-container {
        padding: 0.8rem 0.7rem 2rem;
    }

    .main-title {
        font-size: 21px;
    }

    .metric-value {
        font-size: 20px;
    }
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# JSON 데이터 로딩
# ==========================================

@st.cache_data(ttl=60)
def load_json(path_string):

    path = Path(path_string)

    if not path.exists():
        return None

    try:
        with path.open(
            "r",
            encoding="utf-8",
        ) as file:
            return json.load(file)

    except (OSError, json.JSONDecodeError):
        return None


ranking_data = load_json(str(RANKING_FILE))
price_data = load_json(str(PRICE_HISTORY_FILE))
universe_data = load_json(str(STOCK_LIST_FILE))


# ==========================================
# 데이터 준비
# ==========================================

def number(value):

    if isinstance(value, bool):
        return None

    try:
        result = float(
            str(value).replace(",", "").strip()
        )

        if math.isfinite(result):
            return result

    except (ValueError, TypeError):
        pass

    return None


def format_number(value):

    if value is None:
        return "-"

    return f"{value:,.0f}"


def prepare_ranking():

    if not ranking_data:
        return pd.DataFrame()

    rows = ranking_data.get("stocks", [])

    if not isinstance(rows, list):
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    if df.empty:
        return df

    required = [
        "code",
        "name",
        "market",
        "investor",
        "net_quantity",
        "net_amount",
        "date",
    ]

    if not all(column in df.columns for column in required):
        return pd.DataFrame()

    df["net_quantity"] = pd.to_numeric(
        df["net_quantity"],
        errors="coerce",
    )

    df["net_amount"] = pd.to_numeric(
        df["net_amount"],
        errors="coerce",
    )

    df = df.dropna(
        subset=["net_quantity", "net_amount"]
    )

    return df


def prepare_prices():

    if not price_data:
        return {}

    stocks = price_data.get("stocks", {})

    return stocks if isinstance(stocks, dict) else {}


df = prepare_ranking()
prices = prepare_prices()


# ==========================================
# 헤더
# ==========================================

st.markdown(
    f'<div class="main-title">{APP_ICON} 국내 주식 수급 분석</div>',
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="sub-title">'
    'KOSPI · KOSDAQ 투자자별 순매수 분석'
    '</div>',
    unsafe_allow_html=True,
)


# ==========================================
# 데이터 상태
# ==========================================

if ranking_data:

    updated_at = ranking_data.get(
        "updated_at",
        "시간 정보 없음",
    )

    st.caption(
        f"데이터 갱신: {updated_at}"
    )

else:

    st.warning(
        "아직 투자자 데이터가 없습니다. "
        "종목 목록과 수집 데이터를 준비해 주세요."
    )


if df.empty:

    st.info(
        "수집된 순매수 데이터가 준비되면 "
        "HTS 화면에 종목 랭킹이 표시됩니다."
    )

    st.stop()


# ==========================================
# 종목별 투자자 집계
# ==========================================

summary = (
    df.groupby(
        ["code", "name", "market"],
        as_index=False,
    )
    .agg(
        investor_count=(
            "investor",
            "nunique",
        ),
    )
)


summary["net_buy_investors"] = (
    df[df["net_amount"] > 0]
    .groupby("code")["investor"]
    .nunique()
    .reindex(summary["code"])
    .fillna(0)
    .astype(int)
    .values
)


# ==========================================
# 상단 요약
# ==========================================

total_stocks = (
    len(universe_data.get("stocks", []))
    if universe_data
    else summary["code"].nunique()
)

multi_buy = int(
    (summary["net_buy_investors"] >= 2).sum()
)

all_buy = int(
    (summary["net_buy_investors"] == 3).sum()
)

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        "전체 수집 종목",
        f"{total_stocks:,}",
    )

with col2:
    st.metric(
        "2개 이상 순매수",
        f"{multi_buy:,}",
    )

with col3:
    st.metric(
        "3개 투자자 순매수",
        f"{all_buy:,}",
    )


# ==========================================
# 투자자 / 시장 선택
# ==========================================

st.markdown(
    '<div class="section-title">투자자별 순매수 랭킹</div>',
    unsafe_allow_html=True,
)

col1, col2 = st.columns(2)

with col1:

    investor = st.selectbox(
        "투자자 선택",
        ["외국인", "기관", "개인"],
        index=0,
    )

with col2:

    market = st.selectbox(
        "시장 선택",
        ["전체", "KOSPI", "KOSDAQ"],
        index=0,
    )


# ==========================================
# 검색 / 정렬
# ==========================================

col1, col2 = st.columns([2, 1])

with col1:

    search = st.text_input(
        "종목 검색",
        placeholder="종목명 또는 종목코드 입력",
    )

with col2:

    sort_option = st.selectbox(
        "정렬 기준",
        [
            "순매수 금액순",
            "순매수 수량순",
            "종목명순",
        ],
    )


# ==========================================
# 투자자 필터
# ==========================================

view = df[
    df["investor"] == investor
].copy()


if market != "전체":

    view = view[
        view["market"] == market
    ]


if search:

    keyword = search.strip().lower()

    view = view[
        view["name"].astype(str).str.lower().str.contains(
            keyword,
            na=False,
        )
        |
        view["code"].astype(str).str.contains(
            keyword,
            na=False,
        )
    ]


if sort_option == "순매수 금액순":

    view = view.sort_values(
        "net_amount",
        ascending=False,
    )

elif sort_option == "순매수 수량순":

    view = view.sort_values(
        "net_quantity",
        ascending=False,
    )

else:

    view = view.sort_values(
        "name",
        ascending=True,
    )


# ==========================================
# 종목별 순매수 테이블
# ==========================================

st.markdown(
    f"### {investor} 순매수 종목 "
    f"({len(view):,}개)",
)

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

table["순매수 수량"] = table[
    "순매수 수량"
].map(format_number)

table["순매수 금액"] = table[
    "순매수 금액"
].map(format_number)

st.dataframe(
    table,
    use_container_width=True,
    hide_index=True,
    height=550,
)


# ==========================================
# 모바일 종목 카드
# ==========================================

st.markdown(
    '<div class="section-title">종목 카드 보기</div>',
    unsafe_allow_html=True,
)

for _, row in view.head(30).iterrows():

    amount = number(row["net_amount"])
    quantity = number(row["net_quantity"])

    amount_class = (
        "positive"
        if amount is not None and amount > 0
        else "negative"
        if amount is not None and amount < 0
        else ""
    )

    with st.container(border=True):

        col1, col2 = st.columns([2, 1])

        with col1:

            st.markdown(
                f"**{row['name']}**"
            )

            st.caption(
                f"{row['code']} · {row['market']}"
            )

        with col2:

            st.markdown(
                f'<div class="{amount_class}" '
                f'style="text-align:right">'
                f'{format_number(amount)}</div>',
                unsafe_allow_html=True,
            )

        st.caption(
            f"순매수 수량: {format_number(quantity)}"
            f" · 거래일: {row['date']}"
        )


# ==========================================
# 종목 상세 분석
# ==========================================

st.markdown(
    '<div class="section-title">종목 상세 분석</div>',
    unsafe_allow_html=True,
)

if not view.empty:

    selected = st.selectbox(
        "상세 분석 종목",
        view["code"].tolist(),
        format_func=lambda code: (
            f"{view.loc[view['code'] == code, 'name'].iloc[0]} ({code})"
        ),
    )

    stock_price = prices.get(selected)

    if stock_price:

        history = stock_price.get(
            "price_history",
            [],
        )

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
            )

            if not price_df.empty:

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
                    height=320,
                    margin={
                        "l": 10,
                        "r": 10,
                        "t": 25,
                        "b": 10,
                    },
                    plot_bgcolor="white",
                    paper_bgcolor="white",
                    xaxis_title=None,
                    yaxis_title="종가 (원)",
                    showlegend=False,
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True,
                )

            else:

                st.info("유효한 주가 데이터가 없습니다.")

        else:

            st.info("주가 이력이 없습니다.")

    else:

        st.info(
            "선택한 종목의 주가 데이터가 없습니다."
        )


# ==========================================
# 투자자 동시 순매수 분석
# ==========================================

st.markdown(
    '<div class="section-title">투자자 동시 순매수 분석</div>',
    unsafe_allow_html=True,
)

positive = df[
    df["net_amount"] > 0
]

buy_summary = (
    positive.groupby(
        ["code", "name", "market"],
        as_index=False,
    )
    .agg(
        순매수투자자수=(
            "investor",
            "nunique",
        )
    )
)

buy_summary = buy_summary.sort_values(
    "순매수투자자수",
    ascending=False,
)

st.dataframe(
    buy_summary.rename(
        columns={
            "code": "종목코드",
            "name": "종목명",
            "market": "시장",
        }
    ),
    use_container_width=True,
    hide_index=True,
)


# ==========================================
# 푸터
# ==========================================

st.divider()

st.caption(
    "본 서비스는 투자 데이터 분석용이며 "
    "투자 권유 또는 매매 추천이 아닙니다."
)

