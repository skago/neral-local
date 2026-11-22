import json, socket, threading, time
from types import SimpleNamespace
import uvicorn
from apps.core.neral_core.web_surface import create_app
s=socket.socket(); s.bind(("127.0.0.1",0)); port=s.getsockname()[1]; s.close()
core=SimpleNamespace(descriptor=SimpleNamespace(instance_id="c4"), port=port)
app=create_app(core)
server=uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
threading.Thread(target=server.run, daemon=True).start()
for _ in range(100):
    if server.started: break
    time.sleep(0.05)
urls=[]
for _ in range(3):
    nonce=core._c_nonces.issue("c4", port); urls.append(f"http://c4.localhost:{port}/bootstrap#n={nonce}")
print(json.dumps({"urls":urls,"origin":f"http://c4.localhost:{port}","port":port}), flush=True)
time.sleep(90)
