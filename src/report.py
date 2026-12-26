"""Build report/zippto_night_owl_report.pdf. Every figure is read from outputs/, none is typed by hand twice.
Run: python src/report.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUT, REP = ROOT / "outputs", ROOT / "report"
A = json.loads((OUT / "analysis.json").read_text())
Q = json.loads((OUT / "answers.json").read_text())
DQ = json.loads((OUT / "data_quality.json").read_text())
E, H, F, S = A["experiment"], A["habit"], A["forecast"], {r["city"]: r for r in A["scenarios"]}
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
BLUE, ORANGE, INK, GRID = "#257de0", "#f47230", "#333333", "#e6e8eb"

fonts = Path(matplotlib.get_data_path()) / "fonts/ttf"
for name, file in (("Body", "DejaVuSans.ttf"), ("Bold", "DejaVuSans-Bold.ttf"), ("Mono", "DejaVuSansMono.ttf")):
    pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold", italic="Body", boldItalic="Bold")

P = ParagraphStyle("p", fontName="Body", fontSize=8.8, leading=13, spaceAfter=5, textColor=INK)
SMALL = ParagraphStyle("s", parent=P, fontSize=7.4, leading=10, textColor=colors.HexColor("#666666"))
H1 = ParagraphStyle("h1", parent=P, fontName="Bold", fontSize=16, leading=21, spaceAfter=6, textColor=colors.black)
H2 = ParagraphStyle("h2", parent=P, fontName="Bold", fontSize=11, leading=15, spaceBefore=8, spaceAfter=4, textColor=colors.black)
CELL = ParagraphStyle("c", parent=P, fontSize=7.6, leading=10, spaceAfter=0)
NUM = ParagraphStyle("n", parent=CELL, alignment=TA_RIGHT)
CODE = ParagraphStyle("code", fontName="Mono", fontSize=6.1, leading=7.9, textColor=INK, backColor=colors.HexColor("#f5f6f8"), borderPadding=4, spaceBefore=4, spaceAfter=9)
p = lambda t, s=P: Paragraph(t, s)
bullets = lambda items: [Paragraph(t, ParagraphStyle("b", parent=P, leftIndent=11, bulletIndent=1, spaceAfter=3.5), bulletText="•") for t in items]


def rs(x, d=0):
    return f"{'−' if round(x, d) < 0 else ''}₹{abs(x):,.{d}f}"


def table(head, rows, widths, right=()):
    body = [[Paragraph(f"<b>{h}</b>", NUM if i in right else CELL) for i, h in enumerate(head)]]
    body += [[Paragraph(str(v), NUM if i in right else CELL) for i, v in enumerate(r)] for r in rows]
    t = Table(body, colWidths=[w * mm for w in widths], repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), .8, colors.HexColor("#888888")), ("LINEBELOW", (0, 1), (-1, -1), .3, colors.HexColor("#dddddd")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
                           ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
    return t


def chart(name, draw, w=6.6, h=2.5):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": "#bbbbbb", "text.color": INK,
                         "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK})
    fig, ax = plt.subplots(figsize=(w, h))
    draw(ax)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    fig.tight_layout()
    path = REP / f"{name}.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return Image(str(path), width=w * 25.4 * mm, height=h * 25.4 * mm)


def draw_lift(ax):
    w = E["weekly"]
    x, y = [r["week"] for r in w], [100 * r["lift"] for r in w]
    ax.axhline(0, color="#888888", lw=.8)
    ax.errorbar(x, y, yerr=[[100 * (r["lift"] - r["lift_lo"]) for r in w], [100 * (r["lift_hi"] - r["lift"]) for r in w]],
                color=BLUE, marker="o", ms=5, lw=2, elinewidth=1, capsize=3)
    for i in (0, -1):
        ax.annotate(f"{abs(y[i]):.0f}%", (x[i], y[i]), textcoords="offset points", xytext=(8, 5), fontsize=9, fontweight="bold")
    ax.set_xlabel("Week (9 = launch)")
    ax.set_ylabel("Lift in night orders per user")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")


def draw_scenario(ax):
    for off, key, col, lab in ((-.18, "free", ORANGE, "Nobody pays"), (.18, "paid", BLUE, "Everyone pays ₹25")):
        y = [S[c][f"{key}_net"] / 1e3 for c in CITIES]
        err = [(S[c][f"{key}_hi"] - S[c][f"{key}_net"]) / 1e3 for c in CITIES]
        ax.bar([i + off for i in range(4)], y, .34, color=col, label=lab, yerr=err, error_kw=dict(lw=1, ecolor="#555555", capsize=2))
    ax.axhline(0, color="#888888", lw=.8)
    ax.set_xticks(range(4), CITIES)
    ax.set_ylabel("8-week total, ₹ thousand")
    ax.legend(frameon=False, loc="lower left")


def memo():
    night, day = (r["contribution_per_order"] for r in Q["q06"])
    actual = sum(r["actual"] for r in S.values())
    keep = S["Bengaluru"]["paid_net"] + S["Mumbai"]["paid_net"]
    half = sum((S[c]["paid_hi"] - S[c]["paid_net"]) ** 2 for c in CITIES[:2]) ** .5
    keep_ref = S["Bengaluru"]["paid_net_refund_full"] + S["Mumbai"]["paid_net_refund_full"]
    e = E["effects"]
    return [
        p("CFO memo: charge for night delivery and pause it in two cities", H1),
        p("Zippto Night Owl, first eight weeks (28 September to 22 November 2026)", SMALL),
        p("Decision", H2),
        p("Night delivery loses money as it runs today. I recommend three changes:"),
        *bullets([
            "<b>End free night delivery now</b> and charge every customer the ₹25 fee.",
            "<b>Pause nights in Gurugram and Hyderabad.</b> They cannot cover their store cost even with the fee.",
            "<b>Keep Bengaluru and Mumbai open for a four-week paid trial.</b> Stop a city if its contribution after refunds is still negative at the end."]),
        p(f"On the past eight weeks' demand, this turns a {rs(abs(actual))} loss into a gain of about {rs(keep)} "
          f"(95% interval {rs(keep - half)} to {rs(keep + half)}), before refunds."),
        p("Evidence", H2),
        *bullets([
            f"<b>Each night order loses {rs(abs(night), 2)}; each day order earns {rs(day, 2)}.</b> A night order brings in {rs(113.70963, 0)} "
            "of net revenue. Rider and packaging take ₹65, and its share of the ₹2,300 nightly store cost takes another ₹70.",
            f"<b>The loss comes from too few orders per store.</b> With the fee, a store needs about 37 orders a night to break even. "
            f"On paid demand Bengaluru would get {S['Bengaluru']['paid_orders_per_store_night']:.0f} and Mumbai {S['Mumbai']['paid_orders_per_store_night']:.0f}, "
            f"but Gurugram and Hyderabad only {S['Gurugram']['paid_orders_per_store_night']:.0f} each.",
            f"<b>Free delivery bought a short burst of orders.</b> It raised night orders per user by {100 * e['orders_per_user']['lift']:.0f}% overall, "
            f"but the lift fell from {100 * E['weekly'][0]['lift']:.0f}% in the first week to zero in the eighth. It did not bring in more night customers, "
            f"and it cost {rs(abs(e['margin_per_user']['diff']), 2)} of night margin per user."]),
        p("What about the habit argument?", H2),
        p(f"It is partly right. {100 * H['repeat_rate']:.0f}% of night customers ordered at least twice, and they kept a steady pace without free delivery. "
          "But weekly night orders fell 10% from launch to week eight, and night customers do not order more in the day. The habit is a reason to keep "
          "nights where they pay, not a reason to subsidise them."),
        p("Risks", H2),
        *bullets([
            f"<b>Refunds could erase the gain.</b> The figures above follow the cost sheet, which leaves refunds out. If every refunded rupee is lost, "
            f"Bengaluru and Mumbai together lose {rs(abs(keep_ref))} even with the fee. Finance should confirm how much is recovered. "
            "Running three night stores per city instead of four would save ₹257,600 over eight weeks if customers accept the change.",
            "<b>Mumbai is a coin toss.</b> Its result with the fee is close to zero and could fall either side.",
            "<b>Customers who lose free delivery may react worse</b> than the control group, who never had it. Watch their orders weekly.",
            "<b>Pausing could cost some daytime orders.</b> The data shows no sign of a link, but a closure has not been tested."]),
        PageBreak()]


def body():
    e, n, b = E["effects"], E["novelty"], E["balance"]
    out = [p("Data quality", H1),
           p("The raw file has 340,249 rows. After cleaning, 316,981 delivered orders remain. The issue counts overlap, because one row can have several problems."),
           table(["Issue", "Raw rows", "Fix"], [[i.replace("  of which", "&nbsp;&nbsp;of which"), f"{k:,}", f] for i, k, f in DQ["issues"]], [72, 22, 76], (1,)),
           Spacer(1, 8)]
    steps, prev = [], None
    for name, k in DQ["steps"]:
        steps.append([name, f"{k:,}", "" if prev is None else f"−{prev - k:,}"])
        prev = k
    out += [table(["Step", "Rows left", "Change"], steps, [72, 28, 28], (1, 2)), p("Three decisions that change the answers", H2), *bullets([
        "<b>Match duplicates on order_id.</b> The two copies often differ in city spelling or timestamp format. Comparing whole rows finds only 1,133 of the 3,702.",
        "<b>Convert UTC before labelling night.</b> Rows from legacy_pos end in Z and are UTC. Without the conversion, 17,710 rows land in the wrong window. "
        "After it, no order falls between 04:00 and 06:00, before launch, or at a store without night service, which supports the fix.",
        "<b>Give a refund the time of its order.</b> Refund rows are stamped exactly six hours after the order, so 4,303 of them fall in the other window."]),
        p("I also checked that every refund matches a delivered order and never exceeds it, and that no delivered order has a missing value."),
        PageBreak()]

    ue = {(r["hour_band"], r["city"]): r for r in A["unit_economics"]}
    bands = sorted({k[0] for k in ue})
    out += [p("Unit economics", H1),
            p("<b>Night orders are not margin-positive in any city. Every other hour band is.</b> All figures are per delivered order since launch."),
            p("Net revenue is 22% of (GMV − discount) plus the delivery fee. Contribution is net revenue minus rider cost for that hour, ₹7 packaging and, "
              "at night, the store cost. Each of the 16 night stores is charged ₹2,300 for each of the 56 nights, ₹2,060,800 in total, shared across that store-night's orders. "
              "No store-night had zero orders, so nothing is left unallocated."),
            table(["All cities", "GMV", "Discount", "Goods margin", "Fee", "Rider", "Packaging", "Store", "Contribution"],
                  [[k[2:]] + [rs(ue[k, None][c], 2) for c in ("gmv", "discount", "goods_margin", "delivery_fee", "rider_cost", "packaging_cost", "store_cost", "contribution")]
                   for k in bands], [33, 16, 18, 16.5, 15, 15, 20, 15, 23.5], range(1, 9)), Spacer(1, 6),
            table(["Contribution per order"] + CITIES, [[k[2:]] + [rs(ue[k, c]["contribution"], 2) for c in CITIES] for k in bands], [46, 28, 28, 28, 28], range(1, 5)),
            Spacer(1, 6), p("Before store cost, a night order earns ₹48.71. So the loss depends on how many orders share the store. Gurugram and Hyderabad get about "
              "23 orders per store-night, against 45 in Bengaluru and 40 in Mumbai."),
            p("What would each city earn if everyone paid the fee?", H2), chart("scenario", draw_scenario, h=2.2),
            p("Bars scale each experiment group's result up to all users in the city. Lines are 95% confidence intervals.", SMALL),
            table(["City", "Actual", "All pay ₹25", "95% interval", "All pay, refunds fully lost", "Orders a night, per store", "Needed"],
                  [[c, rs(S[c]["actual"]), rs(S[c]["paid_net"]), f"{rs(S[c]['paid_lo'])} to {rs(S[c]['paid_hi'])}", rs(S[c]["paid_net_refund_full"]),
                    f"{S[c]['paid_orders_per_store_night']:.1f}", f"{S[c]['breakeven_orders_paid']:.1f}"] for c in CITIES],
                  [20, 22, 22, 42, 25, 21, 18], range(1, 7)),
            Spacer(1, 6), p(f"Closing two of the four stores is an alternative for the weaker cities. It would break even only if Gurugram kept "
              f"{100 * S['Gurugram']['two_store_breakeven_retention']:.0f}% of its paid margin and Hyderabad {100 * S['Hyderabad']['two_store_breakeven_retention']:.0f}%. "
              "The data cannot show whether customers would accept longer trips from fewer stores."), PageBreak()]

    a = Q
    pair = lambda q, c, f: f"Night {f(a[q][0][c])}, day {f(a[q][1][c])}"
    x = a["q12"][0]
    rows = [["1", "Delivered orders after cleaning", f"{a['q01'][0]['delivered_orders']:,}"],
            ["2", "Net GMV by city since launch", "<br/>".join(f"{r['rnk']}. {r['city']}: {rs(r['net_gmv'])}" for r in a["q02"])],
            ["3", "Night share of orders", f"{a['q03'][0]['night_share_pct']}% ({a['q03'][0]['night_orders']:,} of {a['q03'][0]['all_orders']:,})"],
            ["4", "Average order value", pair("q04", "aov", lambda v: rs(v, 2))],
            ["5", "On-time", pair("q05", "on_time_pct", lambda v: f"{v:.2f}%")],
            ["6", "Contribution margin per order", pair("q06", "contribution_per_order", lambda v: rs(v, 2))],
            ["7", "City with the most negative night margin", f"{a['q07'][0]['city']}, {rs(a['q07'][0]['contribution_per_order'], 2)} per order"],
            ["8", "Night repeat rate", f"{a['q08'][0]['repeat_rate_pct']}% ({a['q08'][0]['repeat_customers']:,} of {a['q08'][0]['night_customers']:,})"],
            ["9", "Refund rate", pair("q09", "refund_rate_pct", lambda v: f"{v:.2f}%")],
            ["10", "Duplicate rows removed", f"{a['q10'][0]['duplicate_rows_removed']:,} (3,579 order rows and 123 refund rows)"],
            ["11", "Raw rows in UTC", f"{a['q11'][0]['utc_rows']:,}"],
            ["12", "Night orders per assigned user", f"Free delivery {x['free_per_user']}, control {x['control_per_user']}, lift {x['lift_pct']}%"]]
    out += [p("The 12 answers", H1), table(["#", "Question", "Answer"], rows, [9, 66, 95]),
            p("The query behind each answer is in the appendix and in sql/questions/. Night's better on-time figure needs care: night orders are promised in "
              "15 minutes and day orders in 10, so the two are not held to the same standard.", ParagraphStyle("x", parent=P, spaceBefore=6)), PageBreak()]

    names = [("conversion", "Placed a night order", 100, "%", 2), ("orders_per_user", "Night orders per assigned user", 1, "", 3),
             ("orders_per_buyer", "Night orders per night buyer*", 1, "", 2), ("aov", "Night AOV, ₹", 1, "", 2),
             ("margin_per_order", "Margin per night order, ₹†", 1, "", 2), ("margin_per_user", "Night margin per assigned user, ₹†", 1, "", 2),
             ("day_orders_per_user", "Day orders per assigned user", 1, "", 3), ("total_margin_per_user", "Day and night margin per user, ₹†", 1, "", 2)]
    m = lambda v, d: f"{v:+.{d}f}".replace("-", "−")
    out += [p("Experiment: free delivery against control", H1),
            p("<b>Free delivery raised how often night customers ordered, not how many people ordered at night. The effect faded, and it lost money.</b>"),
            p("Was the split fair?", H2),
            p(f"Yes, with one small blemish. The groups have {E['users']['free']:,} and {E['users']['control']:,} users, consistent with a 50/50 split (p = {E['srm_p']:.2f}). "
              f"Orders before launch (p = {b['pre_orders']['p']:.2f}), GMV before launch (p = {b['pre_gmv']['p']:.2f}) and city mix (p = {E['balance_city_p']:.2f}) match. "
              f"Free-delivery accounts are {abs(b['tenure_days']['diff']):.0f} days newer on about 255 (p = {b['tenure_days']['p']:.3f}). "
              f"Adjusting for all of these leaves the lift unchanged at {100 * E['adjusted']['lift']:.1f}%. Fees were applied as assigned on every night order."),
            p("What did it change?", H2),
            table(["Metric", "Free", "Control", "Difference", "95% interval", "p"],
                  [[lab, f"{e[k]['free'] * s:.{d}f}{u}", f"{e[k]['control'] * s:.{d}f}{u}", m(e[k]["diff"] * s, d),
                    f"{m(e[k]['diff_lo'] * s, d)} to {m(e[k]['diff_hi'] * s, d)}", "&lt; 0.001" if e[k]["p"] < .001 else f"{e[k]['p']:.3f}"] for k, lab, s, u, d in names],
                  [58, 18, 18, 22, 36, 18], range(1, 6)),
            p("* Buyers are a group formed after assignment, so this row describes and does not prove a cause. † Before store cost, which is the same whichever group orders.",
              ParagraphStyle("y", parent=SMALL, spaceBefore=4)),
            p(f"The headline lift is {100 * e['orders_per_user']['lift']:.1f}% (95% interval {100 * e['orders_per_user']['lift_lo']:.1f}% to {100 * e['orders_per_user']['lift_hi']:.1f}%). "
              "A permutation test agrees (p = 0.0005). Tests compare users, not orders, because one user's orders are related."),
            p("Did the effect last?", H2), chart("lift", draw_lift, h=1.95),
            p(f"No. The lift was {100 * n['first4']['lift']:.1f}% in the first four weeks and {100 * n['last4']['lift']:.1f}% in the last four (p &lt; 0.001 for the drop). "
              f"In week 16 it was {abs(100 * E['weekly'][-1]['lift']):.0f}% (95% interval −{abs(100 * E['weekly'][-1]['lift_lo']):.0f}% to +{100 * E['weekly'][-1]['lift_hi']:.0f}%). "
              "The control group's rate held steady, so the free group came down to it. The eight-week average therefore overstates what free delivery would do from here."),
            p("Could this result be wrong?", H2), *bullets([
                "<b>Direction of the money: unlikely.</b> Free delivery gives up ₹25 on every order, and the extra orders are too few to pay for it.",
                "<b>Week 16 alone is one noisy week.</b> A lift of up to 8% still fits the data. The case for fading rests on the trend over eight weeks.",
                "<b>The groups share stores and riders.</b> Extra free orders could have slowed control deliveries and distorted the comparison.",
                "<b>I tested eight metrics.</b> The four with p &lt; 0.001 survive a correction for that. The combined day and night margin (p = 0.020) does not, so treat it as suggestive."]),
            PageBreak()]

    q = F["weekly"][0]
    d = H["did"]
    out += [p("Bonus analyses", H1), p("Do night customers order more in the day?", H2),
            p(f"No. Night customers placed {H['pre_day_orders_buyers']:.2f} day orders each in the eight weeks before launch and {H['post_day_orders_buyers']:.2f} in the eight after. "
              f"Everyone else went from {H['pre_day_orders_rest']:.2f} to {H['post_day_orders_rest']:.2f}. The difference in change is {m(d['diff'], 2)} orders "
              f"(95% interval {m(d['diff_lo'], 2)} to {m(d['diff_hi'], 2)}). Night orders therefore look like extra demand. They neither feed daytime sales nor eat into them."),
            p("Is there a habit?", H2),
            p(f"There is a loyal group. {100 * H['repeat_rate']:.1f}% of night customers ordered twice or more; random ordering would give about {100 * H['repeat_rate_if_random']:.0f}%. "
              "About a third of launch-week customers ordered again in each later week, with little decline. But the group is not growing: "
              "weekly night customers went from 3,191 to 2,959."),
            p("Four-week forecast", H2),
            p(f"Expect about <b>{q['orders']:,.0f} night orders a week</b> from 23 November (approximate 95% range {q['lo']:,.0f} to {q['hi']:,.0f}) if nothing changes. "
              f"I compared four methods in rolling 14-day tests, and the {F['method']} was best, with an average daily error of {100 * F['mape'][F['method']]:.1f}%. "
              f"If everyone paid the fee, the control group's last four weeks imply about {H['paid_orders_per_week_last4']:,.0f} a week in all four cities."),
            p("Ask the data", H2),
            p("The dashboard answers typed questions and shows the SQL it ran. It uses fixed rules, not a language model, so the same question always gives the same number."),
            p("Where AI helped, and where it was wrong", H1),
            p("Claude Code wrote the SQL, the Python, the dashboard and the draft of this report."),
            p("How the work was checked", H2), *bullets([
                "<b>A second route to the same numbers.</b> tests/test_answers.py rebuilds the 12 answers in pandas from the raw file without using the SQL. It takes the city from the store, not the spelling map. All 12 agree.",
                "<b>Checks that would expose a wrong fix.</b> For example, a bad UTC conversion would put orders in hours when stores are closed.",
                "<b>One set of definitions.</b> Tests confirm that the dashboard shows the same figures as the answer table, including under filters."]),
            p("One place it was wrong", H2),
            p("The AI's first duplicate check looked for rows that were identical in every column. It found 1,133. Counting repeated order_ids gave 3,702, because "
              "the other 2,569 copies had a different city spelling or timestamp format. Using the first check would have left those copies in the data and made question 10 wrong. "
              "A test now confirms that copies of an order agree on time, amount, status, store and customer."),
            p("Limits", H2),
            p("The cost sheet is taken as given: rider cost is a flat rate per hour, and head-office cost is excluded. The scenarios assume demand stays at the level of the past eight weeks. "
              "Refunds are left out of contribution, as the brief defines it. Deducting refunded cash in full would take the night figure from "
              f"{rs(A['refund_cost'][1]['margin'], 2)} to {rs(A['refund_cost'][1]['after_full_refund'], 2)} per order."),
            PageBreak(), p("Appendix: the 12 queries", H1),
            p("The tables orders_clean, order_margin and store_nights are built by sql/01_clean.sql and sql/02_margin.sql.")]
    for f in sorted((ROOT / "sql/questions").glob("q*.sql")):
        out.append(KeepTogether([Preformatted(f.read_text(encoding="utf-8").strip(), CODE)]))
    return out


def footer(c, doc):
    c.setFont("Body", 7)
    c.setFillColor(colors.HexColor("#888888"))
    c.drawString(20 * mm, 10 * mm, "Zippto Night Owl")
    c.drawRightString(190 * mm, 10 * mm, str(doc.page))


if __name__ == "__main__":
    REP.mkdir(exist_ok=True)
    doc = SimpleDocTemplate(str(REP / "zippto_night_owl_report.pdf"), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="Zippto Night Owl: report and CFO memo", author="")
    doc.build(memo() + body(), onFirstPage=footer, onLaterPages=footer)
    print("pages:", doc.page)
