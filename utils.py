
import math
import re

from datetime import datetime, date, timezone, timedelta

KST = timezone(timedelta(hours=9))


def now_korea():
    return datetime.now(KST)


def today_korea():
    return now_korea().date()


def parse_number(value):

    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(
            str(value).replace(",", "").strip()
        )

        return number if math.isfinite(number) else None

    except (ValueError, TypeError, OverflowError):
        return None


def parse_date(value):

    if not value:
        return None

    try:
        return date.fromisoformat(str(value).strip()[:10])

    except (ValueError, TypeError):
        return None


def normalize_code(value):

    if value is None:
        return None

    code = str(value).strip().upper()

    if re.fullmatch(r"\d+\.0", code):
        code = code[:-2]

    if not re.fullmatch(r"\d{1,6}", code):
        return None

    code = code.zfill(6)

    return None if code == "000000" else code
