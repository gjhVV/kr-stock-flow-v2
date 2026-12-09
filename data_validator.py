
import math
import re

from datetime import date

from config import (
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    STOCK_LIST_FILE,
    INVESTORS,
    MARKETS,
    KST,
)

from storage import load_ranking, load_prices, load_stock_list
from utils import now_korea, parse_date


class ValidationResult:

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.stats = {}

    @property
    def success(self):
        return not self.errors

    def report(self):

        print("\n========== 데이터 검증 ==========")

        print("오류:", len(self.errors))
        print("경고:", len(self.warnings))

        for key, value in self.stats.items():
            print(f"{key}: {value}")

        for error in self.errors:
            print("[오류]", error)

        for warning in self.warnings:
            print("[경고]", warning)

        print(
            "최종 결과:",
            "정상" if self.success else "검증 실패",
        )


def valid_number(value):

    if isinstance(value, bool):
        return False

    try:
        return math.isfinite(float(value))
    except (ValueError, TypeError, OverflowError):
        return False


def valid_code(value):

    return (
        isinstance(value, str)
        and re.fullmatch(r"\d{6}", value) is not None
        and value != "000000"
    )


def validate_all():

    result = ValidationResult()

    universe = load_stock_list()
    ranking = load_ranking()
    prices = load_prices()

    stocks = universe.get("stocks", [])

    if not isinstance(stocks, list) or not stocks:
        result.errors.append("종목 목록이 비어 있습니다.")
        stocks = []

    codes = set()

    for stock in stocks:

        if not isinstance(stock, dict):
            result.errors.append("종목 항목 형식 오류")
            continue

        code = stock.get("code")

        if not valid_code(code):
            result.errors.append(f"종목코드 오류: {code}")
            continue

        if code in codes:
            result.errors.append(f"종목 중복: {code}")

        codes.add(code)

        if stock.get("market") not in MARKETS:
            result.errors.append(f"시장 구분 오류: {code}")

        if stock.get("stock_type") != "COMMON":
            result.errors.append(f"일반주식 구분 오류: {code}")

    rows = ranking.get("rows", [])

    if not isinstance(rows, list):
        result.errors.append("수급 rows 형식 오류")
        rows = []

    seen = set()

    for row in rows:

        if not isinstance(row, dict):
            result.errors.append("수급 항목 형식 오류")
            continue

        code = row.get("code")
        investor = row.get("investor")
        traded_date = parse_date(row.get("date"))

        if not valid_code(code):
            result.errors.append(f"수급 종목코드 오류: {code}")

        if investor not in INVESTORS:
            result.errors.append(f"투자자 오류: {investor}")

        if row.get("market") not in MARKETS:
            result.errors.append(f"수급 시장 오류: {code}")

        if not valid_number(row.get("net_quantity")):
            result.errors.append(f"수급 수량 오류: {code}")

        if not valid_number(row.get("net_amount")):
            result.errors.append(f"수급 금액 오류: {code}")

        if traded_date is None:
            result.errors.append(f"수급 날짜 오류: {code}")
        elif traded_date > now_korea().date():
            result.errors.append(f"미래 수급 날짜: {code}")

        key = (code, investor, row.get("date"))

        if key in seen:
            result.errors.append(f"중복 수급 데이터: {key}")

        seen.add(key)

        if code not in codes:
            result.warnings.append(f"종목 목록에 없는 수급: {code}")

    price_stocks = prices.get("stocks", {})

    if not isinstance(price_stocks, dict):
        result.errors.append("주가 stocks 형식 오류")
        price_stocks = {}

    total_history = 0

    for code, stock in price_stocks.items():

        if not valid_code(code):
            result.errors.append(f"주가 종목코드 오류: {code}")
            continue

        if not isinstance(stock, dict):
            result.errors.append(f"주가 항목 형식 오류: {code}")
            continue

        history = stock.get("price_history", [])

        if not isinstance(history, list) or len(history) < 2:
            result.errors.append(f"주가 이력 부족: {code}")
            continue

        total_history += len(history)

        previous = None
        seen_dates = set()

        for item in history:

            if not isinstance(item, dict):
                result.errors.append(f"주가 항목 오류: {code}")
                continue

            traded_date = parse_date(item.get("date"))
            close = item.get("close")

            if traded_date is None:
                result.errors.append(f"주가 날짜 오류: {code}")
                continue

            if traded_date > now_korea().date():
                result.errors.append(f"미래 주가: {code}")

            if not valid_number(close) or float(close) <= 0:
                result.errors.append(f"종가 오류: {code}")

            if traded_date in seen_dates:
                result.errors.append(f"주가 날짜 중복: {code}")

            if previous is not None and traded_date <= previous:
                result.errors.append(f"주가 정렬 오류: {code}")

            seen_dates.add(traded_date)
            previous = traded_date

        latest = stock.get("latest")

        if not isinstance(latest, dict):
            result.errors.append(f"최신 주가 정보 누락: {code}")

        elif history and latest.get("date") != history[-1].get("date"):
            result.errors.append(f"최신 주가 불일치: {code}")

    result.stats = {
        "전체 종목": len(codes),
        "수급 데이터": len(rows),
        "주가 종목": len(price_stocks),
        "전체 주가 이력": total_history,
    }

    result.report()

    return result.success


if __name__ == "__main__":

    if not validate_all():
        raise SystemExit(1)
