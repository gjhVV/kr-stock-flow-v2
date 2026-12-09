
import math

from datetime import (
    date,
    datetime,
    timezone,
    timedelta,
)


# ==========================================
# 한국 시간
# ==========================================

KST = timezone(timedelta(hours=9))


def now_korea():
    """현재 한국 시간"""
    return datetime.now(KST)


def today_korea():
    """현재 한국 날짜"""
    return now_korea().date()


# ==========================================
# 숫자 변환
# ==========================================

def parse_number(value):
    """문자열 및 숫자를 안전하게 숫자로 변환"""

    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(
            str(value).replace(",", "").strip()
        )

        if not math.isfinite(number):
            return None

        return number

    except (
        ValueError,
        TypeError,
        OverflowError,
    ):
        return None


# ==========================================
# 날짜 변환
# ==========================================

def parse_date(value):
    """날짜 문자열을 date 객체로 변환"""

    if not value:
        return None

    try:
        return date.fromisoformat(
            str(value).strip()[:10]
        )

    except (ValueError, TypeError):
        return None


# ==========================================
# 종목 코드 정규화
# ==========================================

def normalize_code(value):
    """국내 주식 종목코드 6자리 정규화"""

    if value is None:
        return None

    code = str(value).strip()

    if code.endswith(".0") and code[:-2].isdigit():
        code = code[:-2]

    if not code.isdigit() or not 1 <= len(code) <= 6:
        return None

    code = code.zfill(6)

    if code == "000000":
        return None

    return code
