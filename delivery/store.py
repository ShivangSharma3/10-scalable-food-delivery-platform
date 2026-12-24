import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .catalog import Conflict, DISHES, FEES


class Store:
    def __init__(self, path, clock=time.time, step=6):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.clock = clock
        self.step = step
        with sqlite3.connect(self.path, timeout=15) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS carts (
                  owner TEXT PRIMARY KEY, revision INTEGER, items TEXT);
                CREATE TABLE IF NOT EXISTS orders (
                  id TEXT PRIMARY KEY, owner TEXT, token TEXT, request TEXT, items TEXT,
                  restaurant INTEGER, zone INTEGER, total INTEGER, fee INTEGER,
                  state TEXT, payment TEXT, courier TEXT, created REAL, changed REAL,
                  UNIQUE(owner,token));
                CREATE INDEX IF NOT EXISTS history ON orders(owner,created);
                CREATE UNIQUE INDEX IF NOT EXISTS busy ON orders(courier)
                  WHERE state='delivering';
                CREATE TABLE IF NOT EXISTS outbox (
                  job TEXT PRIMARY KEY, due REAL, attempts INTEGER DEFAULT 0);
                CREATE INDEX IF NOT EXISTS ready ON outbox(due);
                CREATE TABLE IF NOT EXISTS events (
                  job TEXT, message TEXT, created REAL);
                CREATE INDEX IF NOT EXISTS timeline ON events(job);
            """)

    @contextmanager
    def transaction(self, write=True):
        db = sqlite3.connect(self.path,timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    @staticmethod
    def cart(db, owner):
        row = db.execute("SELECT * FROM carts WHERE owner=?", (owner,)).fetchone()
        return (json.loads(row["items"]),row["revision"]) if row else ({},0)

    def change(self, owner, change):
        with self.transaction() as db:
            items, revision = self.cart(db,owner)
            if revision != change.revision:
                raise Conflict("Cart changed in another tab. Review it and try again.")
            if change.quantity:
                if items and int(next(iter(items)))//3 != change.item//3:
                    raise Conflict("Finish or empty your current cart before switching kitchens.")
                items[str(change.item)] = change.quantity
            else:
                items.pop(str(change.item),None)
            db.execute("INSERT OR REPLACE INTO carts VALUES(?,?,?)",(owner,revision+1,json.dumps(items)))

    def checkout(self, owner, token, request):
        payload = request.model_dump_json()
        with self.transaction() as db:
            old = db.execute("SELECT id,request FROM orders WHERE owner=? AND token=?", (owner,token)).fetchone()
            if old:
                if old["request"] != payload:
                    raise Conflict("Checkout key already used with different settings.")
                return old["id"]
            items, revision = self.cart(db,owner)
            if revision != request.revision or not items:
                raise Conflict("Check the latest cart before placing an order.")
            restaurant = int(next(iter(items)))//3
            fee = FEES[restaurant][request.zone]
            total = fee + sum(DISHES[int(k)]["price"]*v for k,v in items.items())
            lines = [dict(name=DISHES[int(k)]["name"],quantity=v,price=DISHES[int(k)]["price"])
                     for k,v in items.items()]
            job, now = uuid4().hex,self.clock()
            db.execute("""INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,'placed','pending',NULL,?,?)""",
                       (job,owner,token,payload,json.dumps(lines),restaurant,request.zone,total,fee,now,now))
            db.execute("INSERT INTO outbox(job,due) VALUES(?,?)",(job,now+self.step))
            db.execute("INSERT INTO events VALUES(?,?,?)",(job,"Order placed",now))
            db.execute("UPDATE carts SET revision=revision+1,items='{}' WHERE owner=?",(owner,))
            return job

    def cancel(self, owner, job):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM orders WHERE owner=? AND id=?", (owner,job)).fetchone()
            if not row:
                raise Conflict("Order unavailable.")
            if row["state"] == "cancelled":
                return
            if row["state"] not in ("placed","paid","preparing","ready"):
                raise Conflict("Cancellation is unavailable after dispatch or closure.")
            payment = "refunded" if row["payment"] == "paid" else "void"
            now = self.clock()
            db.execute("UPDATE orders SET state='cancelled',payment=?,changed=? WHERE id=?",(payment,now,job))
            db.execute("DELETE FROM outbox WHERE job=?",(job,))
            db.execute("INSERT INTO events VALUES(?,?,?)",(job,"Cancelled · "+payment,now))

    def snapshot(self, owner):
        with self.transaction(False) as db:
            items,revision = self.cart(db,owner)
            orders = []
            for row in db.execute("""SELECT id,items,restaurant,zone,total,fee,state,payment,courier,created,changed
                                  FROM orders WHERE owner=? ORDER BY created DESC,rowid DESC LIMIT 20""",(owner,)):
                order = dict(row)
                order["items"] = json.loads(row["items"])
                order["events"] = [dict(e) for e in db.execute(
                    "SELECT message,created FROM events WHERE job=? ORDER BY rowid",(row["id"],))]
                orders.append(order)
            return {"items":items,"revision":revision,"orders":orders,"step":self.step}

    def metrics(self):
        with self.transaction(False) as db:
            states = dict(db.execute("SELECT state,count(*) FROM orders GROUP BY state"))
            lines = ['# TYPE feast_orders gauge']
            for state,count in states.items():
                lines.append(f'feast_orders{{state="{state}"}} {count}')
            depth = db.execute("SELECT count(*) FROM outbox").fetchone()[0]
            return "\n".join(lines+[f"feast_pending_jobs {depth}"])+"\n"
