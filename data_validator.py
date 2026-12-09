
import math
import re

from config import (
    INVESTORS,
    MARKETS,
    MIN_EXPECTED_STOCKS,
)

from storage import (
    load_ranking,
    load_prices,
    load_stock_list,
)

from utils import now_korea, parse_date


class ValidationResult:

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.stats = {}

    @property
    def success(self):
        return len(self.errors) == 0

    def error(self, message):
        self.errors.append(message)

    def warn(self, message):
        self.warnings.append(message)

    def report(self):

        print("\n========== 데이터 검증 결과 ==========")

        print("검사 오류:", len(self.errors))
        print("경고:", len(self.warnings))

        if self.stats:
            print("\n[데이터 현황]")

            for key, value in self.stats.items():
                print(f"- {key}: {value}")

        if self.errors:
            print("\n[오류]")

            for error in self.errors:
                print("[오류]", error)

        if self.warnings:
            print("\n[경고]")

            for warning in self.warnings:
                print("[경고]", warning)

        print(
            "\n최종 결과:",
            "정상" if self.success else "검증 실패",
        )


def valid_number(value):

    if value is None or isinstance(value, bool):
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


def validate_universe(result):

    universe = load_stock_list()

    stocks = universe.get("stocks", [])

    if not isinstance(stocks, list):
        result.error("종목 목록 stocks 형식 오류")
        return set(), {}

    if not stocks:
        result.error("종목 목록이 비어 있습니다.")

    codes = set()
    market_counts = {market: 0 for market in MARKETS}

    for stock in stocks:

        if not isinstance(stock, dict):
            result.error("종목 항목 형식 오류")
            continue

        code = stock.get("code")

        if not valid_code(code):
            result.error(f"종목코드 오류: {code}")
            continue

        if code in codes:
            result.error(f"종목 중복: {code}")

        codes.add(code)

        if not isinstance(stock.get("name"), str) or not stock["name"].strip():
            result.error(f"종목명 오류: {code}")

        market = stock.get("market")

        if market not in MARKETS:
            result.error(f"시장 구분 오류: {code}")
        else:
            market_counts[market] += 1

        if stock.get("stock_type") != "COMMON":
            result.error(f"일반주식 구분 오류: {code}")

    if stocks and len(stocks) < MIN_EXPECTED_STOCKS:
        result.warn(
            f"종목 수가 예상보다 적습니다: {len(stocks)}개"
        )

    return codes, market_counts


def validate_ranking(result, codes):

    ranking = load_ranking()

    rows = ranking.get("rows", [])

    if not isinstance(rows, list):
        result.error("수급 rows 형식 오류")
        return 0

    if not rows:
        result.error("수급 데이터가 비어 있습니다.")

    seen = set()
    investor_counts = {name: 0 for name in INVESTORS}

    today = now_korea().date()

    for row in rows:

        if not isinstance(row, dict):
            result.error("수급 항목 형식 오류")
            continue

        code = row.get("code")
        investor = row.get("investor")
        traded_date_raw = row.get("date")
        traded_date = parse_date(traded_date_raw)

        if not valid_code(code):
            result.error(f"수급 종목코드 오류: {code}")

        if investor not in INVESTORS:
            result.error(f"투자자 오류: {investor}")
        else:
            investor_counts[investor] += 1

        if row.get("market") not in MARKETS:
            result.error(f"수급 시장 오류: {code}")

        if not isinstance(row.get("name"), str) or not row["name"].strip():
            result.error(f"수급 종목명 오류: {code}")

        if not valid_number(row.get("net_quantity")):
            result.error(f"수급 수량 오류: {code}")

        if not valid_number(row.get("net_amount")):
            result.error(f"수급 금액 오류: {code}")

        if traded_date is None:
            result.error(f"수급 날짜 오류: {code}")

        elif traded_date > today:
            result.error(f"미래 수급 날짜: {code}")

        key = (code, investor, traded_date_raw)

        if key in seen:
            result.error(f"중복 수급 데이터: {key}")

        seen.add(key)

        if valid_code(code) and code not in codes:
            result.warn(f"종목 목록에 없는 수급: {code}")

    for investor, count in investor_counts.items():
        result.stats[f"{investor} 수급"] = count

    return len(rows)


def validate_prices(result, codes):

    prices = load_prices()

    price_stocks = prices.get("stocks", {})

    if not isinstance(price_stocks, dict):
        result.error("주가 stocks 형식 오류")
        return 0, 0

    if not price_stocks:
        result.error("주가 데이터가 비어 있습니다.")

    total_history = 0
    today = now_korea().date()

    for code, stock in price_stocks.items():

        if not valid_code(code):
            result.error(f"주가 종목코드 오류: {code}")
            continue

        if code not in codes:
            result.warn(f"종목 목록에 없는 주가: {code}")

        if not isinstance(stock, dict):
            result.error(f"주가 항목 형식 오류: {code}")
            continue

        history = stock.get("price_history", [])

        if not isinstance(history, list):
            result.error(f"주가 이력 형식 오류: {code}")
            continue

        if len(history) < 2:
            result.error(f"주가 이력 부족: {code}")
            continue

        total_history += len(history)

        previous = None
        seen_dates = set()

        for item in history:

            if not isinstance(item, dict):
                result.error(f"주가 항목 오류: {code}")
                continue

            traded_date = parse_date(item.get("date"))
            close = item.get("close")

            if traded_date is None:
                result.error(f"주가 날짜 오류: {code}")
                continue

            if traded_date > today:
                result.error(f"미래 주가: {code}")

            if not valid_number(close) or float(close) <= 0:
                result.error(f"종가 오류: {code}")

            if traded_date in seen_dates:
                result.error(f"주가 날짜 중복: {code}")

            if previous is not None and traded_date <= previous:
                result.error(f"주가 정렬 오류: {code}")

            seen_dates.add(traded_date)
            previous = traded_date

        latest = stock.get("latest")

        if not isinstance(latest, dict):
            result.error(f"최신 주가 정보 누락: {code}")

        elif history[-1].get("date") != latest.get("date"):
            result.error(f"최신 주가 날짜 불일치: {code}")

        elif history[-1].get("close") != latest.get("close"):
            result.error(f"최신 주가 종가 불일치: {code}")

    return len(price_stocks), total_history


def validate_all():

    result = ValidationResult()

    print("\n국내 주식 데이터 전체 검증 시작")

    try:

        codes, market_counts = validate_universe(result)

        ranking_count = validate_ranking(result, codes)

        price_count, history_count = validate_prices(result, codes)

        result.stats.update({
            "전체 종목": len(codes),
            "KOSPI 종목": market_counts.get("KOSPI", 0),
            "KOSDAQ 종목": market_counts.get("KOSDAQ", 0),
            "수급 데이터": ranking_count,
            "주가 종목": price_count,
            "전체 주가 이력": history_count,
        })

    except Exception as error:

        result.error(
            f"검증 작업 중 예외 발생: {error}"
        )

    result.report()

    return result.success


if __name__ == "__main__":

    if not validate_all():
        raise SystemExit(1)

    print("\n모든 데이터 검증 완료")
