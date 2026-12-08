import os

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Daily Sales Dashboard", layout="wide")

st.title("Daily Sales Dashboard")
st.caption("Source: EXTARNAL_TABLES_DB.BRONZE.DAILY_SALE_V (external table over Parquet in S3)")

conn = st.connection("snowflake", ttl=os.getenv("SNOWFLAKE_CONNECTION_TTL"))


# ~5k rows: small enough to load once, cache, and filter in pandas.
@st.cache_data(ttl="1h")
def load_sales() -> pd.DataFrame:
    df = conn.query(
        """
        SELECT SALE_ID, SALE_DATE, STORE_ID, REGION, PRODUCT_ID, CATEGORY,
               CUSTOMER_ID, QUANTITY, UNIT_PRICE, DISCOUNT_PCT, TOTAL_AMOUNT,
               PAYMENT_METHOD
        FROM EXTARNAL_TABLES_DB.BRONZE.DAILY_SALE_V
        """
    )
    df["SALE_DATE"] = pd.to_datetime(df["SALE_DATE"])
    for col in ["QUANTITY", "UNIT_PRICE", "DISCOUNT_PCT", "TOTAL_AMOUNT"]:
        df[col] = pd.to_numeric(df[col])
    return df


with st.spinner("Loading sales data..."):
    sales = load_sales()

if sales.empty:
    st.warning("No data found in DAILY_SALE_V.")
    st.stop()

# ---------- Sidebar filters ----------
with st.sidebar:
    st.header("Filters")
    min_d, max_d = sales["SALE_DATE"].min().date(), sales["SALE_DATE"].max().date()
    date_range = st.date_input("Sale date", value=(min_d, max_d), min_value=min_d, max_value=max_d)

    def multiselect(label: str, col: str) -> list:
        options = sorted(sales[col].dropna().unique())
        return st.multiselect(label, options, placeholder="All")

    regions = multiselect("Region", "REGION")
    categories = multiselect("Category", "CATEGORY")
    payments = multiselect("Payment method", "PAYMENT_METHOD")
    stores = multiselect("Store", "STORE_ID")

    st.button("Refresh data", on_click=load_sales.clear, help="Clear cache and re-query the view")

df = sales
if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
    df = df[(df["SALE_DATE"] >= start) & (df["SALE_DATE"] <= end)]
for col, selected in [("REGION", regions), ("CATEGORY", categories),
                      ("PAYMENT_METHOD", payments), ("STORE_ID", stores)]:
    if selected:
        df = df[df[col].isin(selected)]

if df.empty:
    st.info("No sales match the selected filters.")
    st.stop()

# ---------- KPIs ----------
revenue = df["TOTAL_AMOUNT"].sum()
orders = len(df)
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total revenue", f"${revenue:,.0f}")
k2.metric("Sales", f"{orders:,}")
k3.metric("Units sold", f"{int(df['QUANTITY'].sum()):,}")
k4.metric("Avg order value", f"${revenue / orders:,.2f}")
k5.metric("Avg discount", f"{df['DISCOUNT_PCT'].mean():.1%}")

tab_overview, tab_top, tab_data = st.tabs(["Overview", "Top performers", "Data"])

with tab_overview:
    monthly = (
        df.set_index("SALE_DATE")["TOTAL_AMOUNT"].resample("MS").sum().rename("Revenue")
    )
    st.subheader("Monthly revenue")
    st.line_chart(monthly)

    c1, c2, c3 = st.columns(3)
    with c1:
        st.subheader("By region")
        st.bar_chart(df.groupby("REGION")["TOTAL_AMOUNT"].sum().sort_values(ascending=False))
    with c2:
        st.subheader("By category")
        st.bar_chart(df.groupby("CATEGORY")["TOTAL_AMOUNT"].sum().sort_values(ascending=False))
    with c3:
        st.subheader("By payment method")
        st.bar_chart(df.groupby("PAYMENT_METHOD")["TOTAL_AMOUNT"].sum().sort_values(ascending=False))

with tab_top:
    def top_n(col: str) -> pd.DataFrame:
        return (
            df.groupby(col)
            .agg(REVENUE=("TOTAL_AMOUNT", "sum"), SALES=("SALE_ID", "count"), UNITS=("QUANTITY", "sum"))
            .sort_values("REVENUE", ascending=False)
            .head(10)
            .reset_index()
        )

    money = st.column_config.NumberColumn(format="$%.2f")
    t1, t2 = st.columns(2)
    with t1:
        st.subheader("Top 10 stores")
        st.dataframe(top_n("STORE_ID"), hide_index=True, column_config={"REVENUE": money})
    with t2:
        st.subheader("Top 10 products")
        st.dataframe(top_n("PRODUCT_ID"), hide_index=True, column_config={"REVENUE": money})

with tab_data:
    st.subheader(f"Filtered sales ({orders:,} rows)")
    st.dataframe(df.sort_values("SALE_DATE", ascending=False), hide_index=True,
                 column_config={"SALE_DATE": st.column_config.DateColumn(),
                                "UNIT_PRICE": money, "TOTAL_AMOUNT": money,
                                "DISCOUNT_PCT": st.column_config.NumberColumn(format="%.2f")})
    st.download_button("Download CSV", df.to_csv(index=False).encode("utf-8"),
                       file_name="daily_sales_filtered.csv", mime="text/csv")
