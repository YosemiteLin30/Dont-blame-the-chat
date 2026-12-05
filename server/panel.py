"""FastAPI app.

Streamer-only control panel:  GET /  ,  /api/... ,  WebSocket /ws  (full state incl. the player's room).
Public stream page (OBS):     GET /viewer , WebSocket /ws/viewer  (read-only, viewer_snapshot only).
"""
import asyncio
import json
from pathlib import Path
from typing import List, Optional, Union

from fastapi import Body, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from chat.commands import make_arg
from game.db import SessionDB
from game.events import COMMANDS

PANEL_HTML = (Path(__file__).parent / "panel.html").read_text(encoding="utf-8")
VIEWER_HTML = (Path(__file__).parent / "viewer.html").read_text(encoding="utf-8")
PUSH_INTERVAL = 0.25
VIEWER_PUSH_INTERVAL = 0.1      # ~10 Hz to the stream page


def _submit_panel(bridge, name, args):
    """Queue a command from the panel. Returns (ok, message)."""
    if name not in COMMANDS:
        return False, "Unknown command"
    if args is not None and not isinstance(args, list):
        args = [args]
    try:
        arg = make_arg(name, args or [])
    except ValueError as exc:
        return False, str(exc) or "Bad arguments"
    return bridge.submit("panel", "streamer", name, arg), ""


def create_app(bridge, db_path=None):
    app = FastAPI(title="Don't Blame the Chat - control panel")

    @app.get("/", response_class=HTMLResponse)
    def index():
        return PANEL_HTML

    @app.get("/viewer", response_class=HTMLResponse)
    def viewer():
        return VIEWER_HTML

    @app.get("/api/state")
    def state():
        return bridge.state()

    @app.post("/api/command/{name}")
    def command(name: str, args: Optional[List[Union[int, str]]] = Body(default=None, embed=True)):
        """Optional JSON body {"args": [...]}: lock [room], swap [A, B], move [B]."""
        ok, message = _submit_panel(bridge, name, args)
        return {"ok": ok} if ok else {"ok": False, "message": message or "Rejected"}

    @app.post("/api/restart")
    def restart():
        bridge.restart()
        return {"ok": True}

    @app.get("/api/history")
    def history():
        return SessionDB.read_recent(db_path, 10) if db_path else []

    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        await socket.accept()

        async def sender():
            while True:
                await socket.send_text(json.dumps(bridge.state()))
                await asyncio.sleep(PUSH_INTERVAL)

        task = asyncio.create_task(sender())
        try:
            while True:
                msg = json.loads(await socket.receive_text())
                cmd = msg.get("cmd") if isinstance(msg, dict) else None
                if cmd == "restart":
                    bridge.restart()
                elif cmd in COMMANDS:
                    _submit_panel(bridge, cmd, msg.get("args"))
        except (WebSocketDisconnect, ValueError):
            pass
        finally:
            task.cancel()

    @app.websocket("/ws/viewer")
    async def ws_viewer(socket: WebSocket):
        """Read-only stream feed: pushes viewer_state(), ignores everything it receives."""
        await socket.accept()

        async def sender():
            while True:
                await socket.send_text(json.dumps(bridge.viewer_state()))
                await asyncio.sleep(VIEWER_PUSH_INTERVAL)

        task = asyncio.create_task(sender())
        try:
            while True:
                msg = await socket.receive()    # text or bytes: discarded, the stream page cannot send commands
                if msg.get("type") == "websocket.disconnect":
                    break
        except WebSocketDisconnect:
            pass
        finally:
            task.cancel()

    return app
