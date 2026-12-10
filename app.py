import html
import json
import math
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import streamlit as st
import streamlit.components.v1 as components

from config import (
    APP_ICON,
    INVESTORS,
    MARKETS,
    PRICE_HISTORY_FILE,
    RANKING_FILE,
)
from kis_realtime import (
    fetch_quotes_batch,
    has_kis_credentials,
    is_krx_market_open,
)

# ==========================================
# 장중 실시간 현재가 경량 응답 엔드포인트
# ==========================================
if st.query_params.get("rt_quotes") == "1":
    raw_codes = str(st.query_params.get("codes", ""))
    code_list = [c.strip() for c in raw_codes.split(",") if c.strip()][:10]
    quotes_payload = (
        fetch_quotes_batch(code_list, delay_sec=0.07)
        if (code_list and has_kis_credentials() and is_krx_market_open())
        else {}
    )
    st.markdown(
        f'<script id="rt-quote-payload" type="application/json">{json.dumps(quotes_payload, ensure_ascii=False)}</script>',
        unsafe_allow_html=True,
    )
    st.stop()


st.set_page_config(
    page_title="투자자별 순매수 랭킹 | HTS",
    page_icon=APP_ICON or "📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


st.markdown(
    """
<style>
:root, html, body {
    color-scheme: light !important;
}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], section.main {
    background-color: #f3f6fa !important;
    color: #1e293b !important;
}
.block-container {
    max-width: 1680px;
    padding: 0.75rem 0.85rem 2.5rem;
}
header[data-testid="stHeader"] {
    background: transparent !important;
}

/* 입력창·셀렉트·드롭다운 흰색 강제 */
div[data-testid="stTextInput"] > div,
div[data-testid="stTextInput"] input {
    background-color: #ffffff !important;
    color: #0f172a !important;
    border-color: #dce3ec !important;
    border-radius: 8px !important;
    min-height: 40px !important;
    -webkit-text-fill-color: #0f172a !important;
}
div[data-testid="stTextInput"] input::placeholder {
    color: #94a3b8 !important;
    -webkit-text-fill-color: #94a3b8 !important;
}

div[data-baseweb="select"],
div[data-baseweb="select"] > div,
div[data-baseweb="select"] > div > div {
    background-color: #ffffff !important;
    color: #0f172a !important;
    border-color: #dce3ec !important;
    border-radius: 8px !important;
    min-height: 40px !important;
}
div[data-baseweb="select"] span,
div[data-baseweb="select"] div,
div[data-baseweb="select"] svg {
    color: #0f172a !important;
    fill: #0f172a !important;
}
div[data-baseweb="popover"],
div[data-baseweb="popover"] > div,
ul[data-baseweb="menu"],
ul[data-baseweb="menu"] li {
    background-color: #ffffff !important;
    color: #0f172a !important;
}
ul[data-baseweb="menu"] li:hover {
    background-color: #edf4ff !important;
    color: #1769e0 !important;
}

/* 라디오 밝은 스타일 고정 */
div[data-testid="stRadio"] > div[role="radiogroup"] {
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 12px !important;
}
div[data-baseweb="radio"] > div:first-child {
    background-color: #ffffff !important;
    border: 1.5px solid #cbd5e1 !important;
}
div[data-baseweb="radio"] input:checked + div {
    background-color: #ffffff !important;
    border-color: #1769e0 !important;
}

/* 일반 버튼 흰색 계열 고정 및 선택(primary) 강조 */
.stButton > button {
    background-color: #ffffff !important;
    color: #1e293b !important;
    border: 1px solid #dce3ec !important;
    min-height: 38px !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
    font-size: 13px !important;
    padding: 4px 8px !important;
    width: 100% !important;
}
.stButton > button:hover {
    background-color: #edf4ff !important;
    color: #1769e0 !important;
    border-color: #1769e0 !important;
}
.stButton > button[kind="primary"] {
    background-color: #edf4ff !important;
    color: #1769e0 !important;
    border: 1.5px solid #1769e0 !important;
}

/* 좁은 화면에서도 가로 버튼 줄바꿈 방지 */
@media (max-width: 600px) {
    div[data-testid="stHorizontalBlock"] {
        flex-wrap: nowrap !important;
        gap: 5px !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
        flex: 1 1 0% !important;
        min-width: 0 !important;
    }
    .stButton > button {
        min-height: 34px !important;
        height: 34px !important;
        font-size: 11px !important;
        padding: 0 3px !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    }
    div[data-testid="stTextInput"] input,
    div[data-baseweb="select"] > div {
        min-height: 36px !important;
        font-size: 12px !important;
    }
}

div[data-testid="stRadio"] label,
div[data-testid="stRadio"] label p {
    color: #1e293b !important;
    font-weight: 700 !important;
    white-space: nowrap !important;
}

.section-label {
    font-size: 12px;
    font-weight: 700;
    color: #64748b;
    margin: 7px 0 4px;
}

.hts-top-header {
    background: #ffffff;
    border: 1px solid #e5eaf0;
    border-radius: 10px;
    padding: 12px 16px;
    margin-bottom: 8px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
}
.hts-top-title {
    font-size: 19px;
    font-weight: 800;
    color: #1e293b;
    letter-spacing: -0.5px;
}
.hts-top-sub {
    font-size: 11px;
    color: #64748b;
    margin-top: 2px;
}
.hts-top-meta {
    font-size: 11px;
    color: #475569;
}
</style>
""",
    unsafe_allow_html=True,
)


def to_number(value):
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        num = float(str(value).replace(",", "").strip())
        return num if math.isfinite(num) else None
    except (ValueError, TypeError, OverflowError):
        return None


def fmt_price_won(value):
    num = to_number(value)
    if num is None or num <= 0:
        return "-"
    return f"{round(num):,}원"


def fmt_compact_money(value):
    num = to_number(value)
    if num is None:
        return "-"
    sign = "-" if num < 0 else ""
    abs_val = abs(num)

    if abs_val >= 100_000_000:
        eok = abs_val / 100_000_000
        return f"{sign}{eok:,.0f}억" if eok >= 100 else f"{sign}{eok:,.1f}억"
    if abs_val >= 10_000:
        man = abs_val / 10_000
        return f"{sign}{man:,.0f}만"
    return f"{sign}{round(abs_val):,}원"


def fmt_compact_qty(value):
    num = to_number(value)
    if num is None:
        return "-"
    sign = "-" if num < 0 else ""
    abs_val = abs(num)

    if abs_val >= 1_000_000:
        return f"{sign}{abs_val / 10_000:,.1f}만주"
    return f"{sign}{round(abs_val):,}주"


def fmt_rate(value):
    num = to_number(value)
    if num is None:
        return "-"
    sign = "+" if num > 0 else ("-" if num < 0 else "")
    return f"{sign}{abs(num):.2f}%"


def fmt_signed_won(value):
    num = to_number(value)
    if num is None:
        return "-"
    if num > 0:
        return f"▲ +{round(num):,}원"
    if num < 0:
        return f"▼ -{abs(round(num)):,}원"
    return "― 0원"


def fmt_kst(value):
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.strftime("%m-%d %H:%M")
    except ValueError:
        return str(value)


def normalize_code(value):
    if value is None:
        return None
    code = str(value).strip().upper()
    if code.endswith(".0") and code[:-2].isdigit():
        code = code[:-2]
    if code.isdigit() and 1 <= len(code) <= 6:
        code = code.zfill(6)
    if len(code) == 6 and code != "000000" and code.isalnum():
        return code
    return None


@st.cache_data(ttl=60, show_spinner=False)
def read_json_cached(path_str: str, mtime_ns: int):
    path = Path(path_str)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def load_json_file(path: Path):
    path = Path(path)
    if not path.exists():
        return None
    try:
        return read_json_cached(str(path), path.stat().st_mtime_ns)
    except OSError:
        return None


def normalize_history(history):
    if not isinstance(history, list):
        return []
    by_date = {}
    for item in history:
        if not isinstance(item, dict):
            continue
        date_str = str(item.get("date") or item.get("localTradedAt") or "")[:10]
        close = to_number(item.get("close") if item.get("close") is not None else item.get("closePrice"))
        if date_str and close is not None and close > 0:
            by_date[date_str] = {"date": date_str, "close": close}
    return [by_date[d] for d in sorted(by_date)][-23:]


def calc_streak_from_rows(rows_for_investor):
    if not rows_for_investor:
        return 0

    explicit_streaks = []
    for r in rows_for_investor:
        for k in ("streak", "buy_streak", "consecutive_buy_days"):
            v = to_number(r.get(k))
            if v is not None and v >= 0:
                explicit_streaks.append(int(v))
    if explicit_streaks:
        return max(explicit_streaks)

    sorted_rows = sorted(
        [r for r in rows_for_investor if r.get("date")],
        key=lambda r: str(r.get("date")),
    )
    if not sorted_rows:
        latest_qty = to_number(rows_for_investor[-1].get("net_quantity"))
        return 1 if (latest_qty is not None and latest_qty > 0) else 0

    streak = 0
    for r in reversed(sorted_rows):
        qty = to_number(r.get("net_quantity"))
        amt = to_number(r.get("net_amount"))
        val = qty if qty is not None else amt
        if val is not None and val > 0:
            streak += 1
        else:
            break
    return streak


def build_mini_svg(history):
    if not history or len(history) < 2:
        return '<div class="chart-empty">차트 없음</div>'

    values = [float(item["close"]) for item in history]
    first = values[0]
    last = values[-1]
    vmin = min(values)
    vmax = max(values)
    vrange = (vmax - vmin) or 1.0

    width = 120.0
    height = 38.0
    pad = 3.0
    n = len(values)

    pts = []
    for idx, val in enumerate(values):
        x = pad + idx * (width - pad * 2) / (n - 1)
        y = height - pad - ((val - vmin) / vrange) * (height - pad * 2)
        pts.append(f"{x:.2f},{y:.2f}")

    color = "#e53935" if last >= first else "#2563eb"
    d_start = html.escape(history[0]["date"][5:])
    d_end = html.escape(history[-1]["date"][5:])

    return (
        f'<svg class="mini-chart" viewBox="0 0 {int(width)} {int(height)}" role="img" aria-label="최근 주가 차트">'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        f'<span class="chart-date">{d_start} ~ {d_end}</span>'
    )


def _expand_ranking_row(row: dict, price_map: dict) -> dict | None:
    if not isinstance(row, dict):
        return None
    code = normalize_code(row.get("code") or row.get("c"))
    investor = str(row.get("investor") or row.get("i") or "").strip()
    if not code or investor not in INVESTORS:
        return None

    date_val = str(row.get("date") or row.get("d") or "")[:10]
    qty_val = to_number(row.get("net_quantity") if "net_quantity" in row else row.get("q"))
    amt_val = to_number(row.get("net_amount") if "net_amount" in row else row.get("a"))

    p_info = price_map.get(code, {})
    market = str(row.get("market") or p_info.get("market") or "").strip().upper()
    name = str(row.get("name") or p_info.get("name") or code).strip()

    return {
        "code": code,
        "name": name,
        "market": market,
        "investor": investor,
        "net_quantity": qty_val,
        "net_amount": amt_val,
        "date": date_val,
        "close": row.get("close"),
        "change": row.get("change"),
        "change_rate": row.get("change_rate"),
        "rank": row.get("rank"),
        "price_history": row.get("price_history"),
    }


@st.cache_data(ttl=60, show_spinner=False)
def load_prepared_stocks(ranking_mtime: int, price_mtime: int, rt_mtime: int):
    ranking_raw = load_json_file(RANKING_FILE)
    if ranking_raw is None:
        return None, None, None

    if isinstance(ranking_raw, list):
        ranking_rows = ranking_raw
        ranking_updated_at = None
    elif isinstance(ranking_raw, dict):
        ranking_rows = (
            ranking_raw.get("rows")
            if isinstance(ranking_raw.get("rows"), list)
            else ranking_raw.get("stocks")
            if isinstance(ranking_raw.get("stocks"), list)
            else []
        )
        ranking_updated_at = ranking_raw.get("updated_at")
    else:
        ranking_rows = []
        ranking_updated_at = None

    price_data = load_json_file(PRICE_HISTORY_FILE)
    price_map = {}
    price_updated_at = None
    if isinstance(price_data, dict):
        price_updated_at = price_data.get("updated_at")
        raw_stocks = price_data.get("stocks")
        if isinstance(raw_stocks, dict):
            for k, v in raw_stocks.items():
                code = normalize_code(v.get("code") if isinstance(v, dict) else k)
                if code and isinstance(v, dict):
                    price_map[code] = v
        elif isinstance(raw_stocks, list):
            for v in raw_stocks:
                if isinstance(v, dict):
                    code = normalize_code(v.get("code"))
                    if code:
                        price_map[code] = v

    rt_path = Path(RANKING_FILE).parent / "realtime_prices.json"
    rt_data = load_json_file(rt_path)
    rt_map = {}
    rt_updated_at = None
    if isinstance(rt_data, dict):
        rt_updated_at = rt_data.get("updated_at")
        items = rt_data.get("stocks")
        if isinstance(items, list):
            for row in items:
                if not isinstance(row, dict):
                    continue
                code = normalize_code(row.get("code"))
                price = to_number(row.get("price"))
                if code and price is not None and price > 0:
                    rt_map[code] = {
                        "price": price,
                        "previous_close": to_number(row.get("previous_close")),
                        "change": to_number(row.get("change")),
                        "change_rate": to_number(row.get("change_rate")),
                    }

    grouped = {}
    for raw_row in ranking_rows:
        row = _expand_ranking_row(raw_row, price_map)
        if not row:
            continue
        investor = row["investor"]
        code = row["code"]
        market = row["market"]
        if not code or market not in MARKETS:
            continue

        key = f"{market}_{code}"
        if key not in grouped:
            p_info = price_map.get(code, {})
            hist = normalize_history(
                row.get("price_history") if row.get("price_history") else p_info.get("price_history")
            )
            latest_p = p_info.get("latest") if isinstance(p_info.get("latest"), dict) else {}

            base_close = (
                to_number(row.get("close"))
                or to_number(latest_p.get("close"))
                or (hist[-1]["close"] if hist else 0.0)
                or 0.0
            )
            base_change = to_number(row.get("change"))
            base_rate = to_number(row.get("change_rate"))

            if base_change is None and len(hist) >= 2:
                base_change = hist[-1]["close"] - hist[-2]["close"]
            if base_rate is None and len(hist) >= 2 and hist[-2]["close"] > 0:
                base_rate = (hist[-1]["close"] - hist[-2]["close"]) / hist[-2]["close"] * 100

            grouped[key] = {
                "code": code,
                "name": row["name"],
                "market": market,
                "close": base_close,
                "change": base_change,
                "change_rate": base_rate,
                "rank": to_number(row.get("rank")) or 999999,
                "price_history": hist,
                "series_by_investor": {inv: [] for inv in INVESTORS},
            }

        item = grouped[key]
        r_rank = to_number(row.get("rank"))
        if r_rank is not None and r_rank > 0:
            item["rank"] = min(item["rank"], r_rank)

        if not item["price_history"]:
            p_info = price_map.get(code, {})
            item["price_history"] = normalize_history(
                row.get("price_history") if row.get("price_history") else p_info.get("price_history")
            )

        item["series_by_investor"][investor].append(row)

    stocks_list = []
    for item in grouped.values():
        code = item["code"]
        rt = rt_map.get(code)
        close_val = item["close"]
        change_val = item["change"]
        rate_val = item["change_rate"]
        price_source = "기존 종가"

        if rt:
            close_val = rt["price"]
            price_source = "수집 현재가"
            if rt["change"] is not None:
                change_val = rt["change"]
            elif rt["previous_close"] is not None:
                change_val = close_val - rt["previous_close"]

            if rt["change_rate"] is not None:
                rate_val = rt["change_rate"]
            elif rt["previous_close"] and rt["previous_close"] > 0:
                rate_val = (close_val - rt["previous_close"]) / rt["previous_close"] * 100

        latest_rows = {}
        streaks = {}
        dates = []

        for inv in INVESTORS:
            inv_rows = sorted(
                item["series_by_investor"][inv],
                key=lambda r: str(r.get("date") or ""),
            )
            streaks[inv] = calc_streak_from_rows(inv_rows)
            if inv_rows:
                latest_rows[inv] = inv_rows[-1]
                d_str = str(inv_rows[-1].get("date") or "")[:10]
                if d_str:
                    dates.append(d_str)

        stocks_list.append(
            {
                "code": item["code"],
                "name": item["name"],
                "market": item["market"],
                "close": close_val,
                "change": change_val,
                "change_rate": rate_val,
                "rank": int(item["rank"]),
                "price_history": item["price_history"],
                "svg_html": build_mini_svg(item["price_history"]),
                "price_source": price_source,
                "latest_rows": latest_rows,
                "streaks": streaks,
                "last_date": max(dates) if dates else "-",
            }
        )

    return stocks_list, ranking_updated_at, (rt_updated_at or price_updated_at)


def is_three_day_net_buying(stock, inv):
    row = stock["latest_rows"].get(inv)
    if not row:
        return False
    qty = to_number(row.get("net_quantity"))
    amt = to_number(row.get("net_amount"))
    val = qty if qty is not None else amt
    return (val is not None and val > 0) and stock["streaks"].get(inv, 0) >= 3


# ==========================================
# 데이터 로딩
# ==========================================

r_path = Path(RANKING_FILE)
p_path = Path(PRICE_HISTORY_FILE)
rt_path = r_path.parent / "realtime_prices.json"

r_mtime = r_path.stat().st_mtime_ns if r_path.exists() else 0
p_mtime = p_path.stat().st_mtime_ns if p_path.exists() else 0
rt_mtime = rt_path.stat().st_mtime_ns if rt_path.exists() else 0

stocks, ranking_updated_at, price_updated_at = load_prepared_stocks(r_mtime, p_mtime, rt_mtime)

market_open = is_krx_market_open()
kis_ready = has_kis_credentials()
rt_mode_active = market_open and kis_ready
rt_status_text = (
    "장중 실시간(상위10→스크롤순차)"
    if rt_mode_active
    else ("장외 종가 기준" if not market_open else "KIS 키 미설정")
)

st.markdown(
    f"""
<div class="hts-top-header">
    <div>
        <div class="hts-top-title">📈 투자자별 순매수 랭킹</div>
        <div class="hts-top-sub">3일 연속 순매수 기준 · 매수자 자유 선택 및 중복 구분 · {html.escape(rt_status_text)}</div>
    </div>
    <div class="hts-top-meta">
        수급 <b>{html.escape(fmt_kst(ranking_updated_at))}</b> &nbsp;|&nbsp;
        주가 <b>{html.escape(fmt_kst(price_updated_at))}</b>
    </div>
</div>
""",
    unsafe_allow_html=True,
)

if stocks is None:
    st.error(f"수급 데이터 파일을 찾을 수 없습니다: {RANKING_FILE}")
    st.stop()

if not stocks:
    st.warning("수집된 투자자 수급 데이터가 없습니다. 먼저 수집 작업을 실행해 주세요.")
    st.stop()

# ==========================================
# 상태 초기화
# ==========================================

if "selected_investors" not in st.session_state:
    st.session_state.selected_investors = list(INVESTORS)
if "match_count" not in st.session_state:
    st.session_state.match_count = 0
if "sort_key" not in st.session_state:
    st.session_state.sort_key = "net_amount"
if "sort_desc" not in st.session_state:
    st.session_state.sort_desc = True


def _select_all_investors():
    st.session_state.selected_investors = list(INVESTORS)
    st.session_state.match_count = 0


def _toggle_investor(inv_name: str):
    cur = list(st.session_state.selected_investors)
    if inv_name in cur:
        cur.remove(inv_name)
    else:
        cur.append(inv_name)
    st.session_state.selected_investors = [i for i in INVESTORS if i in cur]
    st.session_state.match_count = 0


# ==========================================
# 검색 & 새로고침
# ==========================================

s_col1, s_col2 = st.columns([4, 1])
with s_col1:
    search_query = st.text_input(
        "종목 검색",
        placeholder="종목명 또는 종목코드 검색",
        label_visibility="collapsed",
    ).strip().lower()
with s_col2:
    if st.button("↻ 새로고침", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

# ==========================================
# 매수자 선택 (맨 앞 '전체' 박스 + 외국인 · 기관 · 개인)
# ==========================================

st.markdown('<div class="section-label">매수자 선택 (전체 또는 1·2·3개 자유 선택)</div>', unsafe_allow_html=True)
inv_cols = st.columns(1 + len(INVESTORS))
is_all_sel = set(st.session_state.selected_investors) == set(INVESTORS)
with inv_cols[0]:
    if st.button(
        "전체",
        key="inv_btn_all",
        type="primary" if is_all_sel else "secondary",
        use_container_width=True,
    ):
        _select_all_investors()
        st.rerun()

for idx, inv in enumerate(INVESTORS, start=1):
    is_sel = inv in st.session_state.selected_investors
    with inv_cols[idx]:
        if st.button(
            inv,
            key=f"inv_btn_{inv}",
            type="primary" if is_sel else "secondary",
            use_container_width=True,
        ):
            _toggle_investor(inv)
            st.rerun()

st.markdown('<div class="section-label">시장 선택</div>', unsafe_allow_html=True)
market_choice = st.radio(
    "시장",
    ["전체"] + list(MARKETS),
    horizontal=True,
    label_visibility="collapsed",
)

selected_investors = st.session_state.selected_investors
if not selected_investors:
    st.info("매수자를 1개 이상 선택하세요.")
    st.stop()

# ==========================================
# 3일 연속 순매수 필터링 및 한 줄 요약 박스
# ==========================================

base_filtered = [
    s
    for s in stocks
    if (market_choice == "전체" or s["market"] == market_choice)
    and (not search_query or search_query in s["name"].lower() or search_query in s["code"].lower())
]

three_day_qualified = []
for s in base_filtered:
    q_inv = [inv for inv in selected_investors if is_three_day_net_buying(s, inv)]
    if q_inv:
        three_day_qualified.append(
            {
                "stock": s,
                "qualified": q_inv,
                "qual_count": len(q_inv),
                "all_selected_ok": len(q_inv) == len(selected_investors),
            }
        )

double_total = sum(1 for item in three_day_qualified if item["qual_count"] >= 2)
triple_total = sum(1 for item in three_day_qualified if item["qual_count"] == 3)

lbl0 = "전체"
primary_total = len(three_day_qualified)

st.markdown('<div class="section-label">3일 연속 순매수</div>', unsafe_allow_html=True)
c1, c2, c3 = st.columns(3)
with c1:
    if st.button(
        f"{lbl0} {primary_total:,}",
        key="btn_card_0",
        type="primary" if st.session_state.match_count == 0 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 0
        st.rerun()
with c2:
    if st.button(
        f"2개 이상 {double_total:,}",
        key="btn_card_2",
        type="primary" if st.session_state.match_count == 2 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 2
        st.rerun()
with c3:
    if st.button(
        f"3개 모두 {triple_total:,}",
        key="btn_card_3",
        type="primary" if st.session_state.match_count == 3 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 3
        st.rerun()

active_rows = []
for item in three_day_qualified:
    if st.session_state.match_count == 2:
        matched_ok = item["qual_count"] >= 2
    elif st.session_state.match_count == 3:
        matched_ok = item["qual_count"] == 3
    else:
        matched_ok = True

    if not matched_ok:
        continue

    s = item["stock"]
    q_inv = item["qualified"]
    total_qty = 0.0
    total_amt = 0.0
    max_streak = 0

    for inv in q_inv:
        row = s["latest_rows"].get(inv, {})
        total_qty += to_number(row.get("net_quantity")) or 0.0
        total_amt += to_number(row.get("net_amount")) or 0.0
        st_val = s["streaks"].get(inv, 0)
        if st_val > max_streak:
            max_streak = st_val

    active_rows.append(
        {
            "code": s["code"],
            "name": s["name"],
            "market": s["market"],
            "close": float(s["close"]) if s["close"] > 0 else 0.0,
            "change": float(s["change"]) if s["change"] is not None else 0.0,
            "change_rate": float(s["change_rate"]) if s["change_rate"] is not None else 0.0,
            "price_source": s["price_source"],
            "matched": q_inv,
            "matched_count": len(q_inv),
            "net_quantity": float(total_qty),
            "net_amount": float(total_amt),
            "max_streak": int(max_streak),
            "display_rank": int(s["rank"]),
            "last_date": s["last_date"],
            "svg_html": s["svg_html"],
            "streaks": s["streaks"],
        }
    )

# ==========================================
# 정렬 바 (개수 제한 박스 없이 전체 종목 표시)
# ==========================================

sort_options = {
    "net_amount": "순매수 금액순",
    "net_quantity": "순매수 수량순",
    "max_streak": "연속 순매수일순",
    "change_rate": "등락률순",
    "close": "현재가순",
    "name": "종목명순",
    "matched_count": "매수자 수순",
    "last_date": "거래일순",
}
sc1, sc2 = st.columns([3.0, 1.0])
with sc1:
    chosen_sort = st.selectbox(
        "정렬 기준",
        list(sort_options.keys()),
        index=list(sort_options.keys()).index(st.session_state.sort_key),
        format_func=lambda k: sort_options[k],
        label_visibility="collapsed",
    )
    st.session_state.sort_key = chosen_sort
with sc2:
    if st.button("↓ 내림차순" if st.session_state.sort_desc else "↑ 오름차순", use_container_width=True):
        st.session_state.sort_desc = not st.session_state.sort_desc
        st.rerun()

active_rows.sort(
    key=lambda r: (
        str(r.get(st.session_state.sort_key) or "")
        if st.session_state.sort_key in {"name", "market", "last_date"}
        else float(to_number(r.get(st.session_state.sort_key)) or 0.0)
    ),
    reverse=st.session_state.sort_desc,
)

visible_rows = active_rows

st.caption(f"3일 연속 순매수 일치 종목: **{len(active_rows):,}개** 전체 표시 (펼친 큰 화면: 표 · 접은 작은 화면: 카드 자동 전환)")

# ==========================================
# 화면 폭 자동 전환 (펼친 큰 화면: 데스크탑 표 / 접은 작은 화면: 모바일 카드)
# ==========================================

if not visible_rows:
    st.info("3일 연속 순매수 조건에 맞는 종목이 없습니다.")
else:
    table_rows_html = []
    mobile_cards_html = []

    for idx, r in enumerate(visible_rows, start=1):
        code_esc = html.escape(r["code"])
        name_esc = html.escape(r["name"])
        market_esc = html.escape(r["market"])
        date_esc = html.escape(r["last_date"])
        source_esc = html.escape(r["price_source"])
        naver_url = f"https://m.stock.naver.com/domestic/stock/{quote(r['code'])}/total?domesticStockExchange=KRX"

        chg = r["change"]
        chg_cls = "rise" if chg > 0 else ("fall" if chg < 0 else "flat")
        chg_text = html.escape(f"{fmt_signed_won(chg)} ({fmt_rate(r['change_rate'])})")
        rate_text = html.escape(fmt_rate(r["change_rate"]))
        price_text = html.escape(fmt_price_won(r["close"]))
        qty_text = html.escape(fmt_compact_qty(r["net_quantity"]))
        amt_text = html.escape(fmt_compact_money(r["net_amount"]))
        exact_qty_title = html.escape(f"{round(r['net_quantity']):,}주")
        exact_amt_title = html.escape(f"{round(r['net_amount']):,}원")

        badge_items = []
        for inv in r["matched"]:
            st_cnt = r["streaks"].get(inv, 0)
            badge_items.append(f'<span class="badge">{html.escape(f"{inv} {st_cnt}일")}</span>')
        badges_html = "".join(badge_items) if badge_items else "-"

        table_rows_html.append(
            f"""
            <tr
                data-code="{code_esc}"
                data-rank="{idx}"
                data-name="{name_esc}"
                data-market="{market_esc}"
                data-close="{r['close']}"
                data-rate="{r['change_rate']}"
                data-matched="{r['matched_count']}"
                data-qty="{r['net_quantity']}"
                data-amount="{r['net_amount']}"
                data-date="{date_esc}"
            >
                <td class="rank-cell">{idx}</td>
                <td>
                    <a href="{naver_url}" target="_blank" rel="noopener noreferrer" class="stock-link">{name_esc}</a>
                    <span class="stock-code">{code_esc}</span>
                </td>
                <td><span class="badge market-badge">{market_esc}</span></td>
                <td>{r['svg_html']}</td>
                <td>
                    <span class="price js-price">{price_text}</span>
                    <span class="price-change {chg_cls} js-change">{chg_text}</span>
                    <span class="price-source js-price-badge">{source_esc}</span>
                </td>
                <td class="{chg_cls} js-rate" style="font-weight:700;">{rate_text}</td>
                <td style="text-align:left;white-space:normal;">{badges_html}</td>
                <td class="positive" title="{exact_qty_title}">{qty_text}</td>
                <td class="positive" title="{exact_amt_title}">{amt_text}</td>
                <td>{date_esc}</td>
            </tr>
            """
        )

        mobile_cards_html.append(
            f"""
            <article class="stock-card" data-code="{code_esc}">
                <div class="stock-card-top">
                    <div>
                        <div class="stock-card-name">{idx}. {name_esc}</div>
                        <div class="stock-card-code">{code_esc} · {market_esc}</div>
                    </div>
                    <span class="badge js-price-badge">{source_esc}</span>
                </div>
                <div class="stock-card-price js-price">{price_text}</div>
                <div class="stock-card-change {chg_cls} js-change">{chg_text}</div>
                <div class="stock-card-chart">{r['svg_html']}</div>
                <div class="stock-card-info">
                    <div class="info-item"><small>3일연속 매수자</small><strong>{badges_html}</strong></div>
                    <div class="info-item"><small>순매수 수량</small><strong class="positive" title="{exact_qty_title}">{qty_text}</strong></div>
                    <div class="info-item"><small>순매수 금액</small><strong class="positive" title="{exact_amt_title}">{amt_text}</strong></div>
                    <div class="info-item"><small>최근 거래일</small><strong>{date_esc}</strong></div>
                </div>
                <div class="stock-card-bottom">
                    <span>거래일 {date_esc}</span>
                    <a href="{naver_url}" target="_blank" rel="noopener noreferrer">네이버 증권 보기 →</a>
                </div>
            </article>
            """
        )

    is_rt_js = "true" if rt_mode_active else "false"

    hts_html = f"""
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<style>
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{
    margin: 0;
    background: #f3f6fa;
    color: #202b3c;
    font-family: Arial, "Noto Sans KR", sans-serif;
    font-size: 13px;
}}
.table-wrap {{
    display: block;
    background: #ffffff;
    border: 1px solid #e5eaf0;
    border-radius: 10px;
    overflow: auto;
    max-height: 760px;
}}
.mobile-stocks {{
    display: none;
}}

table {{
    width: 100%;
    min-width: 1060px;
    border-collapse: separate;
    border-spacing: 0;
    font-size: 12px;
}}
thead th {{
    position: sticky;
    top: 0;
    z-index: 3;
    padding: 13px 10px;
    background: #f5f7fa;
    color: #5d697c;
    text-align: right;
    white-space: nowrap;
    border-bottom: 1px solid #dfe5ed;
    font-weight: 700;
    cursor: pointer;
    user-select: none;
}}
thead th:first-child, tbody td:first-child,
thead th:nth-child(2), tbody td:nth-child(2),
thead th:nth-child(3), tbody td:nth-child(3),
thead th:nth-child(4), tbody td:nth-child(4) {{
    text-align: center;
}}
thead th:nth-child(7) {{ text-align: left; }}
thead th:hover, thead th.sort-active {{
    background: #eaf1fc;
    color: #1769e0;
}}
.sort-arrow {{
    display: inline-block;
    margin-left: 3px;
    font-size: 11px;
}}
tbody td {{
    padding: 11px 10px;
    border-bottom: 1px solid #edf0f4;
    text-align: right;
    white-space: nowrap;
    background: #ffffff;
    font-variant-numeric: tabular-nums;
}}
tbody tr:hover td {{ background: #f5f9ff; }}
.rank-cell {{
    color: #7a8798;
    font-weight: 700;
}}
.stock-link {{
    text-decoration: none;
    color: #202b3c;
    font-weight: 700;
    font-size: 13px;
}}
.stock-link:hover {{
    color: #1769e0;
    text-decoration: underline;
}}
.stock-code {{
    display: block;
    color: #98a2b3;
    font-size: 10px;
    margin-top: 3px;
}}
.price {{
    font-size: 13px;
    font-weight: 800;
}}
.price-change {{
    display: block;
    margin-top: 3px;
    font-size: 10px;
}}
.price-source {{
    display: block;
    font-size: 9px;
    color: #98a2b3;
    margin-top: 2px;
}}
.price-source.live {{
    color: #1769e0;
    font-weight: 700;
}}
.rise {{ color: #e53935; }}
.fall {{ color: #2563eb; }}
.flat {{ color: #8490a2; }}
.positive {{ color: #e53935; font-weight: 700; }}
.badge {{
    display: inline-block;
    padding: 4px 8px;
    margin: 2px;
    border-radius: 5px;
    background: #edf4ff;
    color: #1769e0;
    font-size: 10px;
    font-weight: 700;
}}
.market-badge {{
    background: #f0f2f5;
    color: #657084;
}}
.mini-chart {{
    width: 112px;
    height: 36px;
    display: block;
    margin: auto;
}}
.chart-empty {{
    color: #b0b8c4;
    font-size: 10px;
    text-align: center;
}}
.chart-date {{
    display: block;
    font-size: 9px;
    color: #a0a9b6;
    margin-top: 2px;
    text-align: center;
}}
.stock-card {{
    background: #ffffff;
    border: 1px solid #e5eaf0;
    border-radius: 10px;
    padding: 14px;
    margin-bottom: 9px;
}}
.stock-card-top {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
}}
.stock-card-name {{
    font-size: 15px;
    font-weight: 800;
}}
.stock-card-code {{
    font-size: 10px;
    color: #8490a2;
    margin-top: 3px;
}}
.stock-card-price {{
    font-size: 21px;
    font-weight: 800;
    margin-top: 10px;
}}
.stock-card-change {{
    font-size: 12px;
    font-weight: 700;
    margin-top: 3px;
}}
.stock-card-chart {{
    margin: 11px 0;
    padding: 8px 0;
    border-top: 1px solid #e5eaf0;
    border-bottom: 1px solid #e5eaf0;
}}
.stock-card-chart .mini-chart {{
    width: 100%;
    height: 44px;
}}
.stock-card-info {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px 10px;
}}
.info-item small {{
    display: block;
    color: #8490a2;
    font-size: 10px;
    margin-bottom: 4px;
}}
.info-item strong {{
    font-size: 12px;
}}
.stock-card-bottom {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-top: 1px solid #e5eaf0;
    margin-top: 11px;
    padding-top: 9px;
    color: #8490a2;
    font-size: 10px;
}}
.stock-card-bottom a {{
    color: #1769e0;
    font-weight: 700;
    text-decoration: none;
}}
</style>
</head>
<body>
<div class="table-wrap" id="desktopWrap">
    <table id="htsTable">
        <thead>
            <tr>
                <th data-col="rank" data-type="num">순위 <span class="sort-arrow">↕</span></th>
                <th data-col="name" data-type="str">종목명 <span class="sort-arrow">↕</span></th>
                <th data-col="market" data-type="str">시장 <span class="sort-arrow">↕</span></th>
                <th data-col="none">최근 1개월</th>
                <th data-col="close" data-type="num">현재가 <span class="sort-arrow">↕</span></th>
                <th data-col="rate" data-type="num">등락률 <span class="sort-arrow">↕</span></th>
                <th data-col="matched" data-type="num">3일연속 매수자 <span class="sort-arrow">↕</span></th>
                <th data-col="qty" data-type="num">순매수 수량 <span class="sort-arrow">↕</span></th>
                <th data-col="amount" data-type="num">순매수 금액 <span class="sort-arrow">↕</span></th>
                <th data-col="date" data-type="str">거래일 <span class="sort-arrow">↕</span></th>
            </tr>
        </thead>
        <tbody id="htsTbody">
            {''.join(table_rows_html)}
        </tbody>
    </table>
</div>
<div class="mobile-stocks" id="mobileWrap">
    {''.join(mobile_cards_html)}
</div>
<script>
(function() {{
    const desktopWrap = document.getElementById("desktopWrap");
    const mobileWrap = document.getElementById("mobileWrap");

    function getViewportWidth() {{
        try {{
            if (window.parent && window.parent.innerWidth) {{
                return window.parent.innerWidth;
            }}
        }} catch (e) {{}}
        return window.innerWidth || document.documentElement.clientWidth || 0;
    }}

    function applyResponsiveLayout() {{
        const w = getViewportWidth();
        const isMobile = w > 0 && w < 600;
        if (desktopWrap) desktopWrap.style.display = isMobile ? "none" : "block";
        if (mobileWrap) mobileWrap.style.display = isMobile ? "block" : "none";
    }}

    applyResponsiveLayout();
    window.addEventListener("resize", applyResponsiveLayout);
    try {{
        if (window.parent) {{
            window.parent.addEventListener("resize", applyResponsiveLayout);
        }}
    }} catch (e) {{}}

    const tbody = document.getElementById("htsTbody");
    if (tbody) {{
        const headers = document.querySelectorAll("#htsTable thead th[data-col]");
        let currentCol = "";
        let currentDir = -1;

        headers.forEach(th => {{
            const col = th.dataset.col;
            if (!col || col === "none") return;

            th.addEventListener("click", () => {{
                if (currentCol === col) {{
                    currentDir *= -1;
                }} else {{
                    currentCol = col;
                    currentDir = -1;
                }}

                const type = th.dataset.type || "num";
                const rows = Array.from(tbody.querySelectorAll("tr"));

                rows.sort((a, b) => {{
                    const av = a.dataset[col] ?? "";
                    const bv = b.dataset[col] ?? "";
                    if (type === "str") {{
                        return av.localeCompare(bv, "ko", {{ numeric: true }}) * currentDir;
                    }}
                    return (Number(av) - Number(bv)) * currentDir;
                }});

                rows.forEach((tr, idx) => {{
                    tr.querySelector(".rank-cell").textContent = String(idx + 1);
                    tbody.appendChild(tr);
                }});

                headers.forEach(h => {{
                    if (h.dataset.col === "none") return;
                    h.classList.toggle("sort-active", h === th);
                    const arrow = h.querySelector(".sort-arrow");
                    if (arrow) {{
                        arrow.textContent = (h === th) ? (currentDir === -1 ? "▼" : "▲") : "↕";
                    }}
                }});
            }});
        }});
    }}

    // ==========================================
    // 장중 실시간 현재가: 상위 10종목 즉시 -> 스크롤/드래그 순차 갱신
    // ==========================================
    const IS_RT_MODE = {is_rt_js};
    if (!IS_RT_MODE) return;

    const queue = [];
    const queuedSet = new Set();
    const doneSet = new Set();
    let isFetching = false;

    function fmtInt(n) {{
        return Number(n || 0).toLocaleString("ko-KR");
    }}

    function fmtRateJs(r) {{
        const num = Number(r || 0);
        const sign = num > 0 ? "+" : (num < 0 ? "-" : "");
        return `${{sign}}${{Math.abs(num).toFixed(2)}}%`;
    }}

    function fmtSignedWonJs(chg) {{
        const num = Number(chg || 0);
        if (num > 0) return `▲ +${{fmtInt(Math.round(num))}}원`;
        if (num < 0) return `▼ -${{fmtInt(Math.abs(Math.round(num)))}}원`;
        return "― 0원";
    }}

    function applyQuote(code, q) {{
        const rateNum = Number(q.change_rate || 0);
        const cls = rateNum > 0 ? "rise" : (rateNum < 0 ? "fall" : "flat");
        const priceStr = `${{fmtInt(Math.round(q.price || 0))}}원`;
        const rateStr = fmtRateJs(rateNum);
        const chgStr = `${{fmtSignedWonJs(q.change || 0)}} (${{rateStr}})`;

        document.querySelectorAll(`[data-code="${{code}}"]`).forEach((el) => {{
            if (el.tagName === "TR") {{
                el.dataset.close = String(q.price || 0);
                el.dataset.rate = String(rateNum);
            }}
            const priceEl = el.querySelector(".js-price");
            const chgEl = el.querySelector(".js-change");
            const rateEl = el.querySelector(".js-rate");
            const badgeEl = el.querySelector(".js-price-badge");

            if (priceEl) {{
                priceEl.textContent = priceStr;
                priceEl.classList.remove("rise", "fall", "flat");
                priceEl.classList.add(cls);
            }}
            if (chgEl) {{
                chgEl.textContent = chgStr;
                chgEl.classList.remove("rise", "fall", "flat");
                chgEl.classList.add(cls);
            }}
            if (rateEl) {{
                rateEl.textContent = rateStr;
                rateEl.classList.remove("rise", "fall", "flat");
                rateEl.classList.add(cls);
            }}
            if (badgeEl) {{
                badgeEl.textContent = `실시간 ${{q.updated_at || ""}}`.trim();
                badgeEl.classList.add("live");
            }}
        }});
    }}

    async function drainQueue() {{
        if (isFetching || queue.length === 0) return;
        isFetching = true;

        const batch = queue.splice(0, 5);
        batch.forEach((c) => queuedSet.delete(c));

        try {{
            const parentUrl = new URL(window.parent.location.href);
            parentUrl.searchParams.set("rt_quotes", "1");
            parentUrl.searchParams.set("codes", batch.join(","));

            const resp = await fetch(parentUrl.toString(), {{
                credentials: "same-origin",
                cache: "no-store",
            }});
            const rawText = await resp.text();
            const doc = new DOMParser().parseFromString(rawText, "text/html");
            const payloadEl = doc.getElementById("rt-quote-payload");

            if (payloadEl && payloadEl.textContent) {{
                const quotes = JSON.parse(payloadEl.textContent);
                Object.entries(quotes).forEach(([code, q]) => {{
                    if (q && Number(q.price) > 0) {{
                        doneSet.add(code);
                        applyQuote(code, q);
                    }}
                }});
            }}
        }} catch (e) {{
            console.warn("실시간 현재가 배치 갱신 지연:", e);
        }} finally {{
            isFetching = false;
            if (queue.length > 0) {{
                setTimeout(drainQueue, 220);
            }}
        }}
    }}

    function enqueue(code, front = false) {{
        const c = String(code || "").trim();
        if (!c || doneSet.has(c) || queuedSet.has(c)) return;
        queuedSet.add(c);
        if (front) {{
            queue.unshift(c);
        }} else {{
            queue.push(c);
        }}
        drainQueue();
    }}

    const targets = Array.from(document.querySelectorAll("[data-code]"));
    const top10 = [];
    for (const el of targets) {{
        const c = el.getAttribute("data-code");
        if (c && !top10.includes(c)) {{
            top10.push(c);
            if (top10.length >= 10) break;
        }}
    }}
    top10.forEach((c) => enqueue(c, true));

    const observer = new IntersectionObserver(
        (entries) => {{
            entries.forEach((entry) => {{
                if (entry.isIntersecting) {{
                    enqueue(entry.target.getAttribute("data-code"), false);
                }}
            }});
        }},
        {{
            root: desktopWrap || null,
            rootMargin: "120px 0px",
            threshold: 0.05,
        }}
    );

    targets.forEach((el) => observer.observe(el));
}})();
</script>
</body>
</html>
"""

    components.html(hts_html, height=780, scrolling=True)
