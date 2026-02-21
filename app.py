import streamlit as st
import polars as pl
import pandas as pd
from io import BytesIO
from datetime import date

st.set_page_config(page_title="Attendance BI Dashboard", layout="wide")

# ------------------------------
# POWER BI STYLE CSS
# ------------------------------
st.markdown("""
<style>
.metric-card {
    background-color: #1f2c56;
    padding: 18px;
    border-radius: 10px;
    color: white;
    text-align: center;
}
.metric-title {
    font-size: 13px;
    opacity: 0.8;
}
.metric-value {
    font-size: 26px;
    font-weight: bold;
}
.section-title {
    font-size: 22px;
    font-weight: bold;
    margin-top: 20px;
}
</style>
""", unsafe_allow_html=True)

st.title("📊 Attendance Dashboard")

# ---------------------------------------------------
# LOAD DATA
# ---------------------------------------------------
@st.cache_data(show_spinner=True)
def load_data(file):
    df = pl.read_csv(
        file,
        infer_schema_length=0,
        ignore_errors=True,
        null_values=["NULL", "null", ""]
    )
    return df

uploaded_file = st.file_uploader("Upload CSV File", type=["csv"])

if uploaded_file:

    df = load_data(uploaded_file)

    df = df.with_columns([
        pl.col("exam_date").str.strptime(pl.Date, "%d-%m-%Y", strict=False),
        pl.col("action").cast(pl.Utf8, strict=False),
        pl.col("category").cast(pl.Utf8, strict=False),
        pl.col("courseid").cast(pl.Utf8, strict=False),
        pl.col("emailid").cast(pl.Utf8, strict=False),
    ])

    # ---------------------------------------------------
    # SIDEBAR FILTERS
    # ---------------------------------------------------
    st.sidebar.header("🔎 Filters")

    # ----- ACTION SELECT ALL -----
    action_options = df["action"].drop_nulls().unique().sort().to_list()
    action_options_all = ["Select All"] + action_options

    selected_action = st.sidebar.multiselect(
        "Action",
        action_options_all,
        default=["Select All"]
    )

    if "Select All" in selected_action:
        selected_action = action_options

    # ----- CATEGORY SELECT ALL -----
    category_options = df["category"].drop_nulls().unique().sort().to_list()
    category_options_all = ["Select All"] + category_options

    selected_category = st.sidebar.multiselect(
        "Category",
        category_options_all,
        default=["Select All"]
    )

    if "Select All" in selected_category:
        selected_category = category_options

    # ----- DATE FILTER FIXED -----
    min_date = df["exam_date"].min()
    max_date = df["exam_date"].max()

    selected_dates = st.sidebar.date_input(
        "Select Date or Date Range",
        value=(min_date, max_date)
    )

    # Ensure always start_date and end_date are proper date objects
    if isinstance(selected_dates, tuple) or isinstance(selected_dates, list):
        start_date = selected_dates[0]
        end_date = selected_dates[1]
    else:
        start_date = selected_dates
        end_date = selected_dates

    # Apply filters safely
    filtered_df = df.filter(
        (pl.col("action").is_in(selected_action)) &
        (pl.col("category").is_in(selected_category)) &
        (pl.col("exam_date") >= pl.lit(start_date)) &
        (pl.col("exam_date") <= pl.lit(end_date))
    )

    # ---------------------------------------------------
    # KPI CARDS
    # ---------------------------------------------------
    st.markdown("<div class='section-title'>📌 Key Metrics</div>", unsafe_allow_html=True)

    col1, col2, col3, col4, col5, col6 = st.columns(6)

    def metric_card(column, title, value):
        column.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">{title}</div>
            <div class="metric-value">{value}</div>
        </div>
        """, unsafe_allow_html=True)

    metric_card(col1, "Total Records", f"{filtered_df.height:,}")
    metric_card(col2, "Unique Emails", filtered_df.select(pl.col("emailid").n_unique())[0,0])
    metric_card(col3, "Unique Courses", filtered_df.select(pl.col("courseid").n_unique())[0,0])
    metric_card(col4, "Unique Categories", filtered_df.select(pl.col("category").n_unique())[0,0])
    metric_card(col5, "Unique Actions", filtered_df.select(pl.col("action").n_unique())[0,0])
    metric_card(col6, "Unique Dates", filtered_df.select(pl.col("exam_date").n_unique())[0,0])

    st.divider()

    # ---------------------------------------------------
    # DATE TREND
    # ---------------------------------------------------
    st.markdown("<div class='section-title'>📈 Date Wise Trend</div>", unsafe_allow_html=True)

    date_count = (
        filtered_df
        .group_by("exam_date")
        .count()
        .sort("exam_date")
    )

    st.line_chart(date_count.to_pandas().set_index("exam_date"))

    st.divider()

    # ---------------------------------------------------
    # COURSE × DATE PIVOT
    # ---------------------------------------------------
    st.markdown("<div class='section-title'>📊 Course × Date Pivot View</div>", unsafe_allow_html=True)

    grouped = (
        filtered_df
        .group_by(["courseid", "exam_date"])
        .count()
    )

    pivot_table = (
        grouped
        .pivot(values="count", index="courseid", columns="exam_date")
        .fill_null(0)
        .sort("courseid")
    )

    pivot_pd = pivot_table.to_pandas()

    if pivot_pd.shape[1] > 1:
        pivot_pd["Grand Total"] = pivot_pd.iloc[:, 1:].sum(axis=1)

    st.dataframe(pivot_pd, use_container_width=True)

    st.divider()

    # ---------------------------------------------------
    # EXPORT
    # ---------------------------------------------------
    st.markdown("<div class='section-title'>⬇ Export Reports</div>", unsafe_allow_html=True)

    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        date_count.to_pandas().to_excel(writer, sheet_name="Date_Count", index=False)
        pivot_pd.to_excel(writer, sheet_name="Course_Date_Pivot", index=False)

    st.download_button(
        "Download Excel Report",
        output.getvalue(),
        "Attendance_Report.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )