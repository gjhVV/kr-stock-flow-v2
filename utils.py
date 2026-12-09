
import math
from datetime import datetime, timezone, timedelta


KST = timezone(timedelta(hours=9))


def now_korea():
    return datetime.now(KST)


def parse_number(value):

    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(
            str(value).replace(",", "").strip()
        )

        if not math.isfinite(number):
            return None

        return number

    except (ValueError, TypeError, OverflowError):
        return None
