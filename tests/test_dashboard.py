"""The dashboard must load without errors and show the same numbers as the answer table."""
import json
import sys
from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from metrics import ask, metric_sql  # noqa: E402

ANS = json.loads((ROOT / "outputs/answers.json").read_text())


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    c.execute(f"""CREATE TABLE orders AS SELECT *, CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
        coalesce(promo_code, 'No promo') AS promo FROM read_parquet('{(ROOT / "data/clean/orders.parquet").as_posix()}')""")
    return c


def test_metric_layer_matches_answers(con):
    for metric, q, col in [("aov", "q04", "aov"), ("on_time", "q05", "on_time_pct"),
                           ("margin", "q06", "contribution_per_order"), ("refund_rate", "q09", "refund_rate_pct")]:
        got = dict(con.sql(metric_sql(metric, ("period",), "since_launch")).fetchall())
        assert got == pytest.approx({r["period"]: r[col] for r in ANS[q]}, abs=0.0051)
    assert con.sql(metric_sql("repeat", (), "is_night")).fetchall()[0][0] == pytest.approx(ANS["q08"][0]["repeat_rate_pct"], abs=0.0051)


@pytest.mark.parametrize("question, metric, dims, part", [
    ("Night margin by city", "margin", ["city"], "is_night"),
    ("On-time night vs day", "on_time", ["period"], "since_launch"),
    ("Weekly night orders free delivery vs control", "orders", ["week_no", "experiment_group"], "is_night"),
    ("Repeat rate at night in Mumbai", "repeat", [], "city IN ('Mumbai')"),
    ("AOV in Bangalore and Bombay before launch", "aov", ["city"], "NOT since_launch"),
])
def test_ask(con, question, metric, dims, part):
    m, d, sql, _ = ask(question)
    assert (m, d) == (metric, dims)
    assert part in sql
    assert con.sql(sql).fetchall()


def test_ask_admits_defeat():
    assert ask("what is the weather") is None


def test_app_filters():
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    assert not app.exception
    assert app.metric[0].value == "173,726"
    app.multiselect[1].set_value(["1 Night 00-04"]).run()
    assert not app.exception
    assert [m.value for m in app.metric[:6]] == ["29,343", "₹1.39 Cr", "₹475.08", "−₹21.52", "85.7%", "80.3%"]
    app.multiselect[0].set_value(["Hyderabad"]).run()
    assert app.metric[3].value == "−₹52.14"
    app.slider[0].set_value((1, 8)).run()          # no night orders before launch
    assert not app.exception and app.info
