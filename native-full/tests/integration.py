"""Native API, PostgreSQL, auth and a real empty worker on each OS."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import httpx
import websockets

ROOT=Path(__file__).resolve().parents[2] / "build/package"
sys.path.insert(0,str(ROOT / "apps/api"))
sys.path.insert(0,str(ROOT / "workers/telegram-worker"))
sys.path.insert(0,str(ROOT / "deploy/windows-full"))
import launcher
from database import provision

with tempfile.TemporaryDirectory(prefix="devyn-ci-") as temporary:
    launcher.STATE=Path(temporary)
    config=launcher.new_config("https://dashboard.example.com","https://api.example.com",int(os.environ.get("PGPORT","5432")),18787)
    asyncio.run(provision(config,"postgres",os.environ["PGPASSWORD"]))
    asyncio.run(provision(config,"postgres",os.environ["PGPASSWORD"]))
    environment=launcher.api_env(config)
    environment["PYTHONPATH"]=os.pathsep.join([str(ROOT/"apps/api"),str(ROOT/"workers/telegram-worker")])
    subprocess.run([sys.executable,"-m","alembic","upgrade","head"],cwd=ROOT,env=environment,check=True)
    password="Test-Only-"+secrets.token_hex(16)
    subprocess.run([sys.executable,"-m","app.cli","create-admin","ciadmin","--password-stdin"],
                   cwd=ROOT,env=environment,input=password+"\n",text=True,check=True)
    api=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","18787","--no-proxy-headers"],
                         cwd=ROOT,env=environment)
    worker=None
    try:
        with httpx.Client(base_url="http://127.0.0.1:18787",trust_env=False,timeout=10) as client:
            for _ in range(60):
                try:
                    if client.get("/health/ready").status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(.5)
            else:raise AssertionError("API readiness timed out")
            response=client.post("/api/auth/login",json={"username":"ciadmin","password":password})
            assert response.status_code==200,response.text
            assert "Secure" in response.headers["set-cookie"] and "HttpOnly" in response.headers["set-cookie"]
            cookie=response.headers["set-cookie"].split(";",1)[0]
            csrf=response.json()["csrf_token"]
            headers={"Cookie":cookie,"X-CSRF-Token":csrf,"Origin":"https://dashboard.example.com"}
            created=client.post("/api/workers",headers=headers,json={"name":"ci-native","platform":"windows" if os.name=="nt" else "linux"})
            assert created.status_code in (200,201),created.text
            data=created.json()
            worker_environment=launcher.worker_env(config,data["credential"])
            worker_environment["PYTHONPATH"]=environment["PYTHONPATH"]
            worker=subprocess.Popen([sys.executable,"-m","worker.main","run"],cwd=ROOT,env=worker_environment,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=="nt" else 0)
            for _ in range(60):
                listing=client.get("/api/workers",headers=headers)
                assert listing.status_code==200,listing.text
                if any(w["id"]==data["id"] and w["status"]=="online" for w in listing.json()["items"]):break
                if worker.poll() is not None:raise AssertionError("Worker exited")
                time.sleep(.5)
            else:raise AssertionError("Worker never registered Online")
            async def websocket():
                async with websockets.connect("ws://127.0.0.1:18787/api/ws/events",origin=headers["Origin"],
                    additional_headers={"Cookie":cookie},proxy=None) as ws:
                    hello=json.loads(await asyncio.wait_for(ws.recv(),5))
                    assert hello["type"]=="hello"
            asyncio.run(websocket())
            assert client.post("/api/auth/logout",headers={"Cookie":cookie}).status_code==403
            assert client.post("/api/auth/logout",headers=headers).status_code==204
            print("PASS: PostgreSQL provision + retry, migrations, native API, secure auth, worker Online, WebSocket, CSRF, logout. No Telegram accounts or messages.")
    finally:
        launcher.stop_process(worker)
        api.terminate()
        api.wait(timeout=40)
