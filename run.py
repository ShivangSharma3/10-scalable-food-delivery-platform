"""Launch the web tier and independently sized order worker pool."""
import argparse
import os
import subprocess
import sys

import uvicorn

from delivery.store import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-workers",type=int,choices=range(1,9),default=1)
    parser.add_argument("--order-workers",type=int,choices=range(1,9),default=1)
    args = parser.parse_args()
    Store(os.getenv("FOOD_DB","data/food.db"))
    workers = []
    try:
        for _ in range(args.order_workers):
            workers.append(subprocess.Popen([sys.executable,"-m","delivery.worker"]))
        uvicorn.run("core.main:app",port=8009,workers=args.api_workers,access_log=False)
    finally:
        for worker in workers:
            worker.terminate()
        for worker in workers:
            worker.wait()


if __name__ == "__main__":
    main()
