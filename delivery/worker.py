"""Process one due transition atomically. External payment and routing are simulated."""
import json
import os
import time

from .store import Store

COURIERS = ("Aarav", "Meera", "Kabir")


def advance(store):
    with store.transaction() as db:
        now = store.clock()
        row = db.execute("""SELECT o.*,q.attempts FROM outbox q JOIN orders o ON o.id=q.job
                            WHERE q.due<=? ORDER BY q.due,q.rowid LIMIT 1""",(now,)).fetchone()
        if not row:
            return False
        job = row["id"]
        state,payment,courier = row["state"],row["payment"],row["courier"]
        scenario = json.loads(row["request"])["scenario"]
        delay = store.step
        if state == "placed":
            if scenario == "declined":
                state,payment,message = "declined","declined","Payment declined"
            elif scenario == "retry" and row["attempts"] == 0:
                message = "Payment timeout · retry scheduled"
                delay = 2
            else:
                state,payment,message = "paid","paid","Payment approved"
        elif state == "paid":
            if scenario == "rejected":
                state,payment,message = "rejected","refunded","Kitchen unavailable · payment refunded"
            else:
                state,message = "preparing","Kitchen accepted · preparing food"
        elif state == "preparing":
            state,message = "ready","Packed · finding a courier"
        elif state == "ready":
            busy = {r[0] for r in db.execute("SELECT courier FROM orders WHERE state='delivering'")}
            courier = next((name for name in COURIERS if name not in busy),None)
            if not courier:
                db.execute("UPDATE outbox SET due=? WHERE job=?",(now+1,job))
                return True
            state,message = "delivering",courier+" picked up your order"
            delay *= 2
        elif state == "delivering":
            state,message = "delivered","Delivered"
        else:
            raise RuntimeError(f"Unexpected pending state: {state}")
        db.execute("UPDATE orders SET state=?,payment=?,courier=?,changed=? WHERE id=?",
                   (state,payment,courier,now,job))
        db.execute("INSERT INTO events VALUES(?,?,?)",(job,message,now))
        if state in ("delivered","rejected","declined"):
            db.execute("DELETE FROM outbox WHERE job=?",(job,))
        else:
            db.execute("UPDATE outbox SET due=?,attempts=attempts+1 WHERE job=?",(now+delay,job))
        return True


if __name__ == "__main__":
    queue = Store(os.getenv("FOOD_DB","data/food.db"))
    while True:
        if not advance(queue):
            time.sleep(0.4)
