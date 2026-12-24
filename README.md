# Feast · Food delivery platform

Explore three Delhi kitchens, search nine sample dishes, build a cart and follow a simulated order from checkout to delivery. The storefront includes payment retries, restaurant rejection, refunds, courier assignment and a live event timeline. All restaurants, prices and couriers are fictional. The menu uses AI-generated food photography stored locally.

## Run locally

Use Python 3.11 or newer from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python run.py
```

Open [Feast](http://127.0.0.1:8009/ui/) or [Swagger UI](http://127.0.0.1:8009/docs). Use Ctrl+C to stop the processes. Local data persists in data/food.db. The browser cookie identifies your cart and recent orders. Keep the same browser profile and hostname to return to them.

## Try the lifecycle

1. Choose a delivery area. Search by cuisine, restaurant or dish. Use the vegetarian filter if desired.
2. Add dishes from one kitchen. Adjust quantities with the bag controls. The server calculates totals in whole rupees from its catalog and delivery zone table.
3. Select a simulation in the bag and choose Place order. The My orders page receives changes over a WebSocket. A normal order takes around 36–40 seconds in an idle lab.
4. Cancel before pickup to see a pending payment voided or an approved payment refunded. Try a rejection and a timeout in separate checkouts.

| Simulation | Expected outcome |
| --- | --- |
| Successful delivery | Payment, preparation, packing, dispatch and delivery |
| Payment timeout + retry | An event records the timeout. A later attempt succeeds on the same order. |
| Payment declined | The order closes before the kitchen starts. |
| Kitchen unavailable + refund | An approved payment becomes refunded. |

No external payments, location services or real orders are involved. The route indicator interpolates simulated travel time.

## Architecture

```mermaid
flowchart LR
  UI[Browser] -->|HTTP| API[FastAPI processes]
  API -->|WebSocket updates| UI
  API --> DB[(SQLite WAL)]
  DB --> Jobs[Due order jobs]
  Jobs --> Workers[Order worker processes]
  Workers -->|Status, payment, assignment and events| DB
```

The transaction that creates an order also clears the cart and inserts a durable job. Each worker processes one due transition in a short transaction. Committed state survives restarts. A partial unique index prevents simultaneous assignment of one courier to two active deliveries.

## Scaling experiments

Start with `python run.py --api-workers 2 --order-workers 3` to vary web and job concurrency on one machine. Alternatively run `docker compose up --build --scale worker=3`. Compose shares one local data volume. An isolated API process requires a running order worker for progress.

SQLite serializes writes. Scaling the number of processes does not remove this limit. Each socket checks its owner's state every 800 ms and sends only changed snapshots. At higher traffic, benchmark contention and move to a shared transactional database, targeted notifications and independent queue consumers. This is a local teaching environment with an anonymous buyer cookie.

## API

| Route | Purpose |
| --- | --- |
| GET /api/session | Initialize the buyer cookie and load the catalog |
| GET /api/account | Load the current cart revision and 20 most recent orders |
| PUT /api/cart | Set an item's quantity using the expected cart revision |
| POST /api/orders | Submit a zone, simulation and revision with an Idempotency-Key header |
| DELETE /api/orders/{id} | Cancel an eligible order owned by this browser |
| WebSocket /api/live | Receive updated cart and order snapshots |
| GET /api/metrics | Prometheus-format order counts and pending work |

## Project structure

| Path | Responsibility |
| --- | --- |
| core/main.py and run.py | Application lifecycle and process launcher |
| delivery/catalog.py | Menu, fees, zones and validation |
| delivery/api.py | HTTP, buyer sessions and WebSockets |
| delivery/store.py | Cart revisions, checkout, order history and cancellation |
| delivery/worker.py | Payment simulation, compensation, dispatch and delivery |
| frontend/ | Independent HTML, CSS, browser JavaScript and image assets |
| tests/unit/ and tests/integration/ | Transaction and API checks |
| benchmarks/checkout.py | Concurrent checkout retry experiment |

## Verify

```bash
python -m pytest -q
python -m benchmarks.checkout
```

The benchmark submits 1,000 checkout calls from 16 threads for 100 distinct carts using a disposable database. It checks that exactly 100 orders and 100 pending jobs exist. This measures retry deduplication at the transaction layer. HTTP latency and delivery throughput are separate measurements.
