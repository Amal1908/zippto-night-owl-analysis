
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Zippto | Night Owl Analytics",
    page_icon="🌙",
    layout="wide"
)

DB_PATH = Path(__file__).resolve().parents[1] / "zippto_analysis.db"

st.markdown("""
<style>
    .main {
        background-color: #f7f8fc;
    }
    div[data-testid="stMetric"] {
        background: white;
        padding: 17px;
        border-radius: 12px;
        border: 1px solid #e5e7eb;
    }
    h1, h2, h3 {
        color: #172554;
    }
</style>
""", unsafe_allow_html=True)


# ==========================================
# DATABASE CONNECTION
# ==========================================

@st.cache_data
def load_data():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    with sqlite3.connect(DB_PATH) as conn:
        orders = pd.read_sql_query("SELECT * FROM orders", conn)
        customers = pd.read_sql_query("SELECT * FROM customers", conn)
        stores = pd.read_sql_query("SELECT * FROM stores", conn)

    return orders, customers, stores


# ==========================================
# DATA PREPARATION
# ==========================================


def convert_to_ist(series):
    """Convert timezone-aware timestamps to IST.
    Keep timestamps without timezone information as local time.
    """

    values = series.astype("string").str.strip()

    # Identify timestamps that explicitly contain a timezone
    has_timezone = values.str.contains(
        r"(Z|[+-]\d{2}:?\d{2})$",
        regex=True,
        na=False
    )

    result = pd.Series(
        pd.NaT,
        index=values.index,
        dtype="datetime64[ns]"
    )

    # Convert timezone-aware timestamps to IST
    if has_timezone.any():
        utc_values = pd.to_datetime(
            values.loc[has_timezone],
            errors="coerce",
            utc=True
        )

        ist_values = (
            utc_values
            .dt.tz_convert("Asia/Kolkata")
            .dt.tz_localize(None)
        )

        result.loc[has_timezone] = ist_values

    # Keep timestamps without timezone as they are
    if (~has_timezone).any():
        result.loc[~has_timezone] = pd.to_datetime(
            values.loc[~has_timezone],
            errors="coerce"
        )

    return result



def prepare_data(orders, customers, stores):

    orders = orders.copy()
    customers = customers.copy()
    stores = stores.copy()

    orders["created_at"] = convert_to_ist(orders["created_at"])

    for col in ["gmv", "discount", "delivery_fee"]:
        orders[col] = pd.to_numeric(
            orders[col], errors="coerce"
        ).fillna(0)

    orders["is_test_flag"] = (
        orders["is_test"].astype(str).str.lower()
        .isin(["true", "1", "yes"])
    )

    orders["is_night"] = orders["created_at"].dt.hour.between(
        0, 3
    )

    orders["order_date"] = orders["created_at"].dt.date
    orders["order_hour"] = orders["created_at"].dt.hour

    orders["net_revenue"] = (
        (orders["gmv"] - orders["discount"]) * 0.22
        + orders["delivery_fee"]
    )

    stores["night_flag"] = (
        stores["night_enabled"].astype(str).str.lower()
        .isin(["true", "1", "yes"])
    )

    return orders, customers, stores


# ==========================================
# FINANCIAL CALCULATIONS
# ==========================================

def calculate_financials(orders, stores):

    operational = orders[
        ~orders["is_test_flag"]
    ]

    delivered = operational[
        operational["status"] == "DELIVERED"
    ]

    revenue_orders = operational[
        operational["status"].isin(["DELIVERED", "REFUNDED"])
    ]

    # Revenue
    net_revenue = revenue_orders["net_revenue"].sum()

    # Rider hourly rates
    rider_rates = {
        0: 58, 1: 58, 2: 58, 3: 58,
        4: 42, 5: 42,
        6: 34, 7: 34, 8: 34, 9: 34,
        10: 34, 11: 34, 12: 34, 13: 34,
        14: 34, 15: 34, 16: 34, 17: 34,
        18: 34, 19: 34, 20: 34, 21: 34,
        22: 42, 23: 42
    }

    rider_expense = (
        delivered["order_hour"]
        .map(rider_rates)
        .fillna(0)
        .sum()
    )

    # Packaging
    packaging_expense = len(operational) * 7

    # Night-enabled store expense:
    # 56 operating nights × ₹2,300 per store-night
    night_stores = stores["night_flag"].sum()
    night_store_expense = night_stores * 56 * 2300

    total_expenses = (
        rider_expense
        + packaging_expense
        + night_store_expense
    )

    contribution_profit = net_revenue - total_expenses

    contribution_margin = (
        contribution_profit / net_revenue * 100
        if net_revenue else 0
    )

    return {
        "revenue": net_revenue,
        "rider": rider_expense,
        "packaging": packaging_expense,
        "night": night_store_expense,
        "profit": contribution_profit,
        "margin": contribution_margin,
        "expenses": total_expenses,
        "night_stores": night_stores
    }


# ==========================================
# LOAD AND VALIDATE DATA
# ==========================================

try:
    orders, customers, stores = load_data()
    orders, customers, stores = prepare_data(
        orders, customers, stores
    )

except Exception as error:
    st.error(f"Unable to load project database: {error}")
    st.stop()


operational = orders[~orders["is_test_flag"]]

financials = calculate_financials(orders, stores)


# ==========================================
# SIDEBAR FILTERS
# ==========================================

st.sidebar.title("🌙 Zippto Analytics")
st.sidebar.caption("Night Owl Operations Dashboard")

cities = sorted(
    operational["city"].dropna().unique().tolist()
)

selected_cities = st.sidebar.multiselect(
    "Select Cities",
    cities,
    default=cities
)

available_dates = operational["created_at"].dropna()

if not available_dates.empty:
    min_date = available_dates.min().date()
    max_date = available_dates.max().date()

    date_range = st.sidebar.date_input(
        "Select Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date
    )
else:
    date_range = None

if date_range and len(date_range) == 2:
    start_date, end_date = date_range

    filtered = operational[
        operational["city"].isin(selected_cities)
        & operational["order_date"].between(
            start_date, end_date
        )
    ]
else:
    filtered = operational[
        operational["city"].isin(selected_cities)
    ]


# ==========================================
# DASHBOARD HEADER
# ==========================================

st.title("🌙 Zippto Night Owl Analytics")

st.markdown(
    "### Understanding Night-Time Food Delivery Operations"
)

st.caption(
    "End-to-end data analytics | Python | SQL | SQLite | Streamlit"
)

st.divider()


# ==========================================
# SECTION 1: BUSINESS KPIs
# ==========================================

st.header("1. Overall Business Performance")

k1, k2, k3, k4 = st.columns(4)

k1.metric(
    "Total Orders",
    f"{len(operational):,}"
)

k2.metric(
    "Total Customers",
    f"{len(customers):,}"
)

k3.metric(
    "Net Revenue",
    f"₹{financials['revenue']:,.0f}"
)

k4.metric(
    "Contribution Profit",
    f"₹{financials['profit']:,.0f}"
)

k5, k6, k7, k8 = st.columns(4)

k5.metric(
    "Contribution Margin",
    f"{financials['margin']:.2f}%"
)

k6.metric(
    "Rider Expense",
    f"₹{financials['rider']:,.0f}"
)

k7.metric(
    "Packaging Expense",
    f"₹{financials['packaging']:,.0f}"
)

k8.metric(
    "Night Store Expense",
    f"₹{financials['night']:,.0f}"
)

st.caption(
    "Financial KPIs use the complete non-test dataset and "
    "the validated project cost assumptions. "
    "Sidebar filters affect the analytical charts below."
)


# ==========================================
# SECTION 2: ORDER ANALYSIS
# ==========================================

st.divider()
st.header("2. Order Analysis")

c1, c2 = st.columns(2)

with c1:
    st.subheader("Order Status Distribution")

    status_data = (
        filtered["status"]
        .value_counts()
        .reset_index()
    )

    status_data.columns = ["Status", "Orders"]

    fig = px.pie(
        status_data,
        names="Status",
        values="Orders",
        hole=0.45,
        title="Distribution by Order Status"
    )

    st.plotly_chart(fig, use_container_width=True)

with c2:
    st.subheader("Hourly Order Distribution")

    hourly = (
        filtered.groupby("order_hour")
        .size()
        .reset_index(name="orders")
    )

    fig = px.bar(
        hourly,
        x="order_hour",
        y="orders",
        labels={
            "order_hour": "Hour of Day (IST)",
            "orders": "Number of Orders"
        },
        title="Orders Across 24 Hours"
    )

    fig.update_xaxes(dtick=1)

    st.plotly_chart(fig, use_container_width=True)


# ==========================================
# SECTION 3: NIGHT-TIME ANALYSIS
# ==========================================

st.divider()
st.header("3. Night-Time Operations")

night_orders = filtered[filtered["is_night"]]

n1, n2, n3 = st.columns(3)

n1.metric(
    "Night-Time Orders",
    f"{len(night_orders):,}"
)

n2.metric(
    "Night-Time Order Share",
    f"{len(night_orders) / len(filtered) * 100:.2f}%"
    if len(filtered) else "0.00%"
)

n3.metric(
    "Night-Enabled Stores",
    f"{financials['night_stores']}"
)

daily_night = (
    night_orders.groupby("order_date")
    .size()
    .reset_index(name="night_orders")
)

fig = px.line(
    daily_night,
    x="order_date",
    y="night_orders",
    markers=True,
    title="Daily Night-Time Order Trend",
    labels={
        "order_date": "Date",
        "night_orders": "Night-Time Orders"
    }
)

st.plotly_chart(fig, use_container_width=True)


# ==========================================
# SECTION 4: CITY PERFORMANCE
# ==========================================

st.divider()
st.header("4. City-Wise Performance")

city_data = (
    filtered.groupby("city")
    .agg(
        total_orders=("order_id", "count"),
        total_gmv=("gmv", "sum"),
        net_revenue=("net_revenue", "sum"),
        customers=("customer_id", "nunique")
    )
    .reset_index()
)

c1, c2 = st.columns(2)

with c1:
    fig = px.bar(
        city_data.sort_values("total_orders", ascending=False),
        x="city",
        y="total_orders",
        color="city",
        title="Orders by City",
        labels={
            "city": "City",
            "total_orders": "Total Orders"
        }
    )

    st.plotly_chart(fig, use_container_width=True)

with c2:
    fig = px.bar(
        city_data.sort_values("net_revenue", ascending=False),
        x="city",
        y="net_revenue",
        color="city",
        title="Net Revenue by City",
        labels={
            "city": "City",
            "net_revenue": "Net Revenue (₹)"
        }
    )

    st.plotly_chart(fig, use_container_width=True)

st.subheader("City Performance Table")

st.dataframe(
    city_data.sort_values(
        "total_orders", ascending=False
    ),
    use_container_width=True,
    hide_index=True
)


# ==========================================
# SECTION 5: STORE PERFORMANCE
# ==========================================

st.divider()
st.header("5. Store-Wise Performance")

store_data = (
    filtered.groupby("store_id")
    .agg(
        orders=("order_id", "count"),
        revenue=("net_revenue", "sum")
    )
    .reset_index()
)

store_data = store_data.merge(
    stores[["store_id", "city", "night_enabled"]],
    on="store_id",
    how="left"
)

fig = px.bar(
    store_data.sort_values("orders", ascending=False),
    x="store_id",
    y="orders",
    color="night_enabled",
    hover_data=["city", "revenue"],
    title="Store-Wise Order Performance",
    labels={
        "store_id": "Store",
        "orders": "Orders",
        "night_enabled": "Night Enabled"
    }
)

st.plotly_chart(fig, use_container_width=True)

st.dataframe(
    store_data.sort_values("orders", ascending=False),
    use_container_width=True,
    hide_index=True
)


# ==========================================
# SECTION 6: CUSTOMER ANALYSIS
# ==========================================

st.divider()
st.header("6. Customer Analysis")

customer_city = (
    customers.groupby("city")
    .agg(total_customers=("customer_id", "nunique"))
    .reset_index()
)

fig = px.bar(
    customer_city,
    x="city",
    y="total_customers",
    color="city",
    title="Customer Distribution Across Cities",
    labels={
        "city": "City",
        "total_customers": "Customers"
    }
)

st.plotly_chart(fig, use_container_width=True)

customer_dates = pd.to_datetime(
    customers["signup_date"],
    errors="coerce"
)

signup_data = (
    customer_dates.dt.to_period("M")
    .value_counts()
    .sort_index()
    .reset_index()
)

if not signup_data.empty:
    signup_data.columns = ["month", "signups"]
    signup_data["month"] = signup_data["month"].astype(str)

    fig = px.line(
        signup_data,
        x="month",
        y="signups",
        markers=True,
        title="Monthly Customer Signups"
    )

    st.plotly_chart(fig, use_container_width=True)


# ==========================================
# SECTION 7: EXPENSE BREAKDOWN
# ==========================================

st.divider()
st.header("7. Operational Expense Analysis")

expense_data = pd.DataFrame({
    "Expense": [
        "Rider Expense",
        "Packaging Expense",
        "Night Store Expense"
    ],
    "Amount": [
        financials["rider"],
        financials["packaging"],
        financials["night"]
    ]
})

fig = px.pie(
    expense_data,
    names="Expense",
    values="Amount",
    hole=0.45,
    title="Operating Expense Distribution"
)

st.plotly_chart(fig, use_container_width=True)


# ==========================================
# SECTION 8: PROFITABILITY
# ==========================================

st.divider()
st.header("8. Contribution Profit Analysis")

profit_data = pd.DataFrame({
    "Component": [
        "Net Revenue",
        "Rider Expense",
        "Packaging Expense",
        "Night Store Expense",
        "Contribution Profit"
    ],
    "Amount": [
        financials["revenue"],
        -financials["rider"],
        -financials["packaging"],
        -financials["night"],
        financials["profit"]
    ]
})

fig = px.bar(
    profit_data,
    x="Component",
    y="Amount",
    title="Revenue, Operating Expenses and Contribution Profit",
    labels={
        "Component": "Financial Component",
        "Amount": "Amount (₹)"
    }
)

st.plotly_chart(fig, use_container_width=True)

st.subheader("Final Financial Summary")

st.dataframe(
    pd.DataFrame({
        "Metric": [
            "Net Revenue",
            "Rider Expense",
            "Packaging Expense",
            "Night Store Expense",
            "Total Expenses",
            "Contribution Profit",
            "Contribution Margin"
        ],
        "Value": [
            f"₹{financials['revenue']:,.2f}",
            f"₹{financials['rider']:,.2f}",
            f"₹{financials['packaging']:,.2f}",
            f"₹{financials['night']:,.2f}",
            f"₹{financials['expenses']:,.2f}",
            f"₹{financials['profit']:,.2f}",
            f"{financials['margin']:.2f}%"
        ]
    }),
    use_container_width=True,
    hide_index=True
)


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "Zippto Night Owl Analysis | "
    "Python • SQL • SQLite • Streamlit • Plotly"
)

st.caption(
    "Financial estimates follow the assumptions "
    "documented in the project SQL analysis."
)
