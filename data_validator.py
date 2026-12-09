
import json
import math
import re

from pathlib import Path
from datetime import date

from config import (
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    STOCK_LIST_FILE,
    INVESTORS,
    MARKETS,
)


# ==========================================
# 공통 결과 관리
# ==========================================

class ValidationResult:

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.checks = 0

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
            return json.load(file)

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

    except (ValueError, TypeError):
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

    try:
        date.fromisoformat(str(value)[:10])
        return True

    except (ValueError, TypeError):
        return False


# ==========================================
# 종목 목록 검증
# ==========================================

def validate_stock_universe(result):

    data = load_json(
        STOCK_LIST_FILE,
        result,
    )

    if data is None:
        return

    stocks = data.get("stocks")

    result.check(
        isinstance(stocks, list),
        "종목 목록 형식 오류",
    )

    if not isinstance(stocks, list):
        return

    codes = set()

    for stock in stocks:

        result.check(
            isinstance(stock, dict),
            "종목 데이터 형식 오류",
        )

        if not isinstance(stock, dict):
            continue

        code = stock.get("code")

        result.check(
            valid_code(code),
            f"잘못된 종목코드: {code}",
        )

        result.check(
            bool(stock.get("name")),
            f"종목명 누락: {code}",
        )

        result.check(
            stock.get("market") in MARKETS,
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

    result.check(
        len(stocks) > 0,
        "종목 목록이 비어 있습니다.",
    )


# ==========================================
# 투자자 데이터 검증
# ==========================================

def validate_ranking(result):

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

    for row in rows:

        if not isinstance(row, dict):
            result.errors.append(
                "투자자 데이터 항목 형식 오류"
            )
            continue

        code = row.get("code")
        investor = row.get("investor")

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
            valid_date(row.get("date")),
            f"거래일 오류: {code}",
        )

        key = (
            code,
            investor,
            row.get("date"),
        )

        if key in seen:
            result.errors.append(
                f"중복 투자자 데이터: {key}"
            )

        seen.add(key)


# ==========================================
# 주가 데이터 검증
# ==========================================

def validate_prices(result):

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

    for code, stock in stocks.items():

        result.check(
            valid_code(code),
            f"주가 종목코드 오류: {code}",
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

        previous_date = None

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
                valid_number(close) and float(close) > 0,
                f"종가 오류: {code}",
            )

            if valid_date(traded_date):

                current_date = str(traded_date)[:10]

                if previous_date is not None:
                    result.check(
                        current_date > previous_date,
                        f"주가 날짜 정렬 오류: {code}",
                    )

                previous_date = current_date


# ==========================================
# 전체 검증
# ==========================================

def validate_all():

    result = ValidationResult()

    print("국내 주식 데이터 전체 검증 시작")

    validate_stock_universe(result)

    validate_ranking(result)

    validate_prices(result)

    result.report()

    return result.success


# ==========================================
# 실행
# ==========================================

if __name__ == "__main__":

    success = validate_all()

    if not success:
        raise SystemExit(1)

    print("\n모든 데이터 검증 완료")
