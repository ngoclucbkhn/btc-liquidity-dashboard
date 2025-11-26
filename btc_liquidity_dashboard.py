import streamlit as st
import requests
import pandas as pd

# ======================
# CONFIG
# ======================

API_KEY = "7818f85a45ae6e0b5e62968913758371"

SERIES = {
    "RRP": "RRPONTSYD",
    "TGA": "WTREGEN",
    "QT":  "WALCL",
    "Y10": "DGS10",
}

# ======================
# FRED API HANDLER
# ======================

@st.cache_data(ttl=3600)
def fred_series(series_id: str):
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": API_KEY,
        "file_type": "json"
    }
    try:
        res = requests.get(url, params=params, timeout=10)
        data = res.json()
    except Exception:
        return None

    if "observations" not in data:
        return None

    df = pd.DataFrame(data["observations"])
    df = df[df["value"] != "."]
    if df.empty:
        return None
    df["value"] = df["value"].astype(float)
    df["date"] = pd.to_datetime(df["date"])
    return df


# ======================
# BINANCE – RSI Monthly
# ======================

@st.cache_data(ttl=600)
def get_btc_monthly_klines(limit=500):
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": "BTCUSDT", "interval": "1M", "limit": limit}
    try:
        r = requests.get(url, params=params, timeout=10)
        data = r.json()
    except Exception:
        return None

    df = pd.DataFrame(data, columns=[
        "open_time","open","high","low","close","volume",
        "close_time","qav","num_trades","taker_base","taker_quote","ignore"
    ])
    df["close"] = pd.to_numeric(df["close"])
    return df


def rsi(series: pd.Series, period: int = 14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)

    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


# ======================
# LOGIC — GET REALTIME VALUES
# ======================

df_rrp = fred_series(SERIES["RRP"])
df_tga = fred_series(SERIES["TGA"])
df_qt  = fred_series(SERIES["QT"])
df_y10 = fred_series(SERIES["Y10"])

# RRP
rrp_latest = df_rrp["value"].iloc[-1] if df_rrp is not None else None

# TGA
if df_tga is not None and len(df_tga) > 10:
    tga_latest = df_tga["value"].iloc[-1]
    tga_prev10 = df_tga["value"].iloc[-10]
else:
    tga_latest = None
    tga_prev10 = None

# QT range
if df_qt is not None and len(df_qt) >= 12:
    qt_recent = df_qt["value"].tail(12)
    qt_range = qt_recent.max() - qt_recent.min()
else:
    qt_range = None

# Yield 10Y
if df_y10 is not None and len(df_y10) >= 20:
    y10_recent = df_y10["value"].tail(20)
    y10_range = y10_recent.max() - y10_recent.min()
else:
    y10_range = None

# RSI Monthly
df_month = get_btc_monthly_klines()
df_month["RSI"] = rsi(df_month["close"], 14)
df_month = df_month.dropna(subset=["RSI"])
rsi_monthly = float(df_month["RSI"].iloc[-1])


# ======================
# CHECK LOGIC
# ======================

qt_ok  = (qt_range is not None) and (qt_range < 50_000)
rrp_ok = (rrp_latest is not None) and (rrp_latest < 10_000)
tga_ok = (tga_latest is not None and tga_prev10 is not None) and (tga_latest < tga_prev10)
y10_ok = (y10_range is not None) and (y10_range < 0.30)
rsi_ok = (rsi_monthly < 55)


# ======================
# UI — MAIN PAGE
# ======================

st.title("BTC Liquidity Checklist")

st.markdown("### ⭐ Realtime Indicators")

col1, col2, col3 = st.columns(3)

# RSI metric
col1.metric(
    "BTC RSI Monthly",
    f"{rsi_monthly:.2f}",
    "OK" if rsi_ok else "-NG"
)

# RRP metric
col2.metric(
    "RRP (triệu USD)",
    f"{rrp_latest:,.0f}" if rrp_latest else "N/A",
    "OK" if rrp_ok else "-NG"
)

# Yield 10Y metric
col3.metric(
    "Yield 10Y Range (20d)",
    f"{y10_range:.3f}" if y10_range else "N/A",
    "OK" if y10_ok else "-NG"
)

st.markdown("---")

st.subheader("Auto Liquidity Conditions")

auto_checks = {
    f"QT đã dừng hoàn toàn (biên độ {qt_range/1000:.1f}B)" if qt_range else "QT đã dừng hoàn toàn": qt_ok,
    f"RRP <10 tỷ USD ({rrp_latest:,.0f})" if rrp_latest else "RRP <10 tỷ USD": rrp_ok,
    f"TGA đang giảm ({tga_latest:,.0f} → {tga_prev10:,.0f})" if tga_latest else "TGA đang giảm": tga_ok,
    f"Yield 10Y <0.30% (range {y10_range:.3f})" if y10_range else "Yield 10Y <0.30%": y10_ok,
    f"BTC RSI Monthly <55 ({rsi_monthly:.2f})": rsi_ok,
}

auto_score = sum(auto_checks.values())

# UI — đẹp & rõ
for label, val in auto_checks.items():
    color = "🟢" if val else "🔴"
    st.checkbox(f"{color} {label}", value=val, disabled=True)

st.write(f"### 👉 Điểm AUTO: **{auto_score} / {len(auto_checks)}**")

# ======================
# MANUAL CHECKS
# ======================

st.subheader("Manual Checks")

m1 = st.checkbox("Treasury giảm phát hành T-Bill?")
m2 = st.checkbox("Repo market ổn định, không spike?")
m3 = st.checkbox("Fed phát tín hiệu pivot thật sự?")

manual_score = m1 + m2 + m3
total_score = auto_score + manual_score

st.markdown("---")
st.markdown(f"## 🎯 Tổng điểm thanh khoản: **{total_score} / 8**")


# ======================
# Allocation Chart
# ======================

st.subheader("📈 Vào vốn theo điểm thanh khoản")

allocation_map = {
    0: 0, 1: 0, 2: 5, 3: 10, 4: 15,
    5: 25, 6: 40, 7: 65, 8: 100
}

df_alloc = pd.DataFrame({
    "score": list(allocation_map.keys()),
    "capital_allocation_%": list(allocation_map.values())
})

st.line_chart(df_alloc.set_index("score"))
