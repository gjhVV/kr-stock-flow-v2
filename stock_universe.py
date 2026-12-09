
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import (
    DATA_DIR,
    STOCK_LIST_FILE,
    MARKETS,
    KST,
)


# ==========================================
# 종목 코드 검증
# ==========================================

def normalize_code(value):
    if value is None:
        return None

    code = str(value).strip().upper()

    if re.fullmatch(r"\d+\.0", code):
        code = code[:-2]

    if re.fullmatch(r"\d{1,6}", code):
        code = code.zfill(6)

    if not re.fullmatch(r"\d{6}", code):
        return None

    if code == "000000":
        return None

    return code


# ==========================================
# 종목 정보 정규화
# ==========================================

def normalize_stock(row):
    if not isinstance(row, dict):
        return None

    code = normalize_code(
        row.get("code") or row.get("종목코드")
    )

    name = str(
        row.get("name") or row.get("종목명") or ""
    ).strip()

    market = str(
        row.get("market") or row.get("시장구분") or ""
    ).strip().upper()

    stock_type = str(
        row.get("stock_type") or row.get("종목구분") or ""
    ).strip()

    if not code or not name:
        return None

    if market not in MARKETS:
        return None

    # 명시적으로 일반주식으로 확인된 종목만 허용
    allowed_types = {
        "COMMON",
        "일반주식",
        "주권",
    }

    if stock_type not in allowed_types:
        return None

    return {
        "code": code,
        "name": name,
        "market": market,
        "stock_type": "COMMON",
    }


# ==========================================
# 종목 목록 중복 제거
# ==========================================

def deduplicate_stocks(rows):
    stocks = {}
    
    for row in rows:
        stock = normalize_stock(row)

        if stock is None:
            continue

        key = stock["code"]

        if key not in stocks:
            stocks[key] = stock

    return sorted(
        stocks.values(),
        key=lambda item: (
            item["market"],
            item["code"],
        ),
    )


# ==========================================
# 시장별 종목 수
# ==========================================

def market_summary(stocks):
    return {
        market: sum(
            1 for stock in stocks
            if stock["market"] == market
        )
        for market in MARKETS
    }


# ==========================================
# 종목 목록 저장
# ==========================================

def save_stock_universe(stocks):
    stocks = deduplicate_stocks(stocks)

    if not stocks:
        raise ValueError(
            "유효한 일반주식 목록이 없습니다. 저장을 중단합니다."
        )

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    payload = {
        "updated_at": datetime.now(KST).isoformat(),
        "total_count": len(stocks),
        "markets": market_summary(stocks),
        "stocks": stocks,
    }

    temp_file = STOCK_LIST_FILE.with_suffix(".tmp")

    temp_file.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    temp_file.replace(STOCK_LIST_FILE)

    return payload


# ==========================================
# 종목 목록 불러오기
# ==========================================

def load_stock_universe():
    if not STOCK_LIST_FILE.exists():
        return []

    with STOCK_LIST_FILE.open(
        "r",
        encoding="utf-8",
    ) as file:
        payload = json.load(file)

    if not isinstance(payload, dict):
        raise ValueError("종목 목록 JSON 형식 오류")

    rows = payload.get("stocks", [])

    if not isinstance(rows, list):
        raise ValueError("종목 목록 배열이 없습니다.")

    stocks = deduplicate_stocks(rows)

    if not stocks:
        raise ValueError("유효한 종목이 없습니다.")

    return stocks


# ==========================================
# 시장별 종목 가져오기
# ==========================================

def get_market_stocks(stocks, market):
    market = market.upper()

    if market not in MARKETS:
        raise ValueError(
            f"지원하지 않는 시장: {market}"
        )

    return [
        stock for stock in stocks
        if stock["market"] == market
    ]


# ==========================================
# 실행 테스트
# ==========================================

if __name__ == "__main__":
    print("국내 일반주식 종목 목록 관리 모듈")

    print("지원 시장:")
    for code, name in MARKETS.items():
        print(f"- {code}: {name}")

    print()
    print("현재 저장된 종목 목록 확인")

    try:
        stocks = load_stock_universe()

        print(f"전체 종목: {len(stocks)}")

        for market, count in market_summary(stocks).items():
            print(f"{market}: {count}")

    except FileNotFoundError:
        print("아직 종목 목록이 생성되지 않았습니다.")

    except Exception as error:
        print(f"종목 목록 확인 오류: {error}")
