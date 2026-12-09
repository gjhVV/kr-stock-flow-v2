
import math
import re

from datetime import date, datetime
from config import KST


def today_korea():
    """한국 기준 오늘 날짜"""
    return datetime.now(KST).date()


def now_korea():
    """한국 기준 현재 시각"""
    return datetime.now(KST)


def normalize_code(code):
    """종목 코드 정규화"""

    value = str(code or "").strip().upper()

    if value.isdigit() and len(value) <= 6:
        value = value.zfill(6)

    if not re.fullmatch(r"[0-9A-Z]{6}", value):
        raise ValueError(f"잘못된 종목 코드: {code}")

    if value == "000000":
        raise ValueError(f"잘못된 종목 코드: {code}")

    return value


def parse_number(value):
    """문자열 숫자 변환"""

    if value is None:
        return None

    try:
        number = float(
            str(value).replace(",", "").strip()
        )

        if not math.isfinite(number):
            return None

        return number

    except (ValueError, TypeError):
        return None


def parse_date(value):
    """날짜 변환"""

    if not value:
        return None

    try:
        return date.fromisoformat(str(value)[:10])

    except (ValueError, TypeError):
        return None


def format_datetime(value=None):
    """한국 시간 ISO 형식"""

    value = value or now_korea()

    return value.isoformat(timespec="seconds")

