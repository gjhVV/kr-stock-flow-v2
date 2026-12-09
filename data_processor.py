
import math
import re

import pandas as pd

from config import INVESTORS, MARKETS


# ==========================================
# 필수 컬럼
# ==========================================

REQUIRED_COLUMNS = [
    "code",
    "name",
    "market",
    "investor",
    "net_quantity",
    "net_amount",
    "date",
]


# ==========================================
# 숫자 처리
# ==========================================

def safe_number(value):

    if isinstance(value, bool):
        return None

    try:
        number = float(
            str(value).replace(",", "").strip()
        )

        return number if math.isfinite(number) else None

    except (ValueError, TypeError, OverflowError):
        return None


# ==========================================
# 데이터 정규화
# ==========================================

def prepare_ranking(rows):
    """수급 데이터를 분석 가능한 DataFrame으로 변환"""

    if not isinstance(rows, list) or not rows:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    df = pd.DataFrame(rows)

    if not all(
        column in df.columns
        for column in REQUIRED_COLUMNS
    ):
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    df = df[REQUIRED_COLUMNS].copy()

    df["code"] = (
        df["code"]
        .astype(str)
        .str.strip()
    )

    df["code"] = df["code"].apply(
        lambda value: (
            value.zfill(6)
            if re.fullmatch(r"\d{1,6}", value)
            else value
        )
    )

    df["name"] = df["name"].astype(str).str.strip()
    df["market"] = df["market"].astype(str).str.upper()
    df["investor"] = df["investor"].astype(str).str.strip()

    df["net_quantity"] = pd.to_numeric(
        df["net_quantity"],
        errors="coerce",
    )

    df["net_amount"] = pd.to_numeric(
        df["net_amount"],
        errors="coerce",
    )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce",
    ).dt.normalize()

    df = df.dropna(
        subset=[
            "net_quantity",
            "net_amount",
            "date",
        ]
    )

    df = df[
        df["code"].str.fullmatch(r"\d{6}", na=False)
        & (df["code"] != "000000")
        & df["name"].ne("")
        & df["market"].isin(MARKETS)
        & df["investor"].isin(INVESTORS)
    ]

    df = df.drop_duplicates(
        subset=["code", "investor", "date"],
        keep="last",
    )

    return df.sort_values(
        ["date", "code", "investor"]
    ).reset_index(drop=True)


# ==========================================
# 최신 데이터
# ==========================================

def get_latest_ranking(df):
    """종목별 투자자의 가장 최근 데이터"""

    if df.empty:
        return df.copy()

    latest = (
        df.sort_values("date")
        .groupby(
            ["code", "investor"],
            as_index=False,
        )
        .tail(1)
    )

    return latest.reset_index(drop=True)


# ==========================================
# 투자자별 순매수 랭킹
# ==========================================

def get_investor_ranking(
    df,
    investor,
    market="전체",
    sort_by="net_amount",
    ascending=False,
):

    if investor not in INVESTORS:
        return pd.DataFrame()

    if sort_by not in {
        "net_amount",
        "net_quantity",
        "name",
    }:
        sort_by = "net_amount"

    latest = get_latest_ranking(df)

    result = latest[
        latest["investor"] == investor
    ].copy()

    if market != "전체":
        result = result[
            result["market"] == market
        ]

    return result.sort_values(
        sort_by,
        ascending=ascending,
        kind="stable",
    ).reset_index(drop=True)


# ==========================================
# 종목별 수급 집계
# ==========================================

def get_stock_summary(df):

    latest = get_latest_ranking(df)

    if latest.empty:
        return pd.DataFrame()

    summary = (
        latest.groupby(
            ["code", "name", "market"],
            as_index=False,
        )
        .agg(
            investor_count=("investor", "nunique"),
            net_buy_investors=(
                "net_amount",
                lambda x: int((x > 0).sum()),
            ),
            total_net_amount=("net_amount", "sum"),
            total_net_quantity=("net_quantity", "sum"),
            latest_date=("date", "max"),
        )
    )

    for investor in INVESTORS:

        investor_data = latest[
            latest["investor"] == investor
        ][
            ["code", "net_amount", "net_quantity"]
        ].rename(
            columns={
                "net_amount": f"{investor}_순매수금액",
                "net_quantity": f"{investor}_순매수수량",
            }
        )

        summary = summary.merge(
            investor_data,
            on="code",
            how="left",
            validate="one_to_one",
        )

    return summary.sort_values(
        "total_net_amount",
        ascending=False,
    ).reset_index(drop=True)


# ==========================================
# 동시 순매수
# ==========================================

def get_consensus_ranking(df):

    latest = get_latest_ranking(df)

    if latest.empty:
        return pd.DataFrame()

    date_counts = (
        latest.groupby("code")["date"]
        .nunique()
    )

    valid_codes = date_counts[
        date_counts == 1
    ].index

    latest = latest[
        latest["code"].isin(valid_codes)
    ]

    if latest.empty:
        return pd.DataFrame()

    result = (
        latest.assign(
            is_net_buy=latest["net_amount"] > 0
        )
        .groupby(
            ["code", "name", "market", "date"],
            as_index=False,
        )
        .agg(
            buy_count=("is_net_buy", "sum"),
            investor_count=("investor", "nunique"),
            total_net_amount=("net_amount", "sum"),
        )
    )

    result["buy_count"] = result["buy_count"].astype(int)

    return result.sort_values(
        ["buy_count", "total_net_amount"],
        ascending=[False, False],
    ).reset_index(drop=True)


# ==========================================
# 시장별 수급
# ==========================================

def get_market_summary(df):

    latest = get_latest_ranking(df)

    if latest.empty:
        return pd.DataFrame()

    return (
        latest.groupby(
            ["market", "investor"],
            as_index=False,
        )
        .agg(
            stock_count=("code", "nunique"),
            net_amount=("net_amount", "sum"),
            net_quantity=("net_quantity", "sum"),
            buy_count=(
                "net_amount",
                lambda x: int((x > 0).sum()),
            ),
            sell_count=(
                "net_amount",
                lambda x: int((x < 0).sum()),
            ),
        )
        .sort_values(
            ["market", "investor"]
        )
        .reset_index(drop=True)
    )


# ==========================================
# 투자자별 일자 추세
# ==========================================

def get_investor_trend(
    df,
    investor,
    code=None,
    days=20,
):

    if investor not in INVESTORS or df.empty:
        return pd.DataFrame()

    view = df[
        df["investor"] == investor
    ].copy()

    if code is not None:
        code = str(code).zfill(6)
        view = view[view["code"] == code]

    if view.empty:
        return pd.DataFrame()

    daily = (
        view.groupby("date", as_index=False)
        .agg(
            net_amount=("net_amount", "sum"),
            net_quantity=("net_quantity", "sum"),
            stock_count=("code", "nunique"),
        )
        .sort_values("date")
    )

    return daily.tail(
        max(1, int(days))
    ).reset_index(drop=True)


# ==========================================
# 연속 순매수
# ==========================================

def get_buy_streak(df, code, investor):

    if df.empty or investor not in INVESTORS:
        return 0

    code = str(code).zfill(6)

    view = df[
        (df["code"] == code)
        & (df["investor"] == investor)
    ].sort_values("date")

    if view.empty:
        return 0

    streak = 0

    for amount in reversed(
        view["net_amount"].tolist()
    ):

        if amount > 0:
            streak += 1
        else:
            break

    return streak


# ==========================================
# 종목별 투자자 상세
# ==========================================

def get_stock_investor_detail(df, code):

    if df.empty:
        return pd.DataFrame()

    code = str(code).zfill(6)

    latest = get_latest_ranking(df)

    result = latest[
        latest["code"] == code
    ].copy()

    return result.sort_values(
        "net_amount",
        ascending=False,
    ).reset_index(drop=True)


# ==========================================
# 주가 분석
# ==========================================

def get_price_analysis(price_data, code):

    stock = price_data.get(
        str(code).zfill(6),
        {},
    )

    history = stock.get(
        "price_history",
        [],
    )

    if not isinstance(history, list) or len(history) < 2:
        return None

    price_df = pd.DataFrame(history)

    if not {"date", "close"}.issubset(price_df.columns):
        return None

    price_df["date"] = pd.to_datetime(
        price_df["date"],
        errors="coerce",
    )

    price_df["close"] = pd.to_numeric(
        price_df["close"],
        errors="coerce",
    )

    price_df = (
        price_df.dropna(
            subset=["date", "close"]
        )
        .sort_values("date")
        .drop_duplicates("date", keep="last")
    )

    if len(price_df) < 2:
        return None

    first = float(price_df.iloc[0]["close"])
    latest = float(price_df.iloc[-1]["close"])

    if first <= 0:
        return None

    return {
        "code": str(code).zfill(6),
        "latest_price": latest,
        "previous_price": float(
            price_df.iloc[-2]["close"]
        ),
        "change": latest - first,
        "change_rate": (latest / first - 1) * 100,
        "start_date": price_df.iloc[0]["date"].date(),
        "latest_date": price_df.iloc[-1]["date"].date(),
        "history": price_df.reset_index(drop=True),
    }


# ==========================================
# 종합 수급 점수
# ==========================================

def get_flow_score(df):

    latest = get_latest_ranking(df)

    if latest.empty:
        return pd.DataFrame()

    latest = latest.copy()

    latest["direction"] = (
        latest["net_amount"] > 0
    ).astype(int) * 2 - 1

    result = (
        latest.groupby(
            ["code", "name", "market"],
            as_index=False,
        )
        .agg(
            flow_score=("direction", "sum"),
            investor_count=("investor", "nunique"),
            net_amount=("net_amount", "sum"),
        )
    )

    score_map = {
        -3: -100,
        -2: -67,
        -1: -33,
        0: 0,
        1: 33,
        2: 67,
        3: 100,
    }

    result["flow_score"] = result["flow_score"].map(
        score_map
    )

    return result.sort_values(
        ["flow_score", "net_amount"],
        ascending=[False, False],
    ).reset_index(drop=True)


# ==========================================
# 전체 분석
# ==========================================

def analyze_all(ranking_rows, price_data=None):

    df = prepare_ranking(ranking_rows)

    prices = (
        price_data
        if isinstance(price_data, dict)
        else {}
    )

    return {
        "ranking": df,
        "latest": get_latest_ranking(df),
        "summary": get_stock_summary(df),
        "consensus": get_consensus_ranking(df),
        "market_summary": get_market_summary(df),
        "flow_score": get_flow_score(df),
        "prices": prices,
    }

