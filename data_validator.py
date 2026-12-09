
import json

from pathlib import Path

from config import RANKING_FILE, PRICE_FILE


INVESTORS = {"외국인", "기관", "개인"}
MARKETS = {"KOSPI", "KOSDAQ"}


def load_json(path):
    with Path(path).open(
        "r",
        encoding="utf-8"
    ) as file:
        return json.load(file)


def validate_code(code):
    return (
        isinstance(code, str)
        and len(code) == 6
        and code.isdigit()
        and code != "000000"
    )


def validate_ranking():
    if not RANKING_FILE.exists():
        raise FileNotFoundError(RANKING_FILE)

    data = load_json(RANKING_FILE)

    if not isinstance(data, list):
        raise ValueError("ranking.json은 배열이어야 합니다.")

    seen = set()

    for index, row in enumerate(data):
        if not isinstance(row, dict):
            raise ValueError(f"랭킹 {index}: 객체 형식 오류")

        required = {
            "code",
            "name",
            "market",
            "investor",
            "net_quantity",
            "net_amount",
        }

        missing = required - row.keys()

        if missing:
            raise ValueError(
                f"랭킹 {index}: 필드 누락 {missing}"
            )

        if not validate_code(row["code"]):
            raise ValueError(
                f"랭킹 {index}: 종목 코드 오류"
            )

        if not row["name"]:
            raise ValueError(
                f"랭킹 {index}: 종목명 누락"
            )

        if row["market"] not in MARKETS:
            raise ValueError(
                f"랭킹 {index}: 시장 구분 오류"
            )

        if row["investor"] not in INVESTORS:
            raise ValueError(
                f"랭킹 {index}: 투자자 구분 오류"
            )

        key = (
            row["code"],
            row["market"],
            row["investor"],
        )

        if key in seen:
            raise ValueError(
                f"중복 랭킹 데이터: {key}"
            )

        seen.add(key)

    return len(data)


def validate_prices():
    if not PRICE_FILE.exists():
        raise FileNotFoundError(PRICE_FILE)

    data = load_json(PRICE_FILE)

    if not isinstance(data, dict):
        raise ValueError("realtime_prices.json 형식 오류")

    if not isinstance(data.get("stocks"), list):
        raise ValueError("stocks 배열이 없습니다.")

    seen = set()

    for index, row in enumerate(data["stocks"]):
        code = row.get("code")

        if not validate_code(code):
            raise ValueError(
                f"주가 {index}: 종목 코드 오류"
            )

        if code in seen:
            raise ValueError(
                f"중복 주가 종목: {code}"
            )

        seen.add(code)

        price = row.get("price")

        if not isinstance(price, (int, float)):
            raise ValueError(
                f"주가 {index}: 가격 형식 오류"
            )

        if price <= 0:
            raise ValueError(
                f"주가 {index}: 가격 오류"
            )

    return len(seen)


def main():
    ranking_count = validate_ranking()
    price_count = validate_prices()

    print("데이터 검증 성공")
    print(f"랭킹 데이터: {ranking_count}개")
    print(f"주가 데이터: {price_count}개")


if __name__ == "__main__":
    main()
