
import json
import math
import re

from pathlib import Path
from datetime import date, datetime

from config import (
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    STOCK_LIST_FILE,
    INVESTORS,
    MARKETS,
    KST,
)


# ==========================================
# 공통 결과 관리
# ==========================================

class ValidationResult:

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.checks = 0
        self.stats = {}

    @property
    def success(self):
        return len(self.errors) == 0

    def check(self, condition, message):

        self.checks += 1

        if not condition:
            self.errors.append(message)

    def warn(self, message):
        self.warnings.append(message)

    def report(self):

        print("\n========== 데이터 검증 결과 ==========")

        print(f"검사 항목: {self.checks}")
        print(f"오류: {len(self.errors)}")
        print(f"경고: {len(self.warnings)}")

        if self.stats:

            print("\n[데이터 현황]")

            for key, value in self.stats.items():
                print(f"- {key}: {value}")

        if self.errors:

            print("\n[오류]")

            for error in self.errors:
                print(f"- {error}")

        if self.warnings:

            print("\n[경고]")

            for warning in self.warnings:
                print(f"- {warning}")

        print(
            "\n최종 결과:",
            "정상" if self.success else "검증 실패",
        )


# ==========================================
# JSON 읽기
# ==========================================

def load_json(path, result):

    path = Path(path)

    result.check(
        path.exists(),
        f"파일 없음: {path.name}",
    )

    if not path.exists():
        return None

    try:

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:

            data = json.load(file)

        result.check(
            isinstance(data, dict),
            f"JSON 최상위 형식 오류: {path.name}",
        )

        return data if isinstance(data, dict) else None

    except (json.JSONDecodeError, OSError) as error:

        result.errors.append(
            f"JSON 읽기 실패: {path.name} - {error}"
        )

        return None


# ==========================================
# 숫자 검증
# ==========================================

def valid_number(value):

    if isinstance(value, bool):
        return False

    try:

        number = float(value)

        return math.isfinite(number)

    except (ValueError, TypeError, OverflowError):

        return False


# ==========================================
# 종목코드 검증
# ==========================================

def valid_code(code):

    return (
        isinstance(code, str)
        and re.fullmatch(r"\d{6}", code) is not None
        and code != "000000"
    )


# ==========================================
# 날짜 검증
# ==========================================

def valid_date(value):

    if not isinstance(value, str):
        return False

    try:

        parsed = date.fromisoformat(value[:10])

        return (
            len(value) >= 10
            and value[:10] == parsed.isoformat()
        )

    except (ValueError, TypeError):

        return False


def is_future_date(value):

    if not valid_date(value):
        return False

    return date.fromisoformat(
        value[:10]
    ) > datetime.now(KST).date()


# ==========================================
# 종목 목록 검증
# ==========================================

def validate_stock_universe(result):

    data = load_json(
        STOCK_LIST_FILE,
        result,
    )

    if data is None:
        return set()

    stocks = data.get("stocks")

    result.check(
        isinstance(stocks, list),
        "종목 목록 형식 오류",
    )

    if not isinstance(stocks, list):
        return set()

    codes = set()

    market_counts = {
        market: 0
        for market in MARKETS
    }

    for stock in stocks:

        if not isinstance(stock, dict):

            result.errors.append(
                "종목 데이터 형식 오류"
            )

            continue

        code = stock.get("code")

        result.check(
            valid_code(code),
            f"잘못된 종목코드: {code}",
        )

        result.check(
            isinstance(stock.get("name"), str)
            and bool(stock.get("name").strip()),
            f"종목명 누락: {code}",
        )

        market = stock.get("market")

        result.check(
            market in MARKETS,
            f"시장 구분 오류: {code}",
        )

        result.check(
            stock.get("stock_type") == "COMMON",
            f"일반주식 구분 오류: {code}",
        )

        if code in codes:

            result.errors.append(
                f"중복 종목코드: {code}"
            )

        codes.add(code)

        if market in market_counts:
            market_counts[market] += 1

    result.check(
        len(stocks) > 0,
        "종목 목록이 비어 있습니다.",
    )

    result.stats["전체 종목"] = len(codes)

    for market, count in market_counts.items():

        result.stats[MARKETS[market]] = count

    return codes


# ==========================================
# 투자자 데이터 검증
# ==========================================

def validate_ranking(result, stock_codes):

    data = load_json(
        RANKING_FILE,
        result,
    )

    if data is None:
        return

    rows = data.get("stocks")

    result.check(
        isinstance(rows, list),
        "투자자 데이터 형식 오류",
    )

    if not isinstance(rows, list):
        return

    result.check(
        len(rows) > 0,
        "투자자 데이터가 없습니다.",
    )

    seen = set()

    investor_counts = {
        investor: 0
        for investor in INVESTORS
    }

    dates = set()

    for row in rows:

        if not isinstance(row, dict):

            result.errors.append(
                "투자자 데이터 항목 형식 오류"
            )

            continue

        code = row.get("code")
        investor = row.get("investor")
        traded_date = row.get("date")

        result.check(
            valid_code(code),
            f"투자자 데이터 종목코드 오류: {code}",
        )

        result.check(
            investor in INVESTORS,
            f"투자자 구분 오류: {investor}",
        )

        result.check(
            valid_number(row.get("net_quantity")),
            f"순매수 수량 오류: {code}",
        )

        result.check(
            valid_number(row.get("net_amount")),
            f"순매수 금액 오류: {code}",
        )

        result.check(
            valid_date(traded_date),
            f"거래일 오류: {code}",
        )

        if valid_date(traded_date):

            result.check(
                not is_future_date(traded_date),
                f"미래 거래일 데이터: {code}",
            )

            dates.add(traded_date[:10])

        if valid_code(code):

            if stock_codes and code not in stock_codes:

                result.warn(
                    f"종목 목록에 없는 수급 데이터: {code}"
                )

        key = (
            code,
            investor,
            traded_date,
        )

        if key in seen:

            result.errors.append(
                f"중복 투자자 데이터: {key}"
            )

        seen.add(key)

        if investor in investor_counts:
            investor_counts[investor] += 1

    result.stats["수급 데이터"] = len(rows)

    result.stats["수급 거래일"] = len(dates)

    for investor, count in investor_counts.items():

        result.stats[f"{investor} 데이터"] = count

    if not any(investor_counts.values()):

        result.warn(
            "유효한 투자자 데이터가 없습니다."
        )


# ==========================================
# 주가 데이터 검증
# ==========================================

def validate_prices(result, stock_codes):

    data = load_json(
        PRICE_HISTORY_FILE,
        result,
    )

    if data is None:
        return

    stocks = data.get("stocks")

    result.check(
        isinstance(stocks, dict),
        "주가 데이터 형식 오류",
    )

    if not isinstance(stocks, dict):
        return

    result.check(
        len(stocks) > 0,
        "주가 데이터가 비어 있습니다.",
    )

    total_history = 0

    for code, stock in stocks.items():

        result.check(
            valid_code(code),
            f"주가 종목코드 오류: {code}",
        )

        if stock_codes and code not in stock_codes:

            result.warn(
                f"종목 목록에 없는 주가 데이터: {code}"
            )

        if not isinstance(stock, dict):

            result.errors.append(
                f"주가 데이터 항목 오류: {code}"
            )

            continue

        history = stock.get("price_history")

        result.check(
            isinstance(history, list) and len(history) >= 2,
            f"주가 이력 부족: {code}",
        )

        if not isinstance(history, list):
            continue

        total_history += len(history)

        previous_date = None
        seen_dates = set()

        for item in history:

            if not isinstance(item, dict):

                result.errors.append(
                    f"주가 항목 형식 오류: {code}"
                )

                continue

            traded_date = item.get("date")
            close = item.get("close")

            result.check(
                valid_date(traded_date),
                f"주가 날짜 오류: {code}",
            )

            result.check(
                valid_number(close)
                and float(close) > 0,
                f"종가 오류: {code}",
            )

            if valid_date(traded_date):

                current_date = traded_date[:10]

                result.check(
                    not is_future_date(current_date),
                    f"미래 주가 데이터: {code}",
                )

                result.check(
                    current_date not in seen_dates,
                    f"주가 날짜 중복: {code} {current_date}",
                )

                seen_dates.add(current_date)

                if previous_date is not None:

                    result.check(
                        current_date > previous_date,
                        f"주가 날짜 정렬 오류: {code}",
                    )

                previous_date = current_date

        latest = stock.get("latest")

        if history and isinstance(latest, dict):

            result.check(
                latest.get("date") == history[-1].get("date"),
                f"최신 종가 정보 불일치: {code}",
            )

        elif latest is not None:

            result.errors.append(
                f"최신 종가 데이터 형식 오류: {code}"
            )

    result.stats["주가 종목"] = len(stocks)

    result.stats["전체 주가 이력"] = total_history


# ==========================================
# 전체 검증
# ==========================================

def validate_all():

    result = ValidationResult()

    print(
        "국내 주식 데이터 전체 검증 시작"
    )

    stock_codes = validate_stock_universe(
        result
    )

    validate_ranking(
        result,
        stock_codes,
    )

    validate_prices(
        result,
        stock_codes,
    )

    result.report()

    return result.success


# ==========================================
# 실행
# ==========================================

if __name__ == "__main__":

    success = validate_all()

    if not success:
        raise SystemExit(1)

    print(
        "\n모든 데이터 검증 완료"
    )
