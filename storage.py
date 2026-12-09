
import json
import os
import tempfile

from pathlib import Path

from config import DATA_DIR


def ensure_data_dir():
    """데이터 디렉터리 생성"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path, default=None):
    """JSON 파일 읽기"""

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


def save_json(path, data):
    """JSON 파일 안전 저장"""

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


def save_ranking(data):
    """랭킹 데이터 저장"""

    from config import RANKING_FILE

    save_json(RANKING_FILE, data)


def save_prices(data):
    """주가 데이터 저장"""

    from config import PRICE_FILE

    save_json(PRICE_FILE, data)


def load_ranking():
    """랭킹 데이터 불러오기"""

    from config import RANKING_FILE

    return load_json(RANKING_FILE, [])


def load_prices():
    """주가 데이터 불러오기"""

    from config import PRICE_FILE

    return load_json(PRICE_FILE, {
        "updated_at": None,
        "stocks": [],
    })

