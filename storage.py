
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
    DATA_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================
# JSON 읽기
# ==========================================

def load_json(path, default=None):

    path = Path(path)

    if not path.exists():
        return default

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(
            f"JSON 파일 읽기 실패: {path}: {error}"
        ) from error


# ==========================================
# JSON 안전 저장
# ==========================================

def save_json(path, data):

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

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

        os.replace(temp_path, path)

    except Exception:

        if temp_path and temp_path.exists():
            temp_path.unlink()

        raise


# ==========================================
# 투자자 수급 데이터
# ==========================================

def save_ranking(rows):

    from utils import now_korea

    payload = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": len(rows),
        "stocks": rows,
    }

    save_json(RANKING_FILE, payload)

    return payload


def load_ranking():

    return load_json(
        RANKING_FILE,
        {
            "updated_at": None,
            "total_count": 0,
            "stocks": [],
        },
    )


# ==========================================
# 주가 데이터
# ==========================================

def save_prices(data):

    if not isinstance(data, dict):
        raise ValueError("주가 데이터 형식이 올바르지 않습니다.")

    save_json(PRICE_HISTORY_FILE, data)

    return data


def load_prices():

    return load_json(
        PRICE_HISTORY_FILE,
        {
            "updated_at": None,
            "total_count": 0,
            "success_count": 0,
            "failed_count": 0,
            "stocks": [],
        },
    )


# ==========================================
# 종목 목록
# ==========================================

def load_stock_list():

    return load_json(
        STOCK_LIST_FILE,
        {
            "updated_at": None,
            "total_count": 0,
            "markets": {},
            "stocks": [],
        },
    )


# ==========================================
# 데이터 초기화
# ==========================================

def initialize_storage():

    ensure_data_dir()

    return {
        "ranking": load_ranking(),
        "prices": load_prices(),
        "universe": load_stock_list(),
    }
