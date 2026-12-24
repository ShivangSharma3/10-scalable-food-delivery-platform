from fastapi.testclient import TestClient
from core.main import create_app


def test_cart_to_order(tmp_path):
    with TestClient(create_app(tmp_path/"a.db")) as c:
        assert c.get("/ui/").status_code==200
        assert c.get("/api/account").status_code==401
        c.get("/api/session")
        with c.websocket_connect("/api/live") as ws:
            assert ws.receive_json()["items"]=={}
            assert c.put("/api/cart",json={"item":2,"quantity":1,"revision":0}).status_code==200
            order={"zone":0,"revision":1}
            def checkout():
                return c.post("/api/orders",headers={"Idempotency-Key":"order01"},json=order)
            first=checkout()
            assert first.status_code==202
            assert checkout().json()==first.json()
            assert ws.receive_json()["revision"]>=1
            assert len(c.get("/api/account").json()["orders"])==1
            order["zone"]=2
            assert checkout().status_code==409
        c.cookies.clear()
        c.get("/api/session")
        assert c.delete("/api/orders/"+first.json()["id"]).status_code==409
        assert c.get("/api/account").json()["orders"]==[]


def test_invalid_cart(tmp_path):
    with TestClient(create_app(tmp_path/"b.db")) as c:
        c.get("/api/session")
        assert c.put("/api/cart",json={"item":10,"quantity":1,"revision":0}).status_code==422
        assert "feast_pending_jobs 0" in c.get("/api/metrics").text
