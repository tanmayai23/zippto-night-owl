"""One definition per metric, shared by the dashboard and the 'ask the data' chat, so they cannot disagree."""
import re

METRICS = {   # name: (label, SQL over the orders table, display format)
    "orders": ("Orders", "count(*)", "{:,.0f}"),
    "gmv": ("GMV", "sum(gmv)", "₹{:,.0f}"),
    "net_gmv": ("Net GMV", "sum(gmv - refund_amount)", "₹{:,.0f}"),
    "aov": ("Average order value", "avg(gmv)", "₹{:,.2f}"),
    "margin": ("Contribution per order", "avg(contribution)", "₹{:,.2f}"),
    "total_margin": ("Total contribution", "sum(contribution)", "₹{:,.0f}"),
    "repeat": ("Repeat rate", None, "{:.1f}%"),          # needs a per-customer step, see metric_sql
    "on_time": ("On-time", "100.0 * avg(on_time::INT)", "{:.1f}%"),
    "refund_rate": ("Refund rate", "100.0 * sum(refund_amount) / sum(gmv)", "{:.2f}%"),
    "customers": ("Customers", "count(DISTINCT customer_id)", "{:,.0f}"),
}
DIMENSIONS = {"city": "City", "store_id": "Store", "hour_band": "Hour band", "order_hour": "Hour", "week_no": "Week",
              "experiment_group": "Experiment group", "period": "Night or day", "promo": "Promo code"}


def metric_sql(metric, dims=(), where="TRUE"):
    """SQL for one metric, optionally grouped. Repeat rate = customers with 2+ orders / customers with 1+."""
    cols = "".join(d + ", " for d in dims)
    group = f" GROUP BY {', '.join(dims)} ORDER BY {', '.join(dims)}" if dims else ""
    if metric == "repeat":
        return (f"SELECT {cols}100.0 * avg((n >= 2)::INT) AS value\n"
                f"FROM (SELECT {cols}customer_id, count(*) AS n FROM orders WHERE {where} GROUP BY ALL){group}")
    return f"SELECT {cols}{METRICS[metric][1]} AS value\nFROM orders WHERE {where}{group}"


# ---- Ask the data: plain rules, no language model, so it is free, repeatable and shows its SQL. ----
METRIC_WORDS = [   # first match wins, so specific phrases come before general ones
    ("refund_rate", r"refund"), ("repeat", r"repeat|come back|returning|habit"), ("on_time", r"on.?time|late deliver|punctual"),
    ("total_margin", r"total (contribution|margin|profit|loss)|how much.*(lose|losing|lost|make|making|earn)"),
    ("margin", r"margin|contribution|profit|loss|losing|money"),
    ("net_gmv", r"net (gmv|sales|revenue)"), ("aov", r"\baov\b|average order|basket|order value"),
    ("gmv", r"\bgmv\b|sales"), ("customers", r"customers|users|buyers"), ("orders", r"orders?\b|demand|volume"),
]
DIM_WORDS = [("store_id", r"(by|per|each|which|every) store"), ("city", r"(by|per|each|which|every) city|cities"),
             ("hour_band", r"hour band|time of day"), ("order_hour", r"(by|each|which|every) hour|hourly"),
             ("week_no", r"(by|each|which|every) week|weekly|trend|over time"),
             ("experiment_group", r"experiment|(by|each|which) group|free.{0,12}(vs|versus|and|or).{0,5}control"),
             ("period", r"night.{0,8}(vs|versus|and|or|compared).{0,8}day|day.{0,8}(vs|versus|and|or).{0,8}night"),
             ("promo", r"promo|coupon")]
CITIES = {"Bengaluru": "bengaluru|bangalore|blr", "Mumbai": "mumbai|bombay", "Gurugram": "gurugram|gurgaon", "Hyderabad": "hyderabad|hyd"}


def ask(question):
    """Turn a question into (metric, dimensions, SQL, scope), or None if no metric is recognised."""
    q = question.lower()
    metric = next((m for m, p in METRIC_WORDS if re.search(p, q)), None)
    if metric is None:
        return None
    dims = [d for d, p in DIM_WORDS if re.search(p, q)]
    where, scope = [], []
    cities = [c for c, p in CITIES.items() if re.search(rf"\b({p})\b", q)]
    if cities:
        where.append("city IN (" + ", ".join(f"'{c}'" for c in cities) + ")")
        scope.append(" and ".join(cities))
        if len(cities) > 1 and "city" not in dims:
            dims.append("city")
    store = re.search(r"\bs(ben|mum|gur|hyd)0[0-6]\b", q)
    if store:
        where.append(f"store_id = '{store.group().upper()}'")
        scope.append("store " + store.group().upper())
    if "period" not in dims:
        if re.search(r"\bnights?\b|midnight", q):
            where.append("is_night"); scope.append("night orders")
        elif re.search(r"\bday(time)?\b", q):
            where.append("NOT is_night"); scope.append("day orders")
    if "experiment_group" not in dims:
        if "control" in q:
            where.append("experiment_group = 'control'"); scope.append("control group")
        elif re.search(r"free.?delivery", q):
            where.append("experiment_group = 'free_delivery'"); scope.append("free-delivery group")
    week = re.search(r"\bweek (\d{1,2})\b", q)
    if week:
        where.append(f"week_no = {int(week.group(1))}"); scope.append(f"week {int(week.group(1))}")
    elif re.search(r"before launch|pre.?launch", q):
        where.append("NOT since_launch"); scope.append("before launch")
    elif re.search(r"all (16 )?weeks|all time", q):
        scope.append("all 16 weeks")
    else:
        where.append("since_launch"); scope.append("since launch")
    dims = dims[:2]
    return metric, dims, metric_sql(metric, dims, " AND ".join(where) or "TRUE"), ", ".join(scope)
