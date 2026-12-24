"""Replay concurrent checkout retries in a disposable database."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from delivery.catalog import CartChange, Checkout
from delivery.store import Store


def main():
    with TemporaryDirectory() as folder:
        store = Store(Path(folder)/"test.db")
        for i in range(100):
            store.change(str(i),CartChange(item=i%9,quantity=1,revision=0))

        def submit(i):
            return store.checkout(str(i%100),"same-token",Checkout(zone=1,revision=1))

        start = perf_counter()
        with ThreadPoolExecutor(16) as pool:
            unique = set(pool.map(submit,range(1000)))
        with store.transaction(False) as db:
            orders = db.execute("SELECT count(*) FROM orders").fetchone()[0]
            pending = db.execute("SELECT count(*) FROM outbox").fetchone()[0]
        print(f"1,000 submissions · {orders} orders · {pending} pending jobs · {perf_counter()-start:.2f}s")
        if len(unique)!=100 or orders!=100 or pending!=100:
            raise SystemExit("Deduplication failed")


if __name__=="__main__":
    main()
