"""Experiment readout, pricing and store scenarios, habit tests and forecast. Run: python src/analysis.py"""
import json

import numpy as np
import pandas as pd
from scipy import stats

from pipeline import OUT, build

Z = stats.norm.ppf(0.975)

USER_SQL = """
SELECT a.customer_id, a.experiment_group AS grp, c.city, datediff('day', c.signup_date, DATE '2026-09-28') AS tenure_days,
    count(o.order_id) FILTER (NOT o.since_launch)                           AS pre_orders,
    coalesce(sum(o.gmv) FILTER (NOT o.since_launch), 0)::DOUBLE             AS pre_gmv,
    count(o.order_id) FILTER (o.is_night)                                   AS night_orders,
    coalesce(sum(o.gmv) FILTER (o.is_night), 0)::DOUBLE                     AS night_gmv,
    coalesce(sum(o.variable_margin) FILTER (o.is_night), 0)::DOUBLE         AS night_margin,
    count(o.order_id) FILTER (o.since_launch AND NOT o.is_night)            AS day_orders,
    coalesce(sum(o.variable_margin) FILTER (o.since_launch), 0)::DOUBLE     AS total_margin,
    coalesce(sum(o.refund_amount) FILTER (o.is_night), 0)::DOUBLE           AS night_refunds,
    {weeks}
FROM assignment a JOIN customers c USING (customer_id) LEFT JOIN order_margin o USING (customer_id)
GROUP BY ALL ORDER BY a.customer_id
""".format(weeks=", ".join(f"count(o.order_id) FILTER (o.is_night AND o.week_no = {w}) AS w{w}" for w in range(9, 17)))


def compare(t, c):
    """Difference in means (Welch) and relative lift, whose CI uses the delta method on log(t/c)."""
    t, c = np.asarray(t, float), np.asarray(c, float)
    mt, mc, vt, vc = t.mean(), c.mean(), t.var(ddof=1) / len(t), c.var(ddof=1) / len(c)
    se = np.sqrt(vt + vc)
    out = dict(free=mt, control=mc, diff=mt - mc, diff_lo=mt - mc - Z * se, diff_hi=mt - mc + Z * se,
               p=2 * stats.norm.sf(abs(mt - mc) / se))
    if mt > 0 and mc > 0:
        se_log = np.sqrt(vt / mt**2 + vc / mc**2)
        out |= dict(lift=mt / mc - 1, lift_lo=mt / mc * np.exp(-Z * se_log) - 1, lift_hi=mt / mc * np.exp(Z * se_log) - 1)
    return out


def compare_ratio(t, c, num, den):
    """Ratio metrics such as AOV: orders cluster by user, so use the user-level delta method."""
    def ratio(d):
        n, m = d[num].to_numpy(float), d[den].to_numpy(float)
        r = n.sum() / m.sum()
        return r, (n - r * m).var(ddof=1) / (len(d) * m.mean() ** 2)
    (rt, vt), (rc, vc) = ratio(t), ratio(c)
    se = np.sqrt(vt + vc)
    return dict(free=rt, control=rc, diff=rt - rc, diff_lo=rt - rc - Z * se, diff_hi=rt - rc + Z * se,
                p=2 * stats.norm.sf(abs(rt - rc) / se), lift=rt / rc - 1)


def experiment(u):
    t, c = u[u.grp == "free_delivery"], u[u.grp == "control"]
    res = {"users": {"free": len(t), "control": len(c)}}

    # 1. Randomisation: sample ratio, then balance on everything known before launch.
    res["srm_p"] = stats.chisquare([len(t), len(c)]).pvalue
    res["balance"] = {k: compare(t[k], c[k]) for k in ("pre_orders", "pre_gmv", "tenure_days")}
    res["balance_city_p"] = stats.chi2_contingency(pd.crosstab(u.grp, u.city)).pvalue

    # 2. Effects. Everyone assigned stays in, so buyers-only selection cannot bias the per-user metrics.
    res["effects"] = {
        "conversion": compare(t.night_orders > 0, c.night_orders > 0),
        "orders_per_user": compare(t.night_orders, c.night_orders),
        "orders_per_buyer": compare(t.night_orders[t.night_orders > 0], c.night_orders[c.night_orders > 0]),
        "aov": compare_ratio(t, c, "night_gmv", "night_orders"),
        "margin_per_order": compare_ratio(t, c, "night_margin", "night_orders"),
        "margin_per_user": compare(t.night_margin, c.night_margin),
        "day_orders_per_user": compare(t.day_orders, c.day_orders),
        "total_margin_per_user": compare(t.total_margin, c.total_margin),
    }

    # 3. Robustness of the headline: adjust for everything known before launch, then a permutation test.
    X = np.column_stack([u.pre_orders, u.pre_gmv, u.tenure_days, pd.get_dummies(u.city, drop_first=True)]).astype(float)
    X -= X.mean(axis=0)
    beta = np.linalg.lstsq(X, u.night_orders - u.night_orders.mean(), rcond=None)[0]
    adj = u.night_orders - X @ beta
    res["adjusted"] = compare(adj[u.grp == "free_delivery"], adj[u.grp == "control"])
    rng, y, obs = np.random.default_rng(7), u.night_orders.to_numpy(float), res["effects"]["orders_per_user"]["diff"]
    perm = []
    for _ in range(2000):
        s = y[rng.permutation(len(y))[:len(t)]].sum()
        perm.append(s / len(t) - (y.sum() - s) / len(c))
    res["permutation_p"] = (1 + np.sum(np.abs(perm) >= abs(obs))) / 2001

    # 4. Novelty: lift by week, first half against second half, and a user-level slope test.
    weeks = [f"w{w}" for w in range(9, 17)]
    res["weekly"] = [dict(week=int(w[1:]), **compare(t[w], c[w])) for w in weeks]
    halves = {}
    for name, cols in (("first4", weeks[:4]), ("last4", weeks[4:])):
        halves[name] = compare(t[cols].sum(axis=1), c[cols].sum(axis=1))
    slope = lambda d: d[weeks].to_numpy(float) @ (np.arange(8) - 3.5) / 42      # OLS slope of each user's weekly orders
    halves["slope_diff"] = compare(slope(t), slope(c))
    halves["change_in_diff"] = compare(t[weeks[4:]].sum(axis=1) - t[weeks[:4]].sum(axis=1),
                                       c[weeks[4:]].sum(axis=1) - c[weeks[:4]].sum(axis=1))
    res["novelty"] = halves
    res["by_city"] = {k: compare(t.night_orders[t.city == k], c.night_orders[c.city == k]) for k in sorted(u.city.unique())}
    return res


def scenarios(u, con):
    """What each city earns at night if everyone paid Rs 25, or nobody did. Per-user rates come from the experiment."""
    cost = con.execute("SELECT city, sum(store_cost), count(DISTINCT store_id) FROM store_nights GROUP BY city").fetchall()
    rows = []
    for city, fixed, stores in sorted(cost):
        d = u[u.city == city]
        r = {"city": city, "fixed": fixed, "stores": stores, "actual": d.night_margin.sum() - fixed,
             "actual_orders": int(d.night_orders.sum())}
        for g, name in (("control", "paid"), ("free_delivery", "free")):
            x = d.night_margin[d.grp == g]
            total, se = x.mean() * len(d), x.std(ddof=1) / np.sqrt(len(x)) * len(d)
            orders = d.night_orders[d.grp == g].mean() * len(d)
            r |= {f"{name}_orders": orders, f"{name}_vm_per_order": total / orders, f"{name}_net": total - fixed,
                  f"{name}_lo": total - Z * se - fixed, f"{name}_hi": total + Z * se - fixed,
                  f"{name}_orders_per_store_night": orders / (stores * 56)}
        refunds = d.night_refunds[d.grp == "control"].mean() * len(d)
        r["paid_net_refund_goods_margin"] = r["paid_net"] - 0.22 * refunds   # refunded goods earn no margin
        r["paid_net_refund_full"] = r["paid_net"] - refunds                  # refunded cash is lost entirely
        r["breakeven_orders_paid"] = 2300 / r["paid_vm_per_order"]
        two = fixed / stores * 2                                  # keep 2 of 4 stores open at night
        r["two_store_net_full_retention"] = r["paid_net"] + fixed - two
        r["two_store_breakeven_retention"] = two / (r["paid_net"] + fixed)
        rows.append(r)
    return rows


def habit(u, con):
    """Do night buyers come back more than chance, and do they buy more in the day?"""
    n = u.night_orders
    lam = n.mean()
    poisson = (1 - np.exp(-lam) * (1 + lam)) / (1 - np.exp(-lam))
    buyers, rest = u[n > 0], u[n == 0]
    change = lambda d: d.day_orders - d.pre_orders
    weekly = con.sql("""SELECT week_no, count(*) AS orders, count(DISTINCT customer_id) AS users
        FROM orders_clean WHERE is_night GROUP BY 1 ORDER BY 1""").df()
    first = con.sql("""WITH f AS (SELECT customer_id, min(week_no) AS w0 FROM orders_clean WHERE is_night GROUP BY 1)
        SELECT o.week_no - f.w0 AS weeks_after, count(DISTINCT o.customer_id) AS users,
               (SELECT count(*) FROM f WHERE w0 = 9) AS cohort
        FROM orders_clean o JOIN f USING (customer_id) WHERE o.is_night AND f.w0 = 9 GROUP BY 1 ORDER BY 1""").df()
    return {
        "paid_orders_per_week_last4": u.loc[u.grp == "control", ["w13", "w14", "w15", "w16"]].sum(axis=1).mean() * len(u) / 4,
        "repeat_rate": (n >= 2).sum() / (n >= 1).sum(), "repeat_rate_if_random": poisson,
        "buyers": len(buyers), "pre_day_orders_buyers": buyers.pre_orders.mean(), "pre_day_orders_rest": rest.pre_orders.mean(),
        "post_day_orders_buyers": buyers.day_orders.mean(), "post_day_orders_rest": rest.day_orders.mean(),
        "did": compare(change(buyers), change(rest)),
        "itt_day_change": compare(change(u[u.grp == "free_delivery"]), change(u[u.grp == "control"])),
        "weekly": weekly.to_dict("records"), "week9_cohort": first.to_dict("records")}


def forecast(con):
    """Daily night orders for the next 28 days. The method is picked by a rolling 14-day backtest."""
    s = con.sql("SELECT order_date AS d, count(*) AS n FROM orders_clean WHERE is_night GROUP BY 1 ORDER BY 1").df()
    s = pd.Series(s.n.to_numpy(float), index=pd.DatetimeIndex(s.d))

    def dow_factor(h):
        f = h.groupby(h.index.dayofweek).mean() / h.mean()
        return 1 + 0.5 * (f - 1)                                     # shrink half-way to 1: only a few weeks of history

    def flat(h, idx, window=None):
        h2 = h if window is None else h.iloc[-window:]
        return np.full(len(idx), h2.mean())

    def seasonal(h, idx):
        return h.iloc[-28:].mean() * dow_factor(h).reindex(idx.dayofweek).to_numpy()

    def trend(h, idx):
        x = np.arange(len(h))
        b, a = np.polyfit(x, np.log(h.to_numpy()), 1)
        return np.exp(a + b * (len(h) + np.arange(len(idx))))

    methods = {"last week repeated": lambda h, i: np.resize(h.iloc[-7:].to_numpy(), len(i)),
               "mean of last 28 days": lambda h, i: flat(h, i, 28),
               "mean of last 28 days x weekday": seasonal, "log-linear trend": trend}
    errors = {k: [] for k in methods}
    for cut in range(28, len(s) - 13, 2):
        h, a = s.iloc[:cut], s.iloc[cut:cut + 14]
        for k, f in methods.items():
            errors[k].append(a.to_numpy() - f(h, a.index))
    mape = {k: float(np.mean([np.abs(e / s.iloc[c:c + 14].to_numpy()).mean()
                              for e, c in zip(v, range(28, len(s) - 13, 2))])) for k, v in errors.items()}
    best = min(mape, key=mape.get)
    idx = pd.date_range(s.index[-1], periods=29)[1:]
    pred = methods[best](s, idx)
    day_sd = np.concatenate(errors[best]).std()
    # Level error (being wrong for the whole period) from backtest means; day noise from the daily errors.
    level_sd = np.std([e.mean() for e in errors[best]])
    weekly = [{"week_start": str(idx[i].date()), "orders": float(pred[i:i + 7].sum()),
               "lo": float(pred[i:i + 7].sum() - Z * np.hypot(7 * level_sd, np.sqrt(7) * day_sd)),
               "hi": float(pred[i:i + 7].sum() + Z * np.hypot(7 * level_sd, np.sqrt(7) * day_sd))} for i in range(0, 28, 7)]
    daily = [{"date": str(d.date()), "orders": float(p), "lo": float(p - Z * day_sd), "hi": float(p + Z * day_sd)}
             for d, p in zip(idx, pred)]
    return {"mape": mape, "method": best, "weekly": weekly, "daily": daily,
            "history": [{"date": str(d.date()), "orders": int(n)} for d, n in s.items()]}


if __name__ == "__main__":
    con = build()
    u = con.sql(USER_SQL).df()
    out = {"experiment": experiment(u), "scenarios": scenarios(u, con), "habit": habit(u, con), "forecast": forecast(con)}
    out["refund_cost"] = con.sql("""SELECT is_night, avg(contribution) AS margin, avg(contribution - 0.22 * refund_amount) AS after_refund_goods_margin,
        avg(contribution - refund_amount) AS after_full_refund, avg(refund_amount) AS refund_per_order
        FROM order_margin WHERE since_launch GROUP BY 1 ORDER BY 1""").df().to_dict("records")
    out["unit_economics"] = con.sql("""SELECT hour_band, city, count(*) AS orders, avg(gmv)::DOUBLE AS gmv, avg(discount)::DOUBLE AS discount,
        avg(goods_margin) AS goods_margin, avg(delivery_fee)::DOUBLE AS delivery_fee, avg(net_revenue) AS net_revenue,
        avg(rider_cost) AS rider_cost, avg(packaging_cost) AS packaging_cost, avg(store_cost) AS store_cost, avg(contribution) AS contribution
        FROM order_margin WHERE since_launch GROUP BY GROUPING SETS ((hour_band, city), (hour_band)) ORDER BY 1, 2 NULLS FIRST""").df().replace({np.nan: None}).to_dict("records")
    (OUT / "analysis.json").write_text(json.dumps(out, indent=1, default=float))
