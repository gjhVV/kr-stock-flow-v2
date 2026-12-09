
import json
import logging

from naver_client import (
    get_stock_integration,
    get_stock_prices,
)


logging.basicConfig(level=logging.INFO)

TEST_CODE = "005930"


def main():
    print("=== 네이버 API 연결 검사 ===")

    print("\n[1] 투자자 API")

    investor = get_stock_integration(TEST_CODE)

    print("응답 최상위 키:")
    print(list(investor.keys()))

    trend = investor.get("dealTrendInfos", [])

    print("dealTrendInfos 개수:", len(trend))

    if trend:
        print("투자자 데이터 샘플:")
        print(json.dumps(
            trend[0],
            ensure_ascii=False,
            indent=2,
        ))

    print("\n[2] 주가 API")

    prices = get_stock_prices(TEST_CODE)

    print("주가 데이터 개수:", len(prices))

    if prices:
        print("최근 주가 샘플:")
        print(json.dumps(
            prices[0],
            ensure_ascii=False,
            indent=2,
        ))

    print("\n=== 검사 완료 ===")


if __name__ == "__main__":
    main()

