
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
# 기본 디렉터리
# ==========================================

def ensure_data_dir():
    """데이터 디렉터리 생성"""

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


# ==========================================
# JSON 읽기
# ==========================================

def load_json(path, default=None):
    """JSON 파일 읽기"""

    path = Path(path)

    if not path.exists():
        return default

    try:

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:

            return json.load(file)

    except (json.JSONDecodeError, OSError) as error:

        raise RuntimeError(
            f"JSON 읽기 실패: {path}: {error}"
        ) from error


# ==========================================
# JSON 저장
# ==========================================

def save_json(path, data):
    """JSON 원자적 저장"""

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
            os.fsync(file.fileno())

        os.replace(
            temp_path,
            path,
        )

    except Exception:

        if temp_path and temp_path.exists():
            temp_path.unlink()

        raise


# ==========================================
# 기본 데이터 구조
# ==========================================

def default_ranking():

    return {
        "updated_at": None,
        "total_count": 0,
        "api_success_count": 0,
        "data_success_count": 0,
        "empty_count": 0,
        "failed_count": 0,
        "failed": [],
        "rows": [],
    }


def default_prices():

    return {
        "updated_at": None,
        "total_count": 0,
        "success_count": 0,
        "failed_count": 0,
        "failed": [],
        "stocks": {},
    }


def default_stock_list():

    return {
        "updated_at": None,
        "total_count": 0,
        "markets": {},
        "stocks": [],
    }


# ==========================================
# 수급 데이터 저장
# ==========================================

def save_ranking(rows, metadata=None):
    """투자자 수급 데이터 저장"""

    from utils import now_korea

    if not isinstance(rows, list):
        raise ValueError(
            "수급 데이터 형식 오류"
        )

    payload = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": len(rows),
        "api_success_count": 0,
        "data_success_count": 0,
        "empty_count": 0,
        "failed_count": 0,
        "failed": [],
        "rows": rows,
    }

    if metadata is not None:

        if not isinstance(metadata, dict):
            raise ValueError(
                "수급 메타데이터 형식 오류"
            )

        # 실제 데이터와 충돌하는 rows는 덮어쓰지 않는다.
        metadata = {
            key: value
            for key, value in metadata.items()
            if key != "rows"
        }

        payload.update(metadata)

    save_json(
        RANKING_FILE,
        payload,
    )

    return payload


# ==========================================
# 수급 데이터 로딩
# ==========================================

def load_ranking():
    """투자자 수급 데이터 로딩"""

    payload = load_json(
        RANKING_FILE,
        default_ranking(),
    )

    if not isinstance(payload, dict):
        raise ValueError(
            "ranking.json 형식 오류"
        )

    # 과거 버전 stocks 형식 호환
    if "rows" not in payload:

        old_rows = payload.get("stocks", [])

        if isinstance(old_rows, list):
            payload["rows"] = old_rows
        else:
            payload["rows"] = []

    if not isinstance(payload["rows"], list):
        raise ValueError(
            "ranking.json rows 형식 오류"
        )

    return payload


# ==========================================
# 주가 데이터 저장
# ==========================================

def save_prices(data):
    """주가 데이터 저장"""

    if not isinstance(data, dict):
        raise ValueError(
            "주가 데이터 형식 오류"
        )

    stocks = data.get("stocks")

    if not isinstance(stocks, dict):
        raise ValueError(
            "주가 stocks 형식 오류"
        )

    save_json(
        PRICE_HISTORY_FILE,
        data,
    )

    return data


# ==========================================
# 주가 데이터 로딩
# ==========================================

def load_prices():
    """주가 데이터 로딩"""

    payload = load_json(
        PRICE_HISTORY_FILE,
        default_prices(),
    )

    if not isinstance(payload, dict):
        raise ValueError(
            "price_history.json 형식 오류"
        )

    stocks = payload.get("stocks", {})

    # 과거 버전 리스트 형식 호환
    if isinstance(stocks, list):

        stocks = {
            item["code"]: item
            for item in stocks
            if isinstance(item, dict)
            and item.get("code")
        }

        payload["stocks"] = stocks

    if not isinstance(stocks, dict):
        raise ValueError(
            "price_history.json stocks 형식 오류"
        )

    return payload


# ==========================================
# 종목 목록 로딩
# ==========================================

def load_stock_list():
    """종목 목록 로딩"""

    payload = load_json(
        STOCK_LIST_FILE,
        default_stock_list(),
    )

    if not isinstance(payload, dict):
        raise ValueError(
            "stock_list.json 형식 오류"
        )

    stocks = payload.get("stocks", [])

    if not isinstance(stocks, list):
        raise ValueError(
            "stock_list.json stocks 형식 오류"
        )

    return payload


# ==========================================
# 전체 데이터 초기화
# ==========================================

def initialize_storage():
    """데이터 디렉터리 및 전체 데이터 확인"""

    ensure_data_dir()

    return {
        "ranking": load_ranking(),
        "prices": load_prices(),
        "universe": load_stock_list(),
    }


# ==========================================
# 데이터 저장 상태 확인
# ==========================================

def storage_status():
    """데이터 파일 존재 여부와 크기 확인"""

    ensure_data_dir()

    files = {
        "ranking": RANKING_FILE,
        "prices": PRICE_HISTORY_FILE,
        "universe": STOCK_LIST_FILE,
    }

    status = {}

    for name, path in files.items():

        path = Path(path)

        status[name] = {
            "exists": path.exists(),
            "size": (
                path.stat().st_size
                if path.exists()
                else 0
            ),
        }

    return status


# ==========================================
# 직접 실행 테스트
# ==========================================

if __name__ == "__main__":

    import logging

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    try:

        data = initialize_storage()

        print("\n========== 저장소 확인 ==========")

        print(
            "수급 데이터:",
            len(data["ranking"]["rows"]),
            "행",
        )

        print(
            "주가 데이터:",
            len(data["prices"]["stocks"]),
            "종목",
        )

        print(
            "종목 목록:",
            len(data["universe"]["stocks"]),
            "종목",
        )

        print("\n파일 상태")

        for name, info in storage_status().items():

            print(
                name,
                "존재:", info["exists"],
                "크기:", info["size"],
            )

        print("\n저장소 확인 완료")

    except Exception:

        logging.exception(
            "저장소 확인 실패"
        )

        raise
