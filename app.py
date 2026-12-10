import html
import json
import math
from datetime import dateimport html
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
    padding: 0.9rem 1.2rem 2.5rem;
}
header[data-testid="stHeader"] {
    background: transparent !important;
}

/* 모든 입력창·셀렉트·드롭다운 흰색 강제 */
div[data-testid="stTextInput"] > div,
div[data-testid="stTextInput"] input {
    background-color: #ffffff !important;
    color: #0f172a !important;
    border-color: #dce3ec !important;
    border-radius: 8px !important;
    min-height: 42px !important;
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
    min-height: 42px !important;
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

/* 체크박스·라디오·토글 검은 원/네모 제거 -> 흰색/파란색 */
div[data-testid="stCheckbox"] label span:first-child,
div[data-baseweb="checkbox"] > div:first-child {
    background-color: #ffffff !important;
    border: 1.5px solid #cbd5e1 !important;
}
div[data-baseweb="checkbox"] input:checked + div,
div[data-testid="stCheckbox"] input:checked + div {
    background-color: #1769e0 !important;
    border-color: #1769e0 !important;
}

div[data-baseweb="radio"] > div:first-child {
    background-color: #ffffff !important;
    border: 1.5px solid #cbd5e1 !important;
}
div[data-baseweb="radio"] input:checked + div {
    background-color: #ffffff !important;
    border-color: #1769e0 !important;
}

div[data-baseweb="switch"] > div {
    background-color: #e2e8f0 !important;
}
div[data-baseweb="switch"] input:checked + div {
    background-color: #1769e0 !important;
}

/* 일반/선택 버튼 흰색 계열 고정 */
.stButton > button {
    background-color: #ffffff !important;
    color: #1e293b !important;
    border: 1px solid #dce3ec !important;
    min-height: 42px !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
    font-size: 13px !important;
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

div[data-testid="stCheckbox"] label,
div[data-testid="stCheckbox"] label p,
div[data-testid="stRadio"] label,
div[data-testid="stRadio"] label p,
div[data-testid="stToggle"] label,
div[data-testid="stToggle"] label p {
    color: #1e293b !important;
    font-weight: 700 !important;
}

.hts-top-header {
    background: #ffffff;
    border: 1px solid #e5eaf0;
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
}
.hts-top-title {
    font-size: 20px;
    font-weight: 800;
    color: #1e293b;
    letter-spacing: -0.5px;
}
.hts-top-sub {
    font-size: 11px;
    color: #64748b;
    margin-top: 3px;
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
    """금액을 억/만 단위로 깔끔하게 표시합니다."""
    num = to_number(value)
    if num is None:
        return "-"
    sign = "-" if num < 0 else ""
    abs_val = abs(num)

    if abs_val >= 100_000_000:
        eok = abs_val / 100_000_000
        if eok >= 100:
            return f"{sign}{eok:,.0f}억"
        return f"{sign}{eok:,.1f}억"
    if abs_val >= 10_000:
        man = abs_val / 10_000
        return f"{sign}{man:,.0f}만"
    return f"{sign}{round(abs_val):,}원"


def fmt_compact_qty(value):
    """수량을 깔끔한 주 단위로 표시합니다."""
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
    for row in ranking_rows:
        if not isinstance(row, dict):
            continue
        investor = str(row.get("investor") or "").strip()
        if investor not in INVESTORS:
            continue

        code = normalize_code(row.get("code"))
        market = str(row.get("market") or "").strip().upper()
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
                "name": str(row.get("name") or p_info.get("name") or code).strip(),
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


def is_net_buying(stock, inv):
    row = stock["latest_rows"].get(inv)
    if not row:
        return False
    qty = to_number(row.get("net_quantity"))
    amt = to_number(row.get("net_amount"))
    val = qty if qty is not None else amt
    return val is not None and val > 0


def is_three_day_streak(stock, inv):
    return is_net_buying(stock, inv) and stock["streaks"].get(inv, 0) >= 3


def get_qualified_investors(stock, selected_investors, require_3day):
    result = []
    for inv in selected_investors:
        if not is_net_buying(stock, inv):
            continue
        if require_3day and not is_three_day_streak(stock, inv):
            continue
        result.append(inv)
    return result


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

st.markdown(
    f"""
<div class="hts-top-header">
    <div>
        <div class="hts-top-title">📈 투자자별 순매수 랭킹</div>
        <div class="hts-top-sub">외국인 · 기관 · 개인 수급 분석 (1/2/3개 매수자 선택 · 3일 연속 순매수)</div>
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

if "match_count" not in st.session_state:
    st.session_state.match_count = 0
if "sort_key" not in st.session_state:
    st.session_state.sort_key = "net_amount"
if "sort_desc" not in st.session_state:
    st.session_state.sort_desc = True

# ==========================================
# 필터 영역
# ==========================================

s_col1, s_col2 = st.columns([5, 1])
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

opt1, opt2, opt3 = st.columns([2.1, 2.1, 1.8])
with opt1:
    st.caption("매수자 선택 (1개 · 2개 · 3개 자유 선택)")
    inv_cols = st.columns(3)
    selected_investors = []
    for idx, inv in enumerate(INVESTORS):
        if inv_cols[idx].checkbox(inv, value=True, key=f"inv_chk_{inv}"):
            selected_investors.append(inv)

with opt2:
    st.caption("연속 순매수 조건")
    three_day_only = st.toggle(
        "🔥 각 선택 매수자 3일 연속 순매수만",
        value=False,
        key="three_day_toggle",
    )

with opt3:
    st.caption("시장 선택")
    market_choice = st.radio(
        "시장",
        ["전체"] + list(MARKETS),
        horizontal=True,
        label_visibility="collapsed",
    )

if not selected_investors:
    st.info("매수자를 1개 이상 선택하세요.")
    st.stop()

# ==========================================
# 집계 및 요약 버튼
# ==========================================

base_filtered = [
    s
    for s in stocks
    if (market_choice == "전체" or s["market"] == market_choice)
    and (not search_query or search_query in s["name"].lower() or search_query in s["code"].lower())
]

evaluated = []
for s in base_filtered:
    qual = get_qualified_investors(s, selected_investors, three_day_only)
    evaluated.append(
        {
            "stock": s,
            "qualified": qual,
            "qual_count": len(qual),
            "all_selected_ok": len(qual) == len(selected_investors),
        }
    )

double_total = sum(1 for item in evaluated if item["qual_count"] >= 2)
triple_total = sum(1 for item in evaluated if item["qual_count"] == 3)
primary_total = (
    sum(1 for item in evaluated if item["all_selected_ok"])
    if len(selected_investors) >= 2
    else sum(1 for item in evaluated if item["qual_count"] >= 1)
)

prefix = "3일연속 " if three_day_only else ""
if len(selected_investors) == 1:
    lbl0 = f"{prefix}선택 1개"
elif len(selected_investors) == 2:
    lbl0 = f"{prefix}2개 모두"
else:
    lbl0 = f"{prefix}선택 해당"

c1, c2, c3 = st.columns(3)
with c1:
    if st.button(
        f"{lbl0} ({primary_total:,}개)",
        key="btn_card_0",
        type="primary" if st.session_state.match_count == 0 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 0
        st.rerun()
with c2:
    if st.button(
        f"{prefix}2개 이상 ({double_total:,}개)",
        key="btn_card_2",
        type="primary" if st.session_state.match_count == 2 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 2
        st.rerun()
with c3:
    if st.button(
        f"{prefix}3개 모두 ({triple_total:,}개)",
        key="btn_card_3",
        type="primary" if st.session_state.match_count == 3 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 3
        st.rerun()

active_rows = []
for item in evaluated:
    if st.session_state.match_count == 2:
        matched_ok = item["qual_count"] >= 2
    elif st.session_state.match_count == 3:
        matched_ok = item["qual_count"] == 3
    else:
        matched_ok = item["all_selected_ok"] if len(selected_investors) == 2 else (item["qual_count"] >= 1)

    if not matched_ok:
        continue

    s = item["stock"]
    qual = item["qualified"]
    total_qty = 0.0
    total_amt = 0.0
    max_streak = 0

    for inv in qual:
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
            "matched": qual,
            "matched_count": len(qual),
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
# 정렬 바 & 보기 전환 (데스크탑 표 기본 / 폰 카드 선택 가능)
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
sc1, sc2, sc3, sc4 = st.columns([2.0, 1.0, 1.0, 1.2])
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
with sc3:
    row_limit_label = st.selectbox(
        "표시 행 수",
        ["100개", "300개", "500개", "전체"],
        index=1,
        label_visibility="collapsed",
    )
with sc4:
    display_style = st.selectbox(
        "화면 형식",
        ["데스크탑 표", "모바일 카드"],
        index=0,
        label_visibility="collapsed",
    )

active_rows.sort(
    key=lambda r: (
        str(r.get(st.session_state.sort_key) or "")
        if st.session_state.sort_key in {"name", "market", "last_date"}
        else float(to_number(r.get(st.session_state.sort_key)) or 0.0)
    ),
    reverse=st.session_state.sort_desc,
)

limit_map = {"100개": 100, "300개": 300, "500개": 500, "전체": len(active_rows)}
visible_rows = active_rows[: limit_map[row_limit_label]]

st.caption(f"총 **{len(active_rows):,}개** 종목 (표 상단 열 헤더 클릭 시 즉시 오름/내림 정렬)")

# ==========================================
# HTS 데스크탑 테이블 / 모바일 카드 렌더링
# ==========================================

if not visible_rows:
    st.info("선택한 조건에 맞는 종목이 없습니다.")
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
            b_cls = "badge streak-badge" if st_cnt >= 3 else "badge"
            b_lbl = f"🔥 {inv} {st_cnt}일" if st_cnt >= 3 else (f"{inv} {st_cnt}일" if st_cnt == 2 else inv)
            badge_items.append(f'<span class="{b_cls}">{html.escape(b_lbl)}</span>')
        badges_html = "".join(badge_items) if badge_items else "-"

        table_rows_html.append(
            f"""
            <tr
                data-rank="{idx}"
                data-name="{name_esc}"
                data-market="{market_esc}"
                data-close="{r['close']}"
                data-rate="{r['change_rate']}"
                data-matched="{r['matched_count']}"
                data-streak="{r['max_streak']}"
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
                    <span class="price">{price_text}</span>
                    <span class="price-change {chg_cls}">{chg_text}</span>
                    <span class="price-source">{source_esc}</span>
                </td>
                <td class="{chg_cls}" style="font-weight:700;">{rate_text}</td>
                <td style="text-align:left;white-space:normal;">{badges_html}</td>
                <td class="positive" title="{exact_qty_title}">{qty_text}</td>
                <td class="positive" title="{exact_amt_title}">{amt_text}</td>
                <td>{date_esc}</td>
            </tr>
            """
        )

        mobile_cards_html.append(
            f"""
            <article class="stock-card">
                <div class="stock-card-top">
                    <div>
                        <div class="stock-card-name">{idx}. {name_esc}</div>
                        <div class="stock-card-code">{code_esc} · {market_esc}</div>
                    </div>
                    <span class="badge">{source_esc}</span>
                </div>
                <div class="stock-card-price">{price_text}</div>
                <div class="stock-card-change {chg_cls}">{chg_text}</div>
                <div class="stock-card-chart">{r['svg_html']}</div>
                <div class="stock-card-info">
                    <div class="info-item"><small>순매수 투자자</small><strong>{badges_html}</strong></div>
                    <div class="info-item"><small>순매수 수량</small><strong class="positive">{qty_text}</strong></div>
                    <div class="info-item"><small>순매수 금액</small><strong class="positive">{amt_text}</strong></div>
                    <div class="info-item"><small>최근 거래일</small><strong>{date_esc}</strong></div>
                </div>
                <div class="stock-card-bottom">
                    <span>최대 연속 {r['max_streak']}일</span>
                    <a href="{naver_url}" target="_blank" rel="noopener noreferrer">네이버 증권 보기 →</a>
                </div>
            </article>
            """
        )

    is_table_mode = display_style == "데스크탑 표"
    body_content = (
        f"""
        <div class="table-wrap">
            <table id="htsTable">
                <thead>
                    <tr>
                        <th data-col="rank" data-type="num">순위 <span class="sort-arrow">↕</span></th>
                        <th data-col="name" data-type="str">종목명 <span class="sort-arrow">↕</span></th>
                        <th data-col="market" data-type="str">시장 <span class="sort-arrow">↕</span></th>
                        <th data-col="none">최근 1개월</th>
                        <th data-col="close" data-type="num">현재가 <span class="sort-arrow">↕</span></th>
                        <th data-col="rate" data-type="num">등락률 <span class="sort-arrow">↕</span></th>
                        <th data-col="streak" data-type="num">순매수 투자자 <span class="sort-arrow">↕</span></th>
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
        """
        if is_table_mode
        else f'<div class="mobile-stocks">{"".join(mobile_cards_html)}</div>'
    )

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
    background: #ffffff;
    border: 1px solid #e5eaf0;
    border-radius: 10px;
    overflow: auto;
    max-height: 760px;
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
.streak-badge {{
    background: #fff0f0;
    color: #e53935;
    border: 1px solid #fad2d2;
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
.mobile-stocks {{
    display: block;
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
{body_content}
<script>
(function() {{
    const tbody = document.getElementById("htsTbody");
    if (!tbody) return;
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
}})();
</script>
</body>
</html>
"""

    components.html(hts_html, height=780, scrolling=True)
time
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


st.set_page_config(
    page_title="투자자별 순매수 랭킹 | HTS",
    page_icon=APP_ICON or "📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


st.markdown(
    """
<style>
:root {
    color-scheme: light;
}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background-color: #f3f6fa !important;
    color: #202b3c !important;
}
.block-container {
    max-width: 1680px;
    padding: 1rem 1.25rem 2.5rem;
}
header[data-testid="stHeader"] {
    background: transparent !important;
}

/* 다크모드에서도 입력창·버튼·선택박스 밝은 라이트 스타일 강제 */
div[data-testid="stTextInput"] input {
    background-color: #ffffff !important;
    color: #0f172a !important;
    border: 1px solid #dce3ec !important;
    border-radius: 8px !important;
    min-height: 42px !important;
    -webkit-text-fill-color: #0f172a !important;
}
div[data-testid="stTextInput"] input::placeholder {
    color: #8994a5 !important;
    -webkit-text-fill-color: #8994a5 !important;
}

div[data-baseweb="select"] > div {
    background-color: #ffffff !important;
    color: #0f172a !important;
    border: 1px solid #dce3ec !important;
    border-radius: 8px !important;
    min-height: 40px !important;
}
div[data-baseweb="select"] span, div[data-baseweb="select"] div {
    color: #0f172a !important;
}
ul[data-baseweb="menu"], ul[data-baseweb="menu"] li {
    background-color: #ffffff !important;
    color: #0f172a !important;
}

.stButton > button {
    background-color: #ffffff !important;
    color: #202b3c !important;
    border: 1px solid #dce3ec !important;
    min-height: 42px !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
    font-size: 13px !important;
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

div[data-testid="stCheckbox"] label,
div[data-testid="stCheckbox"] label p,
div[data-testid="stRadio"] label,
div[data-testid="stRadio"] label p,
div[data-testid="stToggle"] label,
div[data-testid="stToggle"] label p {
    color: #202b3c !important;
    font-weight: 700 !important;
}

.hts-top-header {
    background: #ffffff;
    border: 1px solid #e5eaf0;
    border-radius: 10px;
    padding: 16px 20px;
    margin-bottom: 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
}
.hts-top-title {
    font-size: 21px;
    font-weight: 800;
    color: #202b3c;
    letter-spacing: -0.6px;
}
.hts-top-sub {
    font-size: 11px;
    color: #8490a2;
    margin-top: 4px;
}
.hts-top-meta {
    font-size: 11px;
    color: #647084;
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


def fmt_money(value):
    num = to_number(value)
    if num is None:
        return "-"
    return f"{round(num):,}원"


def fmt_qty(value):
    num = to_number(value)
    if num is None:
        return "-"
    return f"{round(num):,}"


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
        return dt.strftime("%Y. %m. %d. %H:%M:%S")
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

    width = 125.0
    height = 42.0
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
    for row in ranking_rows:
        if not isinstance(row, dict):
            continue
        investor = str(row.get("investor") or "").strip()
        if investor not in INVESTORS:
            continue

        code = normalize_code(row.get("code"))
        market = str(row.get("market") or "").strip().upper()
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
                "name": str(row.get("name") or p_info.get("name") or code).strip(),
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
            price_source = "수집된 현재가"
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


def is_net_buying(stock, inv):
    row = stock["latest_rows"].get(inv)
    if not row:
        return False
    qty = to_number(row.get("net_quantity"))
    amt = to_number(row.get("net_amount"))
    val = qty if qty is not None else amt
    return val is not None and val > 0


def is_three_day_streak(stock, inv):
    return is_net_buying(stock, inv) and stock["streaks"].get(inv, 0) >= 3


def get_qualified_investors(stock, selected_investors, require_3day):
    result = []
    for inv in selected_investors:
        if not is_net_buying(stock, inv):
            continue
        if require_3day and not is_three_day_streak(stock, inv):
            continue
        result.append(inv)
    return result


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

st.markdown(
    f"""
<div class="hts-top-header">
    <div>
        <div class="hts-top-title">📈 투자자별 순매수 랭킹</div>
        <div class="hts-top-sub">외국인 · 기관 · 개인 수급 분석 시스템 (1/2/3개 매수자 선택 · 3일 연속 순매수)</div>
    </div>
    <div class="hts-top-meta">
        수급 갱신: <b>{html.escape(fmt_kst(ranking_updated_at))}</b> &nbsp;|&nbsp;
        주가 갱신: <b>{html.escape(fmt_kst(price_updated_at))}</b>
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

if "match_count" not in st.session_state:
    st.session_state.match_count = 0
if "sort_key" not in st.session_state:
    st.session_state.sort_key = "net_amount"
if "sort_desc" not in st.session_state:
    st.session_state.sort_desc = True

# ==========================================
# 필터 영역
# ==========================================

s_col1, s_col2 = st.columns([5, 1])
with s_col1:
    search_query = st.text_input(
        "종목 검색",
        placeholder="종목명 또는 종목코드 검색",
        label_visibility="collapsed",
    ).strip().lower()
with s_col2:
    if st.button("↻ 전체 새로고침", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

opt1, opt2, opt3 = st.columns([2.2, 2.0, 1.8])
with opt1:
    st.caption("매수자 선택 (1개 · 2개 · 3개 자유 선택)")
    inv_cols = st.columns(3)
    selected_investors = []
    for idx, inv in enumerate(INVESTORS):
        if inv_cols[idx].checkbox(inv, value=True, key=f"inv_chk_{inv}"):
            selected_investors.append(inv)

with opt2:
    st.caption("연속 순매수 조건")
    three_day_only = st.toggle(
        "🔥 각 선택 매수자 3일 연속 순매수만 보기",
        value=False,
        key="three_day_toggle",
    )

with opt3:
    st.caption("시장 선택")
    market_choice = st.radio(
        "시장",
        ["전체"] + list(MARKETS),
        horizontal=True,
        label_visibility="collapsed",
    )

if not selected_investors:
    st.info("매수자를 1개 이상 선택하세요.")
    st.stop()

# ==========================================
# 집계 및 요약 버튼
# ==========================================

base_filtered = [
    s
    for s in stocks
    if (market_choice == "전체" or s["market"] == market_choice)
    and (not search_query or search_query in s["name"].lower() or search_query in s["code"].lower())
]

evaluated = []
for s in base_filtered:
    qual = get_qualified_investors(s, selected_investors, three_day_only)
    evaluated.append(
        {
            "stock": s,
            "qualified": qual,
            "qual_count": len(qual),
            "all_selected_ok": len(qual) == len(selected_investors),
        }
    )

double_total = sum(1 for item in evaluated if item["qual_count"] >= 2)
triple_total = sum(1 for item in evaluated if item["qual_count"] == 3)
primary_total = (
    sum(1 for item in evaluated if item["all_selected_ok"])
    if len(selected_investors) >= 2
    else sum(1 for item in evaluated if item["qual_count"] >= 1)
)

prefix = "3일연속 " if three_day_only else ""
if len(selected_investors) == 1:
    lbl0 = f"{prefix}선택 1개 충족"
elif len(selected_investors) == 2:
    lbl0 = f"{prefix}선택 2개 모두 충족"
else:
    lbl0 = f"{prefix}선택 매수자 해당"

c1, c2, c3 = st.columns(3)
with c1:
    if st.button(
        f"{lbl0} ({primary_total:,}개)",
        key="btn_card_0",
        type="primary" if st.session_state.match_count == 0 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 0
        st.rerun()
with c2:
    if st.button(
        f"{prefix}2개 이상 순매수 ({double_total:,}개)",
        key="btn_card_2",
        type="primary" if st.session_state.match_count == 2 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 2
        st.rerun()
with c3:
    if st.button(
        f"{prefix}3개 모두 순매수 ({triple_total:,}개)",
        key="btn_card_3",
        type="primary" if st.session_state.match_count == 3 else "secondary",
        use_container_width=True,
    ):
        st.session_state.match_count = 3
        st.rerun()

active_rows = []
for item in evaluated:
    if st.session_state.match_count == 2:
        matched_ok = item["qual_count"] >= 2
    elif st.session_state.match_count == 3:
        matched_ok = item["qual_count"] == 3
    else:
        matched_ok = item["all_selected_ok"] if len(selected_investors) == 2 else (item["qual_count"] >= 1)

    if not matched_ok:
        continue

    s = item["stock"]
    qual = item["qualified"]
    total_qty = 0.0
    total_amt = 0.0
    max_streak = 0

    for inv in qual:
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
            "matched": qual,
            "matched_count": len(qual),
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
# 정렬 바 (초기 정렬 및 행 수 제어)
# ==========================================

sort_options = {
    "net_amount": "순매수 금액순",
    "net_quantity": "순매수 수량순",
    "max_streak": "연속 순매수일순",
    "change_rate": "등락률순",
    "close": "현재가순",
    "name": "종목명순",
    "matched_count": "순매수 투자자 수",
    "display_rank": "원본 순위순",
    "last_date": "거래일순",
}
sc1, sc2, sc3, sc4 = st.columns([2.2, 1.1, 1.2, 1.5])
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
with sc3:
    row_limit_label = st.selectbox(
        "표시 행 수",
        ["100개", "300개", "500개", "전체"],
        index=1,
        label_visibility="collapsed",
    )
with sc4:
    st.markdown(
        f"<div style='text-align:right;padding-top:10px;color:#647084;font-size:12px;'><b>{len(active_rows):,}개 종목</b> (열 헤더 클릭 정렬)</div>",
        unsafe_allow_html=True,
    )

active_rows.sort(
    key=lambda r: (
        str(r.get(st.session_state.sort_key) or "")
        if st.session_state.sort_key in {"name", "market", "last_date"}
        else float(to_number(r.get(st.session_state.sort_key)) or 0.0)
    ),
    reverse=st.session_state.sort_desc,
)

limit_map = {"100개": 100, "300개": 300, "500개": 500, "전체": len(active_rows)}
visible_rows = active_rows[: limit_map[row_limit_label]]

# ==========================================
# HTS 데스크탑 테이블 + 모바일 카드 반응형 컴포넌트
# (열 헤더 클릭 시 즉시 오름차순/내림차순 정렬)
# ==========================================

if not visible_rows:
    st.info("선택한 조건에 맞는 종목이 없습니다.")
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
        price_text = html.escape(fmt_money(r["close"]) if r["close"] > 0 else "-")
        qty_text = html.escape(fmt_qty(r["net_quantity"]))
        amt_text = html.escape(fmt_money(r["net_amount"]))

        badge_items = []
        for inv in r["matched"]:
            st_cnt = r["streaks"].get(inv, 0)
            b_cls = "badge streak-badge" if st_cnt >= 3 else "badge"
            b_lbl = f"🔥 {inv} {st_cnt}일" if st_cnt >= 3 else (f"{inv} {st_cnt}일" if st_cnt == 2 else inv)
            badge_items.append(f'<span class="{b_cls}">{html.escape(b_lbl)}</span>')
        badges_html = "".join(badge_items) if badge_items else "-"

        table_rows_html.append(
            f"""
            <tr
                data-rank="{idx}"
                data-name="{name_esc}"
                data-market="{market_esc}"
                data-close="{r['close']}"
                data-rate="{r['change_rate']}"
                data-matched="{r['matched_count']}"
                data-streak="{r['max_streak']}"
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
                    <span class="price">{price_text}</span>
                    <span class="price-change {chg_cls}">{chg_text}</span>
                    <span class="price-source">{source_esc}</span>
                </td>
                <td class="{chg_cls}" style="font-weight:700;">{rate_text}</td>
                <td style="text-align:left;white-space:normal;">{badges_html}</td>
                <td class="positive">{qty_text}</td>
                <td class="positive">{amt_text}</td>
                <td>{date_esc}</td>
            </tr>
            """
        )

        mobile_cards_html.append(
            f"""
            <article class="stock-card">
                <div class="stock-card-top">
                    <div>
                        <div class="stock-card-name">{idx}. {name_esc}</div>
                        <div class="stock-card-code">{code_esc} · {market_esc}</div>
                    </div>
                    <span class="badge">{source_esc}</span>
                </div>
                <div class="stock-card-price">{price_text}</div>
                <div class="stock-card-change {chg_cls}">{chg_text}</div>
                <div class="stock-card-chart">{r['svg_html']}</div>
                <div class="stock-card-info">
                    <div class="info-item"><small>순매수 투자자</small><strong>{badges_html}</strong></div>
                    <div class="info-item"><small>순매수 수량</small><strong class="positive">{qty_text}</strong></div>
                    <div class="info-item"><small>순매수 금액</small><strong class="positive">{amt_text}</strong></div>
                    <div class="info-item"><small>최근 거래일</small><strong>{date_esc}</strong></div>
                </div>
                <div class="stock-card-bottom">
                    <span>최대 연속 {r['max_streak']}일</span>
                    <a href="{naver_url}" target="_blank" rel="noopener noreferrer">네이버 증권 보기 →</a>
                </div>
            </article>
            """
        )

    hts_html = f"""
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<style>
* {{ box-sizing: border-box; }}
body {{
    margin: 0;
    background: #f3f6fa;
    color: #202b3c;
    font-family: Arial, "Noto Sans KR", sans-serif;
    font-size: 13px;
}}
.table-wrap {{
    background: #fff;
    border: 1px solid #e5eaf0;
    border-radius: 10px;
    overflow: auto;
    max-height: 760px;
}}
table {{
    width: 100%;
    min-width: 1120px;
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
    padding: 12px 10px;
    border-bottom: 1px solid #edf0f4;
    text-align: right;
    white-space: nowrap;
    background: #fff;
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
    font-size: 14px;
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
.streak-badge {{
    background: #fff0f0;
    color: #e53935;
    border: 1px solid #fad2d2;
}}
.market-badge {{
    background: #f0f2f5;
    color: #657084;
}}
.mini-chart {{
    width: 115px;
    height: 38px;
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
.mobile-stocks {{
    display: none;
}}
.stock-card {{
    background: #fff;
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
    font-size: 22px;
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
@media (max-width: 700px) {{
    .table-wrap {{ display: none; }}
    .mobile-stocks {{ display: block; }}
}}
</style>
</head>
<body>

<div class="table-wrap">
    <table id="htsTable">
        <thead>
            <tr>
                <th data-col="rank" data-type="num">순위 <span class="sort-arrow">↕</span></th>
                <th data-col="name" data-type="str">종목명 <span class="sort-arrow">↕</span></th>
                <th data-col="market" data-type="str">시장 <span class="sort-arrow">↕</span></th>
                <th data-col="none">최근 1개월</th>
                <th data-col="close" data-type="num">현재가 <span class="sort-arrow">↕</span></th>
                <th data-col="rate" data-type="num">등락률 <span class="sort-arrow">↕</span></th>
                <th data-col="streak" data-type="num">순매수 투자자 <span class="sort-arrow">↕</span></th>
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

<div class="mobile-stocks">
    {''.join(mobile_cards_html)}
</div>

<script>
(function() {{
    const tbody = document.getElementById("htsTbody");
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
}})();
</script>
</body>
</html>
"""

    components.html(hts_html, height=780, scrolling=True)
