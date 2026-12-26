"""Independent check: rebuild the 12 answers in pandas straight from the raw CSV, without the SQL."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pipeline import RAW, build  # noqa: E402

ANS = json.loads((ROOT / "outputs/answers.json").read_text())
near = lambda x, tol=0.0051: pytest.approx(x, abs=tol)


@pytest.fixture(scope="module")
def con():
    return build()


@pytest.fixture(scope="module")
def raw():
    return pd.read_csv(RAW / "orders.csv")


@pytest.fixture(scope="module")
def d(raw):
    """Clean delivered orders, built a different way: the city comes from the store, not the spelling map."""
    x = raw.drop_duplicates("order_id").copy()
    utc = x.source_system == "legacy_pos"
    t = pd.to_datetime(x.created_at.str.replace("T", " ").str.rstrip("Z"))
    x["ts"] = t.where(~utc, t + pd.Timedelta("330min"))
    refund = x[x.status == "REFUNDED"].assign(oid=lambda r: r.order_id.str[:-2]).set_index("oid").gmv.abs()
    x = x[(x.status == "DELIVERED") & ~x.is_test]
    x["refund"] = x.order_id.map(refund).fillna(0)
    x["city"] = x.store_id.map(pd.read_csv(RAW / "stores.csv").set_index("store_id").city)
    x["night"], x["post"] = x.ts.dt.hour < 4, x.ts >= "2026-09-28"
    x["vm"] = (0.22 * (x.gmv - x.discount) + x.delivery_fee - 7
               - x.ts.dt.hour.map(pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order))
    return x


def test_counts(raw, d):
    assert ANS["q01"][0]["delivered_orders"] == len(d)
    assert ANS["q10"][0]["duplicate_rows_removed"] == raw.duplicated("order_id").sum()
    assert ANS["q11"][0]["utc_rows"] == (raw.source_system == "legacy_pos").sum()


def test_q2_net_gmv(d):
    p = d[d.post]
    net = (p.gmv - p.refund).groupby(p.city).sum().sort_values(ascending=False)
    assert [r["city"] for r in ANS["q02"]] == list(net.index)
    assert [r["net_gmv"] for r in ANS["q02"]] == near(list(net), 0.02)


def test_q3_q4_q5_q9(d):
    p = d[d.post]
    assert ANS["q03"][0]["night_share_pct"] == near(100 * p.night.mean())
    for q, col, f in [("q04", "aov", lambda g: g.gmv.mean()),
                      ("q05", "on_time_pct", lambda g: 100 * (g.delivered_minutes <= g.promised_minutes).mean()),
                      ("q09", "refund_rate_pct", lambda g: 100 * g.refund.sum() / g.gmv.sum())]:
        for r in ANS[q]:
            assert r[col] == near(f(p[p.night == (r["period"] == "Night")]))


def test_q6_q7_margin(d):
    p = d[d.post]
    n = p[p.night]
    got = {r["period"]: r["contribution_per_order"] for r in ANS["q06"]}
    assert got["Day"] == near(p[~p.night].vm.mean())
    assert got["Night"] == near((n.vm.sum() - 16 * 56 * 2300) / len(n))
    city = (n.groupby("city").vm.sum() - 4 * 56 * 2300) / n.groupby("city").size()
    assert ANS["q07"][0]["city"] == city.idxmin()
    assert {r["city"]: r["contribution_per_order"] for r in ANS["q07"]} == near(city.to_dict())


def test_q8_q12_users(d):
    k = d[d.post & d.night].groupby("customer_id").size()
    assert ANS["q08"][0]["repeat_rate_pct"] == near(100 * (k >= 2).sum() / len(k))
    a = pd.read_csv(RAW / "experiment_assignment.csv").set_index("customer_id").experiment_group
    m = k.reindex(a.index).fillna(0).groupby(a).mean()
    r = ANS["q12"][0]
    assert (r["free_per_user"], r["control_per_user"]) == near((m.free_delivery, m.control), 5.1e-5)
    assert r["lift_pct"] == near(100 * (m.free_delivery / m.control - 1))


def test_cleaning_invariants(con):
    one = lambda q: con.sql(q).fetchall()[0][0]
    assert one("SELECT count(*) FROM orders_typed WHERE city IS NULL") == 0
    # If the UTC fix were wrong, orders would appear in the closed hours, before launch or at day-only stores.
    assert one("SELECT count(*) FROM orders_clean WHERE order_hour IN (4, 5)") == 0
    assert one("SELECT count(*) FROM orders_clean WHERE is_night AND NOT since_launch") == 0
    assert one("SELECT count(*) FROM orders_clean JOIN stores USING (store_id) WHERE is_night AND NOT night_enabled") == 0
    # The standardised city always agrees with the store's city.
    assert one("SELECT count(*) FROM orders_clean o JOIN stores s USING (store_id) WHERE o.city <> s.city") == 0
    # Every refund finds its delivered order and never exceeds it.
    assert one("SELECT count(*) FROM refunds LEFT JOIN orders_clean USING (order_id) WHERE customer_id IS NULL OR refunds.refund_amount > gmv") == 0
    # Copies of an order agree on the facts, so it does not matter which copy is kept.
    assert one("""SELECT count(*) FROM (SELECT order_id FROM orders_typed GROUP BY 1
                  HAVING count(DISTINCT (created_ist, gmv, discount, delivery_fee, status, store_id, customer_id)) > 1)""") == 0


def test_store_cost_fully_allocated(con):
    cost, allocated, empty = con.sql("""SELECT sum(store_cost), (SELECT sum(store_cost) FROM order_margin),
        count(*) FILTER (night_orders = 0) FROM store_nights""").fetchall()[0]
    assert cost == 16 * 56 * 2300
    assert allocated == near(cost, 0.01)
    assert empty == 0


def test_experiment_group_is_applied(con):
    """The waiver was delivered as assigned: free users always paid 0 at night, control always paid 25."""
    rows = con.sql("SELECT DISTINCT experiment_group, delivery_fee::INT FROM orders_clean WHERE is_night ORDER BY 1").fetchall()
    assert rows == [("control", 25), ("free_delivery", 0)]
    assert np.isclose(ANS["q12"][0]["free_users"] + ANS["q12"][0]["control_users"], 42000)
