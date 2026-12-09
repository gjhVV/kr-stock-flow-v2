
import math
import re

import pandas as pd

from config import INVESTORS, MARKETS


REQUIRED_COLUMNS = [
    "code",
    "name",
    "market",
    "investor",
    "net_quantity",
    "net_amount",
    "date",
]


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


def prepare_ranking(rows):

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

    df["net_quantity"] = df["net_quantity"].apply(safe_number)

    df["net_amount"] = df["net_amount"].apply(safe_number)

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


def get_latest_ranking(df):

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

        part = latest[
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
            part,
            on="code",
            how="left",
        )

    return summary.sort_values(
        "total_net_amount",
        ascending=False,
    ).reset_index(drop=True)


def get_consensus_ranking(df):

    latest = get_latest_ranking(df)

    if latest.empty:
        return pd.DataFrame()

    # 세 투자자 데이터가 모두 존재하고
    # 거래일이 동일한 종목만 비교
    result = (
        latest.groupby(
            ["code", "name", "market", "date"],
            as_index=False,
        )
        .agg(
            investor_count=("investor", "nunique"),
            buy_count=(
                "net_amount",
                lambda x: int((x > 0).sum()),
            ),
            total_net_amount=("net_amount", "sum"),
        )
    )

    result = result[
        result["investor_count"] == len(INVESTORS)
    ]

    return result.sort_values(
        ["buy_count", "total_net_amount"],
        ascending=[False, False],
    ).reset_index(drop=True)


def get_multi_investor_ranking(
    df,
    min_investors=2,
    market="전체",
):

    if min_investors not in (2, 3):
        raise ValueError("2 또는 3만 허용합니다.")

    result = get_consensus_ranking(df)

    if result.empty:
        return result

    result = result[
        result["buy_count"] >= min_investors
    ]

    if market != "전체":
        result = result[
            result["market"] == market
        ]

    return result.sort_values(
        ["buy_count", "total_net_amount"],
        ascending=[False, False],
    ).reset_index(drop=True)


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
            buy_count=("net_amount", lambda x: int((x > 0).sum())),
            sell_count=("net_amount", lambda x: int((x < 0).sum())),
        )
    )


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
        view = view[
            view["code"] == str(code).zfill(6)
        ]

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


def get_buy_streak(df, code, investor):

    if df.empty or investor not in INVESTORS:
        return 0

    view = df[
        (df["code"] == str(code).zfill(6))
        & (df["investor"] == investor)
    ].sort_values("date")

    streak = 0

    for amount in reversed(
        view["net_amount"].tolist()
    ):

        if amount > 0:
            streak += 1
        else:
            break

    return streak


def get_stock_investor_detail(df, code):

    if df.empty:
        return pd.DataFrame()

    latest = get_latest_ranking(df)

    result = latest[
        latest["code"] == str(code).zfill(6)
    ].copy()

    return result.sort_values(
        "net_amount",
        ascending=False,
    ).reset_index(drop=True)


def get_price_analysis(price_data, code):

    stock = price_data.get(
        str(code).zfill(6),
        {},
    )

    history = stock.get("price_history", [])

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
        price_df.dropna(subset=["date", "close"])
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
        "previous_price": float(price_df.iloc[-2]["close"]),
        "change": latest - first,
        "change_rate": (latest - first) / first * 100,
        "start_date": price_df.iloc[0]["date"].date(),
        "latest_date": price_df.iloc[-1]["date"].date(),
        "history": price_df.reset_index(drop=True),
    }


def get_flow_score(df):

    latest = get_latest_ranking(df)

    if latest.empty:
        return pd.DataFrame()

    latest = latest.copy()

    latest["direction"] = latest["net_amount"].apply(
        lambda value: (
            1 if value > 0
            else -1 if value < 0
            else 0
        )
    )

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

    result["flow_score"] = (
        result["flow_score"] * 100 / len(INVESTORS)
    ).round().astype(int)

    return result.sort_values(
        ["flow_score", "net_amount"],
        ascending=[False, False],
    ).reset_index(drop=True)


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
        "multi_2": get_multi_investor_ranking(df, 2),
        "multi_3": get_multi_investor_ranking(df, 3),
        "market_summary": get_market_summary(df),
        "flow_score": get_flow_score(df),
        "prices": prices,
    }
