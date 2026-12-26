# Zippto Night Owl: are late-night orders making or losing money?

Zippto launched midnight to 4 AM grocery delivery in four cities and waived the delivery fee for a random half of users. This repo cleans 16 weeks of orders, works out the margin on each one, reads the experiment and recommends what to do next.

**Answer: nights lose ₹21.52 per order, while day orders earn ₹97.17.** End free delivery, pause nights in Gurugram and Hyderabad, and run a four-week paid trial in Bengaluru and Mumbai.

- **Report and one-page CFO memo:** [report/zippto_night_owl_report.pdf](report/zippto_night_owl_report.pdf)
- **The 12 answers with their queries:** [outputs/answers.md](outputs/answers.md)

## What the data shows

| | Night | Day |
|---|---|---|
| Orders since launch | 29,343 | 144,383 |
| Average order value | ₹475.08 | ₹575.30 |
| Contribution per order | −₹21.52 | ₹97.17 |
| Refund rate | 2.72% | 1.81% |

- **Too few orders share each store's nightly cost.** With the ₹25 fee, a store needs about 37 orders a night to break even. Gurugram and Hyderabad get 21.
- **Free delivery raised night orders per user by 14.9%** (95% interval 10.1% to 19.8%), but the lift fell from 37% in the first week to zero in the eighth.
- **Refunds are outside these margins,** as the brief defines them. The report shows what happens when they are included.

## Run it

Needs Python 3.11 or newer.

```bash
pip install -r requirements-dev.txt
python src/pipeline.py     # downloads the data, cleans it, answers the 12 questions
python src/analysis.py     # experiment, scenarios, habit and forecast
python src/report.py       # builds the PDF
python -m pytest tests     # rebuilds the answers a second way and checks the dashboard
streamlit run streamlit_app.py
```

The dashboard alone needs only `requirements.txt`, because the cleaned data is in the repo.

## Where things are

| Path | What it holds |
|---|---|
| `sql/01_clean.sql` | Types, city names, UTC to IST, duplicates, refunds, test orders |
| `sql/02_margin.sql` | Contribution margin for each order, with night store cost |
| `sql/questions/` | One query per business question |
| `src/analysis.py` | Experiment statistics, city scenarios, repeat behaviour, forecast |
| `src/metrics.py` | Metric definitions shared by the dashboard and the "ask the data" tab |
| `streamlit_app.py` | The dashboard |
| `tests/` | An independent pandas rebuild of the 12 answers, plus dashboard tests |

## Definitions

- **Night:** orders placed from 00:00 up to 04:00 IST. **Since launch:** from 28 September 2026.
- **Net revenue:** 22% of (GMV − discount), plus the delivery fee.
- **Contribution:** net revenue minus rider cost, ₹7 packaging and, at night, a share of the ₹2,300 store cost for that store and night.
- **Refunds** take the date and time of the order they belong to.

Built with Claude Code. The report explains how its work was checked and one place it was wrong.
