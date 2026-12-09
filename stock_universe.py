
import re
import time

from pykrx import stock

from utils import today_korea


MARKETS = ("KOSPI", "KOSDAQ")

EXCLUDED_NAME_PATTERNS = (
    r"스팩",
    r"기업인수목적",
    r"리츠",
    r"선박투자",
    r"인프라",
)

PREFERRED_SUFFIX = re.compile(
    r"(우|우B|우C|1우|2우|3우|우\(전환\))$"
)


def is_common_stock(name):
    """일반 보통주 여부를 이름 기준으로 1차 판별"""

    name = str(name).strip()

    if not name:
        return False

    if any(
        re.search(pattern, name, re.IGNORECASE)
        for pattern in EXCLUDED_NAME_PATTERNS
    ):
        return False

    if PREFERRED_SUFFIX.search(name):
        return False

    return True


def get_market_tickers(market, trading_date):
    """시장별 종목 목록 조회"""

    tickers = stock.get_market_ticker_list(
        date=trading_date,
        market=market,
    )

    result = []

    for code in tickers:
        name = stock.get_market_ticker_name(code)

        if not is_common_stock(name):
            continue

        result.append({
            "code": code,
            "name": name,
            "market": market,
        })

    return result


def get_stock_universe():
    """KOSPI와 KOSDAQ 일반주식 목록 통합"""

    today = today_korea()

    # 휴장일에는 직전 영업일 목록을 사용
    for offset in range(10):
        trading_date = (
            today - __import__("datetime").timedelta(days=offset)
        ).strftime("%Y%m%d")

        try:
            all_stocks = []

            for market in MARKETS:
                all_stocks.extend(
                    get_market_tickers(market, trading_date)
                )

            if all_stocks:
                unique = {
                    item["code"]: item
                    for item in all_stocks
                }

                result = sorted(
                    unique.values(),
                    key=lambda item: (
                        item["market"],
                        item["code"],
                    ),
                )

                print(
                    f"[종목 목록] 기준일 {trading_date} "
                    f"/ 총 {len(result)}개",
                    flush=True,
                )

                return result

        except Exception as error:
            print(
                f"[종목 목록 오류] {trading_date}: {error}",
                flush=True,
            )

        time.sleep(1)

    raise RuntimeError(
        "KOSPI/KOSDAQ 종목 목록을 가져오지 못했습니다."
    )

