from concurrent.futures import ThreadPoolExecutor

import pytest

from delivery.catalog import CartChange, Checkout, Conflict
from delivery.store import Store
from delivery.worker import advance


@pytest.fixture
def lab(tmp_path):
    now = [100]
    return Store(tmp_path/"orders.db",lambda:now[0],1),now


def place(store,owner="a",scenario="success"):
    store.change(owner,CartChange(item=0,quantity=2,revision=0))
    return store.checkout(owner,"key",Checkout(zone=1,scenario=scenario,revision=1))


@pytest.mark.parametrize("scenario,expected,payment",[
    ("success","delivered","paid"),("retry","delivered","paid"),
    ("declined","declined","declined"),("rejected","rejected","refunded")])
def test_lifecycle(lab,scenario,expected,payment):
    store,now = lab
    place(store,scenario=scenario)
    for _ in range(10):
        now[0] += 3
        advance(store)
    order = store.snapshot("a")["orders"][0]
    assert (order["state"],order["payment"],order["total"]) == (expected,payment,747)
    assert not advance(store)
    if scenario=="retry":
        assert sum("retry" in e["message"] for e in order["events"]) == 1


def test_cancel_after_payment(lab):
    store,now = lab
    job = place(store)
    now[0]+=1
    advance(store)
    store.cancel("a",job)
    store.cancel("a",job)
    assert store.snapshot("a")["orders"][0]["payment"] == "refunded"
    now[0]+=30
    assert not advance(store)


def test_cart_constraints(lab):
    store,_ = lab
    store.change("a",CartChange(item=1,quantity=1,revision=0))
    for item,revision in [(5,1),(1,0)]:
        with pytest.raises(Conflict):
            store.change("a",CartChange(item=item,quantity=1,revision=revision))


def test_retry_after_restart(lab):
    store,now = lab
    job = place(store)
    restarted = Store(store.path,lambda:now[0],1)
    assert restarted.checkout("a","key",Checkout(zone=1,revision=1)) == job
    now[0]+=1
    assert advance(restarted)


def test_worker_contention(lab):
    store,now = lab
    for owner in "abcd":
        place(store,owner)
    with ThreadPoolExecutor(5) as executor:
        for _ in range(4):
            now[0]+=1
            list(executor.map(advance,[store]*6))
    orders=[store.snapshot(user)["orders"][0] for user in "abcd"]
    assert len({o["courier"] for o in orders if o["courier"]})==3
    assert sum(o["state"]=="ready" for o in orders)==1
    for _ in range(6):
        now[0]+=1
        while advance(store):
            pass
    assert all(store.snapshot(user)["orders"][0]["state"]=="delivered" for user in "abcd")
