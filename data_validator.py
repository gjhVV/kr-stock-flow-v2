
from collections import Counter
from datetime import date


VALID_MARKETS = {"KOSPI", "KOSDAQ"}

VALID_INVESTORS = {
    "외국인",
    "기관",
    "개인",
}


def validate_universe(stocks):
    """전체 종목 목록 검사"""

    errors = []

    if not isinstance(stocks, list) or not stocks:
        raise ValueError("종목 목록이 비어 있습니다.")

    codes = []

    for stock in stocks:
        code = str(stock.get("code", ""))

        if len(code) != 6 or not code.isalnum():
            errors.append(f"잘못된 종목 코드: {code}")

        if stock.get("market") not in VALID_MARKETS:
            errors.append(f"잘못된 시장: {code}")

        if not stock.get("name"):
            errors.append(f"종목명 누락: {code}")

        codes.append(code)

    duplicates = [
        code for code, count in Counter(codes).items()
        if count > 1
    ]

    if duplicates:
        errors.append(
            f"중복 종목 코드: {duplicates[:10]}"
        )

    if errors:
        raise ValueError("\n".join(errors))

    return True


def validate_prices(data):
    """주가 데이터 검사"""

    if not isinstance(data, dict):
        raise ValueError("주가 데이터 형식 오류")

    stocks = data.get("stocks")

    if not isinstance(stocks, list) or not stocks:
        raise ValueError("주가 목록이 비어 있습니다.")

    codes = set()

    for stock in stocks:
        code = str(stock.get("code", ""))

        if code in codes:
            raise ValueError(f"중복 주가 데이터: {code}")

        codes.add(code)

        if stock.get("market") not in VALID_MARKETS:
            raise ValueError(f"시장 오류: {code}")

        close = stock.get("close")

        if not isinstance(close, (int, float)) or close <= 0:
            raise ValueError(f"종가 오류: {code}")

        history = stock.get("price_history")

        if not isinstance(history, list) or not history:
            raise ValueError(f"차트 데이터 누락: {code}")

        dates = []

        for item in history:
            traded_date = item.get("date")
            price = item.get("close")

            try:
                date.fromisoformat(traded_date)
            except (ValueError, TypeError):
                raise ValueError(
                    f"거래일 오류: {code}"
                )

            if not isinstance(price, (int, float)) or price <= 0:
                raise ValueError(
                    f"과거 종가 오류: {code}"
                )

            dates.append(traded_date)

        if dates != sorted(set(dates)):
            raise ValueError(
                f"거래일 중복 또는 정렬 오류: {code}"
            )

        if history[-1]["close"] != close:
            raise ValueError(
                f"최근 종가 불일치: {code}"
            )

    return True


def validate_ranking(rows):
    """투자자별 순매수 데이터 검사"""

    if not isinstance(rows, list) or not rows:
        raise ValueError("랭킹 데이터가 비어 있습니다.")

    seen = set()

    for row in rows:
        code = str(row.get("code", ""))
        investor = row.get("investor")

        if len(code) != 6 or not code.isalnum():
            raise ValueError(f"종목 코드 오류: {code}")

        if row.get("market") not in VALID_MARKETS:
            raise ValueError(f"시장 오류: {code}")

        if investor not in VALID_INVESTORS:
            raise ValueError(
                f"투자자 구분 오류: {investor}"
            )

        quantity = row.get("net_quantity")

        if not isinstance(quantity, (int, float)):
            raise ValueError(
                f"순매수 수량 오류: {code}"
            )

        key = (code, investor)

        if key in seen:
            raise ValueError(
                f"중복 투자자 데이터: {code} / {investor}"
            )

        seen.add(key)

    return True

