
import streamlit as st
import pandas as pd
import plotly.express as px
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

# ==========================================
# 1. KONFIGURASI HALAMAN
# ==========================================

st.set_page_config(
    page_title="Earthquake Monitoring",
    page_icon="🌍",
    layout="wide"
)

st.title("🌍 Global Earthquake Monitoring Dashboard")
st.caption(
    "Pipeline: USGS API → PySpark (Google Colab) "
    "→ Supabase PostgreSQL → Streamlit Cloud"
)

# ==========================================
# 2. KONEKSI DATABASE SUPABASE
# ==========================================

@st.cache_resource
def get_engine():

    if "database" not in st.secrets:
        raise KeyError(
            "Konfigurasi [database] belum tersedia "
            "di Streamlit Cloud Secrets."
        )

    cfg = st.secrets["database"]

    required_keys = [
        "user", "password", "host", "port", "dbname"
    ]

    for key in required_keys:
        if key not in cfg:
            raise KeyError(
                f"Konfigurasi database '{key}' belum tersedia."
            )

    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["dbname"],
        query={"sslmode": "require"}
    )

    return create_engine(url, pool_pre_ping=True)


# ==========================================
# 3. MENGAMBIL DATA DARI SUPABASE
# ==========================================

@st.cache_data(ttl=60)
def load_data():

    engine = get_engine()

    with engine.connect() as conn:

        df_clean = pd.read_sql(
            text("""
                SELECT *
                FROM public.earthquakes_clean
                ORDER BY event_time DESC
            """),
            conn
        )

        df_summary = pd.read_sql(
            text("""
                SELECT *
                FROM public.earthquakes_summary
                ORDER BY total_events DESC
            """),
            conn
        )

    return df_clean, df_summary


# ==========================================
# 4. REFRESH DATA
# ==========================================

if st.button("🔄 Refresh Data from Supabase"):
    st.cache_data.clear()
    st.rerun()


# ==========================================
# 5. LOAD DATA DAN VALIDASI
# ==========================================

try:

    df_clean, df_summary = load_data()

except Exception as e:

    st.error("Gagal mengambil data dari Supabase.")
    st.code(str(e))
    st.info(
        "Periksa konfigurasi Secrets, koneksi database, "
        "dan keberadaan tabel Supabase."
    )
    st.stop()


if df_clean.empty:
    st.warning("Belum ada data gempa pada tabel earthquakes_clean.")
    st.stop()


# ==========================================
# 6. VALIDASI KOLOM
# ==========================================

required_clean = [
    "magnitude",
    "place",
    "latitude",
    "longitude",
    "tsunami"
]

missing_clean = [
    col for col in required_clean
    if col not in df_clean.columns
]

if missing_clean:
    st.error(
        f"Kolom berikut tidak ditemukan di earthquakes_clean: "
        f"{missing_clean}"
    )
    st.stop()


required_summary = [
    "magnitude_category",
    "total_events"
]

missing_summary = [
    col for col in required_summary
    if col not in df_summary.columns
]

if missing_summary:
    st.error(
        f"Kolom berikut tidak ditemukan di earthquakes_summary: "
        f"{missing_summary}"
    )
    st.stop()


# ==========================================
# 7. PEMBERSIHAN TIPE DATA
# ==========================================

df_clean["magnitude"] = pd.to_numeric(
    df_clean["magnitude"],
    errors="coerce"
)

df_clean["latitude"] = pd.to_numeric(
    df_clean["latitude"],
    errors="coerce"
)

df_clean["longitude"] = pd.to_numeric(
    df_clean["longitude"],
    errors="coerce"
)

df_clean["tsunami"] = pd.to_numeric(
    df_clean["tsunami"],
    errors="coerce"
).fillna(0)

df_summary["total_events"] = pd.to_numeric(
    df_summary["total_events"],
    errors="coerce"
).fillna(0)


# ==========================================
# 8. FILTER SIDEBAR
# ==========================================

st.sidebar.header("Filter Data")

min_mag = st.sidebar.slider(
    "Minimum Magnitude",
    min_value=0.0,
    max_value=8.0,
    value=2.0,
    step=0.5
)

search_place = st.sidebar.text_input(
    "Search Location (e.g., Alaska, Japan)"
)

filtered = df_clean[
    df_clean["magnitude"] >= min_mag
].copy()

if search_place:
    filtered = filtered[
        filtered["place"].str.contains(
            search_place,
            case=False,
            na=False
        )
    ]


# ==========================================
# 9. METRIK KPI
# ==========================================

st.subheader("Earthquake Statistics")

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Total Events",
    f"{len(filtered):,}"
)

c2.metric(
    "Average Magnitude",
    f"{filtered['magnitude'].mean():.2f}"
    if not filtered.empty else "0.00"
)

c3.metric(
    "Max Magnitude",
    f"{filtered['magnitude'].max():.2f}"
    if not filtered.empty else "0.00"
)

c4.metric(
    "Tsunami Alerts",
    int(filtered["tsunami"].sum())
)


# ==========================================
# 10. GRAFIK DAN PETA GEMPA
# ==========================================

col_left, col_right = st.columns([1, 1.3])

with col_left:

    st.subheader("Events by Magnitude Category")

    fig_bar = px.bar(
        df_summary,
        x="magnitude_category",
        y="total_events",
        color="magnitude_category",
        text="total_events",
        labels={
            "magnitude_category": "Magnitude Category",
            "total_events": "Total Events"
        }
    )

    st.plotly_chart(
        fig_bar,
        use_container_width=True
    )


with col_right:

    st.subheader("Earthquake Epicenter Map")

    map_data = filtered.dropna(
        subset=["latitude", "longitude"]
    ).rename(
        columns={
            "latitude": "lat",
            "longitude": "lon"
        }
    )

    if not map_data.empty:

        st.map(
            map_data,
            latitude="lat",
            longitude="lon"
        )

    else:

        st.warning(
            "Tidak ada koordinat gempa yang valid "
            "untuk ditampilkan."
        )


# ==========================================
# 11. TABEL DATA GEMPA
# ==========================================

st.subheader("Cleaned Earthquake Records")

st.write(
    f"Menampilkan {len(filtered):,} data gempa."
)

st.dataframe(
    filtered,
    use_container_width=True,
    hide_index=True
)

# ==========================================
# 12. INFORMASI SUMBER DATA
# ==========================================

st.caption(
    "Data bersumber dari USGS Earthquake API "
    "dan disimpan pada Supabase PostgreSQL."
)
