# Vision AI – airport analytics demo

Footfall, heatmap, dwell time, queue alerts and number plates (ANPR) from airport cameras, shown on one dashboard. Runs on a Mac with no graphics card.

## Set up once

```
cd demo
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.json config.json
```

## Run

```
cd demo
.venv/bin/python server.py
```

Open http://localhost:8100. The first visit creates the owner account.

Stop it with Ctrl + C.

## Test

```
cd demo
.venv/bin/python -m pytest -q tests
```

The full plan is in `plan.md`.
