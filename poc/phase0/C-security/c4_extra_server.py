import json, socket, threading, time
from types import SimpleNamespace
import uvicorn
from apps.core.neral_core.web_surface import create_app
apps=[]
def free():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
def start(instance):
    port=free(); core=SimpleNamespace(descriptor=SimpleNamespace(instance_id=instance), port=port)
    app=create_app(core); server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,log_level="warning",lifespan="off"))
    threading.Thread(target=server.run,daemon=True).start()
    for _ in range(100):
        if server.started: break
        time.sleep(0.05)
    nonce=core._c_nonces.issue(instance,port)
    return {"instance":instance,"port":port,"url":f"http://{instance}.localhost:{port}/bootstrap#n={nonce}","origin":f"http://{instance}.localhost:{port}"}
a=start("c4a"); b=start("c4b"); a2=start("c4a")
print(json.dumps({"a":a,"b":b,"a2":a2,"evil_port":a["port"]}),flush=True)
time.sleep(90)
