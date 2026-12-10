# Mini-Monocle

Mini-Monocle is an educational chaos engineering experiment planner inspired by Netflix's Monocle architecture. It discovers microservice dependencies, flags resilience anti-patterns, and generates prioritized chaos experiment plans.

## Project Architecture

```text
mini-monocle/
├── services/
│   ├── payment.py          # Mock payment FastAPI service
│   ├── recommendation.py   # Mock recommendation FastAPI service
│   └── order.py            # Order FastAPI service & /dependencies metadata endpoint
├── monocle/
│   ├── collector.py        # Fetches service dependency metadata from /dependencies
│   ├── analyzer.py         # Evaluates timeouts, retries, fallbacks, and safety flags
│   ├── generator.py        # Generates candidate failure and latency experiment plans
│   └── prioritizer.py      # Scores and sorts experiments by fault weight and usage
├── main.py                 # Runs the collector -> analyzer -> generator -> prioritizer pipeline
├── requirements.txt
└── .gitignore
```

## Installation

1. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install dependencies:

```powershell
pip install -r requirements.txt
```

## Running the Services

Start the FastAPI services in separate terminals from `mini-monocle/`:

```powershell
python -m uvicorn services.payment:app --port 8001
python -m uvicorn services.recommendation:app --port 8002
python -m uvicorn services.order:app --port 8000
```

## Running the Experiment Planning Pipeline

With the Order service running on port `8000`, run the full collector, analyzer, generator, and prioritizer pipeline:

```powershell
python main.py
```

You can also import and invoke individual stages from `monocle.collector`, `monocle.analyzer`, `monocle.generator`, and `monocle.prioritizer`.

## Scope and Limitations

- This prototype is an educational experiment planner: it inspects declared dependency metadata and generates prioritized chaos experiment plans (`failure` and `latency`), **but does not execute fault injection** against live services.
- Note on current service URLs: `services/order.py` currently references `http://localhost:8002/payment` and `http://localhost:8001~/recommendations` in `/order`, while `/dependencies` declares `payment-service` on port `8001` and `recommendation-service` on port `8002`.

## Team Collaboration & Branch Workflow

```text
main
├── somesh
├── teammate-1
├── teammate-2
└── teammate-3
```

- `main` is the shared, protected integration branch.
- Each contributor develops on their own feature/personal branch (for example, `somesh`, `teammate-1`, `teammate-2`, `teammate-3`).
- Do not push directly to `main`; open pull requests for review before merging stable changes into `main`.
