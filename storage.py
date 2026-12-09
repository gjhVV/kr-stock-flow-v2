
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


def ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path, default=None):

    path = Path(path)

    if not path.exists():
        return default

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(
            f"JSON 읽기 실패: {path}: {error}"
        ) from error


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


def save_ranking(rows):

    from utils import now_korea

    if not isinstance(rows, list):
        raise ValueError("수급 데이터 형식 오류")

    payload = {
        "updated_at": now_korea().isoformat(timespec="seconds"),
        "total_count": len(rows),
        "rows": rows,
    }

    save_json(RANKING_FILE, payload)
    return payload


def load_ranking():

    default = {
        "updated_at": None,
        "total_count": 0,
        "rows": [],
    }

    payload = load_json(RANKING_FILE, default)

    if not isinstance(payload, dict):
        raise ValueError("ranking.json 형식 오류")

    rows = payload.get("rows")

    if rows is None:
        rows = payload.get("stocks", [])

    if not isinstance(rows, list):
        raise ValueError("수급 데이터 배열 오류")

    payload["rows"] = rows
    payload["total_count"] = len(rows)

    return payload


def save_prices(data):

    if not isinstance(data, dict):
        raise ValueError("주가 데이터 형식 오류")

    stocks = data.get("stocks")

    if isinstance(stocks, list):
        stocks = {
            item["code"]: item
            for item in stocks
            if isinstance(item, dict) and item.get("code")
        }

    if not isinstance(stocks, dict):
        raise ValueError("주가 종목 데이터 형식 오류")

    data["stocks"] = stocks

    save_json(PRICE_HISTORY_FILE, data)

    return data


def load_prices():

    default = {
        "updated_at": None,
        "total_count": 0,
        "success_count": 0,
        "failed_count": 0,
        "failed": [],
        "stocks": {},
    }

    payload = load_json(PRICE_HISTORY_FILE, default)

    if not isinstance(payload, dict):
        raise ValueError("price_history.json 형식 오류")

    stocks = payload.get("stocks", {})

    if isinstance(stocks, list):
        stocks = {
            item["code"]: item
            for item in stocks
            if isinstance(item, dict) and item.get("code")
        }

    if not isinstance(stocks, dict):
        raise ValueError("주가 종목 데이터 형식 오류")

    payload["stocks"] = stocks

    return payload


def load_stock_list():

    default = {
        "updated_at": None,
        "total_count": 0,
        "markets": {},
        "stocks": [],
    }

    return load_json(STOCK_LIST_FILE, default)


def initialize_storage():

    ensure_data_dir()

    return {
        "ranking": load_ranking(),
        "prices": load_prices(),
        "universe": load_stock_list(),
    }
