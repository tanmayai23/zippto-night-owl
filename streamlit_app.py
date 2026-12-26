"""Zippto Night Owl dashboard. Run: streamlit run streamlit_app.py"""
import json
import sys
from pathlib import Path

import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from metrics import DIMENSIONS, METRICS, ask, metric_sql  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, RED, GREY = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#ec4647", "#9aa0a6"
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
BANDS = ["1 Night 00-04", "2 Morning 04-12", "3 Afternoon 12-17", "4 Evening 17-22", "5 Late evening 22-24"]
GROUPS = {"free_delivery": "Free delivery", "control": "Control"}
COLORS = dict(zip(CITIES, [BLUE, ORANGE, AQUA, YELLOW])) | dict(zip(BANDS, [BLUE, ORANGE, AQUA, YELLOW, MAGENTA])) \
    | {"free_delivery": BLUE, "control": ORANGE}

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")


@st.cache_resource
def connect():
    con = duckdb.connect()
    con.execute(f"""CREATE TABLE orders AS SELECT *, CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
        coalesce(promo_code, 'No promo') AS promo FROM read_parquet('{(ROOT / "data/clean/orders.parquet").as_posix()}')""")
    return con


@st.cache_data(show_spinner=False, max_entries=500)
def run(sql):
    return connect().cursor().sql(sql).df()


@st.cache_data
def load(name):
    return json.loads((ROOT / "outputs" / name).read_text(encoding="utf-8"))


def style(fig, height=340, prefix="", suffix="", legend=True):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=28, b=8), showlegend=legend, plot_bgcolor="white",
                      hovermode="x unified", legend=dict(orientation="h", y=1.12, x=0), font=dict(color="#444", size=13), bargap=0.35)
    fig.update_xaxes(showgrid=False, linecolor="#d0d3d8")
    fig.update_yaxes(gridcolor="#eceef1", zerolinecolor="#9aa0a6", tickprefix=prefix, ticksuffix=suffix)
    return fig


def show(fig, key):
    st.plotly_chart(fig, width="stretch", key=key, config={"displayModeBar": False})


def rupees(x, digits=0):
    return f"{'−' if x < 0 else ''}₹{abs(x):,.{digits}f}"


def fmt(metric, value):
    if value is None or pd.isna(value):
        return "–"
    text = METRICS[metric][2].format(abs(value))
    return "−" + text if value < 0 else text


A = load("analysis.json")
EXP = A["experiment"]

st.title("Zippto Night Owl")
st.markdown("**Do midnight to 4 AM orders make money?** Not yet: each night order loses ₹21.52 after store costs, "
            "against a ₹97.17 gain in the day.")

with st.sidebar:
    st.header("Filters")
    st.caption("Apply to the Overview tab.")
    f_city = st.multiselect("City", CITIES, placeholder="All cities")
    f_band = st.multiselect("Hour band", BANDS, placeholder="All hours", format_func=lambda b: b[2:])
    f_week = st.slider("Week", 1, 16, (9, 16), help="Night delivery launched in week 9 (28 Sep 2026).")
    f_group = st.multiselect("Experiment group", list(GROUPS), placeholder="Both groups", format_func=GROUPS.get)

in_list = lambda col, vals: f"{col} IN ({', '.join(repr(v) for v in vals)})"
where = [f"week_no BETWEEN {f_week[0]} AND {f_week[1]}"]
where += [in_list(c, v) for c, v in (("city", f_city), ("hour_band", f_band), ("experiment_group", f_group)) if v]
WHERE = " AND ".join(where)

tabs = st.tabs(["Overview", "Unit economics", "Experiment", "Habit and forecast", "12 answers", "Data quality", "Ask the data"])

with tabs[0]:
    if run(f"SELECT count(*) AS n FROM orders WHERE {WHERE}").n[0] == 0:
        st.info("No orders match these filters. Night delivery only exists from week 9.")
    else:
        kpis = ["orders", "gmv", "aov", "margin", "repeat", "on_time"]
        for col, m in zip(st.columns(6), kpis):
            v = run(metric_sql(m, (), WHERE)).value[0]
            text = f"₹{v / 1e7:,.2f} Cr" if m == "gmv" and v >= 1e7 else (f"₹{v / 1e5:,.1f} L" if m == "gmv" else fmt(m, v))
            col.metric(METRICS[m][0], text)
        st.caption("Repeat rate is the share of customers in this selection with two or more orders in it.")

        c1, c2 = st.columns(2)
        metric = c1.selectbox("Trend", kpis, index=3, format_func=lambda m: METRICS[m][0])
        split = c2.selectbox("Split by", ["hour_band", "city", "experiment_group"], format_func=DIMENSIONS.get)
        df = run(metric_sql(metric, (split, "week_no"), WHERE))
        fig = go.Figure()
        for name in df[split].unique():
            d = df[df[split] == name]
            label = GROUPS.get(name, name[2:] if split == "hour_band" else name)
            fig.add_scatter(x=d.week_no, y=d.value, name=label, mode="lines+markers", line=dict(width=2, color=COLORS[name]),
                            marker=dict(size=8), hovertemplate="%{y:,.2f}")
        if f_week[0] < 9 <= f_week[1]:
            fig.add_vline(x=9, line=dict(color=GREY, dash="dot"), annotation_text="Launch")
        fig.update_xaxes(title="Week", dtick=1)
        show(style(fig, prefix="₹" if metric in ("gmv", "aov", "margin") else "",
                   suffix="%" if metric in ("repeat", "on_time") else ""), "trend")

        st.subheader("Drill down")
        st.caption("Select a city to see its stores, a store to see its hours, and an hour to see its orders.")
        COLS = {"Orders": st.column_config.NumberColumn(format="localized"), "GMV": st.column_config.NumberColumn(format="₹%,.0f"),
                "AOV": st.column_config.NumberColumn(format="₹%.2f"), "Margin per order": st.column_config.NumberColumn(format="₹%.2f"),
                "On-time": st.column_config.NumberColumn(format="%.1f%%"), "Repeat rate": st.column_config.NumberColumn(format="%.1f%%")}

        def level(dim, label, extra):
            """One drill-down table. Returns the value of the selected row, or None."""
            w = " AND ".join([WHERE] + extra)
            t = run(f"""SELECT {dim} AS "{label}", count(*) AS "Orders", sum(gmv) AS "GMV", avg(gmv) AS "AOV",
                avg(contribution) AS "Margin per order", 100.0 * avg(on_time::INT) AS "On-time" FROM orders WHERE {w} GROUP BY 1 ORDER BY 1""")
            t = t.merge(run(metric_sql("repeat", (dim,), w)).rename(columns={dim: label, "value": "Repeat rate"}), on=label)
            e = st.dataframe(t, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                             key=f"drill_{dim}_{w}", column_config=COLS)
            return t[label].iloc[e.selection.rows[0]] if e.selection.rows else None

        city = level("city", "City", [])
        if city:
            st.markdown(f"**{city}: stores**")
            store = level("store_id", "Store", [f"city = '{city}'"])
            if store:
                st.markdown(f"**{city} › {store}: hours**")
                hour = level("order_hour", "Hour", [f"store_id = '{store}'"])
                if hour is not None:
                    st.markdown(f"**{city} › {store} › {int(hour):02d}:00: latest 500 orders**")
                    st.dataframe(run(f"""SELECT order_id, created_ist, customer_id, experiment_group, gmv, discount, delivery_fee,
                        refund_amount, round(contribution, 2) AS contribution, delivered_minutes, promised_minutes
                        FROM orders WHERE {WHERE} AND store_id = '{store}' AND order_hour = {int(hour)}
                        ORDER BY created_ist DESC LIMIT 500"""), hide_index=True, width="stretch")

with tabs[1]:
    ue = pd.DataFrame(A["unit_economics"])
    st.subheader("Where the money goes on one order")
    st.caption("Since launch. Net revenue is 22% of (GMV − discount) plus the delivery fee. These figures do not deduct refunds.")
    c1, c2 = st.columns(2)
    pick_band = c1.selectbox("Hour band", BANDS, format_func=lambda b: b[2:], key="ue_band")
    pick_city = c2.selectbox("City", ["All cities"] + CITIES, key="ue_city")
    r = ue[(ue.hour_band == pick_band) & (ue.city.isna() if pick_city == "All cities" else ue.city == pick_city)].iloc[0]
    steps = [("Goods margin", r.goods_margin), ("Delivery fee", r.delivery_fee), ("Rider", -r.rider_cost),
             ("Packaging", -r.packaging_cost), ("Night store", -r.store_cost)]
    fig = go.Figure(go.Waterfall(
        x=[s[0] for s in steps] + ["Contribution"], y=[s[1] for s in steps] + [0], measure=["relative"] * 5 + ["total"],
        text=[rupees(s[1], 2) for s in steps] + [rupees(r.contribution, 2)], textposition="outside", cliponaxis=False,
        increasing=dict(marker_color=BLUE), decreasing=dict(marker_color=ORANGE),
        totals=dict(marker_color="#4b5563"), connector=dict(line=dict(color="#d0d3d8", width=1)), hovertemplate="%{x}: %{text}<extra></extra>"))
    show(style(fig, 380, "₹", legend=False).update_layout(hovermode="closest"), "waterfall")

    st.subheader("Contribution per order by hour band and city")
    grid = ue.fillna({"city": "All cities"}).pivot(index="hour_band", columns="city", values="contribution")[CITIES + ["All cities"]]
    grid.index = [i[2:] for i in grid.index]
    grid.index.name = "Hour band"
    st.dataframe(grid.style.format(lambda v: rupees(v, 2)).map(lambda v: "background-color:#fde3e0" if v < 0 else "background-color:#e3effc"),
                 width="stretch")

    st.subheader("What if every night order paid the ₹25 fee?")
    st.caption("Eight-week night contribution. The 'everyone pays' figures scale up the control group and assume it represents all users. "
               "Bars show 95% confidence intervals.")
    sc = pd.DataFrame(A["scenarios"]).set_index("city").loc[CITIES]
    fig = go.Figure()
    fig.add_bar(x=CITIES, y=sc.free_net, name="Nobody pays", marker_color=ORANGE,
                error_y=dict(type="data", array=sc.free_hi - sc.free_net, color="#555", thickness=1.2))
    fig.add_bar(x=CITIES, y=sc.paid_net, name="Everyone pays ₹25", marker_color=BLUE,
                error_y=dict(type="data", array=sc.paid_hi - sc.paid_net, color="#555", thickness=1.2))
    fig.update_traces(hovertemplate="₹%{y:,.0f}")
    show(style(fig, 360, "₹"), "scenario")
    st.dataframe(pd.DataFrame({
        "City": CITIES, "Actual": [rupees(v) for v in sc.actual], "Everyone pays": [rupees(v) for v in sc.paid_net],
        "Everyone pays, refunds fully lost": [rupees(v) for v in sc.paid_net_refund_full],
        "Orders per store-night if paid": [f"{v:.1f}" for v in sc.paid_orders_per_store_night],
        "Needed to break even": [f"{v:.1f}" for v in sc.breakeven_orders_paid]}), hide_index=True, width="stretch")

with tabs[2]:
    e = EXP["effects"]
    st.subheader("Free delivery lifted night orders by 14.9%, but the lift faded to zero")
    fig = go.Figure()
    w = pd.DataFrame(EXP["weekly"])
    fig.add_scatter(x=w.week, y=100 * w.lift, mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=9),
                    error_y=dict(type="data", symmetric=False, array=100 * (w.lift_hi - w.lift), arrayminus=100 * (w.lift - w.lift_lo),
                                 color=BLUE, thickness=1.2), hovertemplate="%{y:.1f}%<extra></extra>")
    fig.update_xaxes(title="Week", dtick=1)
    fig.update_yaxes(title="Lift in night orders per user")
    show(style(fig, 360, suffix="%", legend=False), "novelty")
    n = EXP["novelty"]
    st.markdown(f"The lift was **{100 * n['first4']['lift']:.1f}%** in weeks 9–12 and **{100 * n['last4']['lift']:.1f}%** in weeks 13–16. "
                f"The drop is statistically clear (p < 0.001). In week 16 the two groups ordered at the same rate.")

    st.subheader("All measured effects")
    names = {"conversion": ("Placed a night order", 100, "%"), "orders_per_user": ("Night orders per assigned user", 1, ""),
             "orders_per_buyer": ("Night orders per night buyer*", 1, ""), "aov": ("Night AOV (₹)", 1, ""),
             "margin_per_order": ("Margin per night order before store cost (₹)", 1, ""),
             "margin_per_user": ("Night margin per assigned user (₹)", 1, ""),
             "day_orders_per_user": ("Day orders per assigned user", 1, ""),
             "total_margin_per_user": ("Day and night margin per assigned user (₹)", 1, "")}
    st.dataframe(pd.DataFrame([{
        "Metric": lab, "Free delivery": f"{e[k]['free'] * s:.{p}f}{u}", "Control": f"{e[k]['control'] * s:.{p}f}{u}",
        "Difference": f"{e[k]['diff'] * s:+.{p}f}", "95% CI": f"{e[k]['diff_lo'] * s:+.{p}f} to {e[k]['diff_hi'] * s:+.{p}f}",
        "Lift": f"{100 * e[k]['lift']:+.1f}%", "p-value": "< 0.001" if e[k]["p"] < .001 else f"{e[k]['p']:.3f}"}
        for k, (lab, s, u) in names.items() for p in [2 if e[k]['free'] * s > 10 else 3]]), hide_index=True, width="stretch")
    st.caption("*Compares buyers only, a group chosen after assignment, so read it as description and not as a causal effect. "
               "Store cost is the same whichever group orders, so margin here is before store cost.")

    st.subheader("Was the split fair?")
    b = EXP["balance"]
    st.markdown(f"""
- **Group sizes:** {EXP['users']['free']:,} free delivery and {EXP['users']['control']:,} control, consistent with a 50/50 split (p = {EXP['srm_p']:.2f}).
- **Orders before launch:** {b['pre_orders']['free']:.2f} against {b['pre_orders']['control']:.2f} per user (p = {b['pre_orders']['p']:.2f}).
- **City mix:** no difference (p = {EXP['balance_city_p']:.2f}).
- **Account age:** free-delivery users are {abs(b['tenure_days']['diff']):.1f} days newer on about 255 (p = {b['tenure_days']['p']:.3f}). \
Adjusting for this and everything above leaves the lift at {100 * EXP['adjusted']['lift']:.1f}%.""")

with tabs[3]:
    h = A["habit"]
    st.subheader("Night buyers come back, but the group is not growing")
    c1, c2 = st.columns(2)
    wk = pd.DataFrame(h["weekly"])
    fig = go.Figure(go.Bar(x=wk.week_no, y=wk.orders, marker_color=BLUE, hovertemplate="%{y:,} orders<extra></extra>"))
    fig.update_xaxes(title="Week", dtick=1)
    c1.markdown("**Night orders per week**")
    with c1:
        show(style(fig, 300, legend=False), "weekly_orders")
    co = pd.DataFrame(h["week9_cohort"])
    fig = go.Figure(go.Scatter(x=co.weeks_after, y=100 * co.users / co.cohort, mode="lines+markers", line=dict(color=BLUE, width=2),
                               marker=dict(size=8), hovertemplate="%{y:.1f}%<extra></extra>"))
    fig.update_xaxes(title="Weeks after first night order", dtick=1)
    fig.update_yaxes(rangemode="tozero")
    c2.markdown("**Launch-week night buyers who ordered again at night**")
    with c2:
        show(style(fig, 300, suffix="%", legend=False), "cohort")
    st.markdown(f"""
- **Repeat rate:** {100 * h['repeat_rate']:.1f}% of night buyers ordered at least twice. If orders fell on users at random it would be {100 * h['repeat_rate_if_random']:.0f}%.
- **Do night users order more in the day? No.** They placed {h['post_day_orders_buyers']:.2f} day orders each after launch and {h['pre_day_orders_buyers']:.2f} before. \
Everyone else went from {h['pre_day_orders_rest']:.2f} to {h['post_day_orders_rest']:.2f}. The gap in change is {h['did']['diff']:+.2f} orders \
(95% CI {h['did']['diff_lo']:+.2f} to {h['did']['diff_hi']:+.2f}), not distinguishable from zero.""")

    f = A["forecast"]
    st.subheader("Night orders for the next four weeks")
    hist, day = pd.DataFrame(f["history"]), pd.DataFrame(f["daily"])
    fig = go.Figure()
    fig.add_scatter(x=day.date, y=day.hi, line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=day.date, y=day.lo, line=dict(width=0), fill="tonexty", fillcolor="rgba(244,114,48,.18)", name="95% range", hoverinfo="skip")
    fig.add_scatter(x=hist.date, y=hist.orders, name="Actual", line=dict(color=BLUE, width=2), hovertemplate="%{y:,.0f}")
    fig.add_scatter(x=day.date, y=day.orders, name="Forecast", line=dict(color=ORANGE, width=2), hovertemplate="%{y:,.0f}")
    fig.update_yaxes(rangemode="tozero")
    show(style(fig), "forecast")
    q = f["weekly"][0]
    st.markdown(f"About **{q['orders']:,.0f} orders a week** (approximate 95% range {q['lo']:,.0f} to {q['hi']:,.0f}) if nothing changes. The method is the "
                f"{f['method']}, which had the lowest error of four in rolling 14-day tests ({100 * f['mape'][f['method']]:.1f}% average daily error). "
                f"If everyone paid the fee, the control group's recent rate implies about {h['paid_orders_per_week_last4']:,.0f} a week.")

with tabs[4]:
    st.subheader("The 12 business questions")
    ans = load("answers.json")
    for path in sorted((ROOT / "sql/questions").glob("q*.sql")):
        sql = path.read_text(encoding="utf-8")
        st.markdown(f"**{sql.splitlines()[0].removeprefix('-- ')}**")
        st.dataframe(pd.DataFrame(ans[path.stem]), hide_index=True, width="stretch")
        with st.expander("Query"):
            st.code(sql, language="sql")

with tabs[5]:
    dq = load("data_quality.json")
    st.subheader("Issues found and fixed")
    st.dataframe(pd.DataFrame(dq["issues"], columns=["Issue", "Raw rows", "Fix"]).assign(Issue=lambda d: d.Issue.str.replace("^  ", "↳ ", regex=True)),
                 hide_index=True, width="stretch", column_config={"Raw rows": st.column_config.NumberColumn(format="localized")})
    st.caption("One row can have several issues, so these counts overlap.")
    st.subheader("From raw rows to clean orders")
    steps = pd.DataFrame(dq["steps"], columns=["Step", "Rows left"])
    steps["Removed"] = (-steps["Rows left"].diff()).fillna(0).astype(int)
    st.dataframe(steps, hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="localized") for c in ("Rows left", "Removed")})

with tabs[6]:
    st.subheader("Ask the data")
    st.caption("Matches your words to a metric, a breakdown and filters, then shows the SQL it ran. It uses fixed rules, not a language model.")
    examples = ["Night margin by city", "On-time night vs day", "Weekly night orders free delivery vs control", "Repeat rate at night in Mumbai"]
    for col, ex in zip(st.columns(4), examples):
        if col.button(ex, width="stretch"):
            st.session_state.q = ex
    question = st.text_input("Your question", key="q", placeholder="For example: refund rate by city at night")
    if question:
        parsed = ask(question)
        if parsed is None:
            st.warning("I could not find a metric in that. Try orders, GMV, AOV, margin, repeat rate, on-time, refund rate or customers.")
        else:
            m, dims, sql, scope = parsed
            res = run(sql)
            st.markdown(f"**{METRICS[m][0]}**, {scope}")
            if res.empty or res.value.isna().all():
                st.info("No orders match that question.")
            elif not dims:
                st.metric(METRICS[m][0], fmt(m, res.value[0]), label_visibility="collapsed")
            else:
                out = res.assign(value=[fmt(m, v) for v in res.value]).rename(columns=DIMENSIONS | {"value": METRICS[m][0]})
                st.dataframe(out, hide_index=True, width="stretch")
            st.code(sql, language="sql")
