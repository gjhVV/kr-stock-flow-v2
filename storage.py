
import json
import os
import tempfile

from pathlib import Path

from config import (
    DATA_DIR,
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    STOCK_LIST_FILE,
)


# ==========================================
# 데이터 디렉터리
# ==========================================

def ensure_data_dir():

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


# ==========================================
# JSON 읽기
# ==========================================

def load_json(path, default=None):

    path = Path(path)

    if not path.exists():
        return default

    try:

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:

            return json.load(file)

    except (
        json.JSONDecodeError,
        OSError,
    ) as error:

        raise RuntimeError(
            f"JSON 읽기 실패: {path}: {error}"
        ) from error


# ==========================================
# JSON 안전 저장
# ==========================================

def save_json(path, data):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temp_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            suffix=".tmp",
            delete=False,
        ) as file:

            temp_path = Path(file.name)

            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )

            file.flush()

            os.fsync(
                file.fileno()
            )

        os.replace(
            temp_path,
            path,
        )

    except Exception:

        if temp_path is not None:

            try:

                temp_path.unlink(
                    missing_ok=True
                )

            except OSError:
                pass

        raise


# ==========================================
# 투자자 수급 데이터
# ==========================================

def save_ranking(rows):

    from utils import now_korea

    if not isinstance(rows, list):

        raise ValueError(
            "투자자 수급 데이터는 리스트여야 합니다."
        )

    for row in rows:

        if not isinstance(row, dict):

            raise ValueError(
                "잘못된 투자자 데이터 행"
            )

        required = [
            "code",
            "name",
            "market",
            "investor",
            "net_quantity",
            "net_amount",
            "date",
        ]

        missing = [
            key
            for key in required
            if key not in row
        ]

        if missing:

            raise ValueError(
                f"투자자 데이터 필드 누락: {missing}"
            )

    payload = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": len(rows),
        "rows": rows,
    }

    save_json(
        RANKING_FILE,
        payload,
    )

    return payload


def load_ranking():

    payload = load_json(
        RANKING_FILE,
        {
            "updated_at": None,
            "total_count": 0,
            "rows": [],
        },
    )

    if not isinstance(payload, dict):

        raise ValueError(
            "ranking.json 형식 오류"
        )

    # 구버전 stocks 구조 호환
    if "rows" not in payload:

        payload["rows"] = payload.get(
            "stocks",
            [],
        )

    if not isinstance(payload["rows"], list):

        raise ValueError(
            "ranking.json rows 형식 오류"
        )

    payload["total_count"] = len(
        payload["rows"]
    )

    return payload


# ==========================================
# 주가 데이터
# ==========================================

def save_prices(data):

    if not isinstance(data, dict):

        raise ValueError(
            "주가 데이터 형식 오류"
        )

    stocks = data.get("stocks")

    if not isinstance(stocks, list):

        raise ValueError(
            "주가 stocks 배열이 없습니다."
        )

    for stock in stocks:

        if not isinstance(stock, dict):

            raise ValueError(
                "잘못된 주가 데이터"
            )

        if not stock.get("code"):

            raise ValueError(
                "주가 종목 코드 누락"
            )

        history = stock.get(
            "price_history"
        )

        if not isinstance(history, list):

            raise ValueError(
                "주가 이력 형식 오류"
            )

    save_json(
        PRICE_HISTORY_FILE,
        data,
    )

    return data


def load_prices():

    payload = load_json(
        PRICE_HISTORY_FILE,
        {
            "updated_at": None,
            "total_count": 0,
            "success_count": 0,
            "preserved_count": 0,
            "failed_count": 0,
            "failed": [],
            "stocks": [],
        },
    )

    if not isinstance(payload, dict):

        raise ValueError(
            "price_history.json 형식 오류"
        )

    if not isinstance(
        payload.get("stocks", []),
        list,
    ):

        raise ValueError(
            "주가 stocks 배열 오류"
        )

    return payload


# ==========================================
# 종목 목록
# ==========================================

def load_stock_list():

    payload = load_json(
        STOCK_LIST_FILE,
        {
            "updated_at": None,
            "total_count": 0,
            "markets": {},
            "stocks": [],
        },
    )

    if not isinstance(payload, dict):

        raise ValueError(
            "stock_list.json 형식 오류"
        )

    if not isinstance(
        payload.get("stocks", []),
        list,
    ):

        raise ValueError(
            "종목 목록 배열 오류"
        )

    return payload


# ==========================================
# 전체 저장소 초기화
# ==========================================

def initialize_storage():

    ensure_data_dir()

    return {
        "ranking": load_ranking(),
        "prices": load_prices(),
        "universe": load_stock_list(),
    }


# ==========================================
# 저장소 상태 확인
# ==========================================

def storage_status():

    ensure_data_dir()

    files = {
        "ranking": RANKING_FILE,
        "prices": PRICE_HISTORY_FILE,
        "universe": STOCK_LIST_FILE,
    }

    result = {}

    for name, path in files.items():

        result[name] = {
            "exists": path.exists(),
            "size": (
                path.stat().st_size
                if path.exists()
                else 0
            ),
        }

    return result


# ==========================================
# 직접 실행
# ==========================================

if __name__ == "__main__":

    print("저장소 상태 확인")

    initialize_storage()

    for name, status in storage_status().items():

        print(
            f"{name}: "
            f"존재={status['exists']} "
            f"크기={status['size']:,} bytes"
        )

    print("저장소 확인 완료")
