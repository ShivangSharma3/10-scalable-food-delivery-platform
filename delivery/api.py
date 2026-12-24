import asyncio
from contextlib import suppress
from hashlib import sha256
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from .catalog import CartChange, Checkout, DISHES, FEES, RESTAURANTS, ZONES

router = APIRouter(prefix="/api")


def buyer(request: Request):
    cookie = request.cookies.get("feast_session")
    if not cookie:
        raise HTTPException(401,"Initialize a session first")
    return sha256(cookie.encode()).hexdigest()


@router.get("/session")
def session(request: Request, response: Response):
    if not request.cookies.get("feast_session"):
        response.set_cookie("feast_session",secrets.token_urlsafe(32),httponly=True,
                            samesite="strict",max_age=2592000)
    response.headers["Cache-Control"] = "no-store"
    return {"restaurants":RESTAURANTS,"dishes":DISHES,"zones":ZONES,"fees":FEES}


@router.get("/account")
def account(request: Request, owner=Depends(buyer)):
    return request.app.state.store.snapshot(owner)


@router.put("/cart")
def cart(request: Request, change: CartChange, owner=Depends(buyer)):
    request.app.state.store.change(owner,change)
    return request.app.state.store.snapshot(owner)


@router.post("/orders",status_code=202)
def checkout(request: Request, data: Checkout,
             token: Annotated[str,Header(alias="Idempotency-Key",min_length=1,max_length=128)],
             owner=Depends(buyer)):
    return {"id":request.app.state.store.checkout(owner,token,data)}


@router.delete("/orders/{order_id}")
def cancel(request: Request, order_id: str, owner=Depends(buyer)):
    request.app.state.store.cancel(owner,order_id)
    return {"state":"cancelled"}


@router.get("/metrics")
def metrics(request: Request):
    return Response(request.app.state.store.metrics(),media_type="text/plain; version=0.0.4")


@router.websocket("/live")
async def live(ws: WebSocket):
    cookie = ws.cookies.get("feast_session")
    if not cookie:
        await ws.close(code=1008)
        return
    owner = sha256(cookie.encode()).hexdigest()
    await ws.accept()
    previous = None
    closed = asyncio.create_task(ws.receive_text())
    try:
        while not closed.done():
            snapshot = await run_in_threadpool(ws.app.state.store.snapshot,owner)
            if snapshot != previous:
                await ws.send_json(snapshot)
                previous = snapshot
            await asyncio.wait([closed],timeout=0.8)
    except WebSocketDisconnect:
        pass
    finally:
        closed.cancel()
        with suppress(asyncio.CancelledError,WebSocketDisconnect):
            await closed
