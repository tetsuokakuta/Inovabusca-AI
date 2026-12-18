import argparse, logging
from . import pipeline, db
p = argparse.ArgumentParser(prog="radar")
p.add_argument("cmd", choices=["run", "serve", "init", "robo"]); p.add_argument("--only", nargs="*"); p.add_argument("--estado", default="../dados/editais-robo.json"); p.add_argument("--port", type=int, default=8000)
a = p.parse_args(); logging.basicConfig(level=logging.INFO)
if a.cmd == "init": db.init()
elif a.cmd == "run": print(pipeline.run_all(a.only))
elif a.cmd == "robo":
    from . import estado; print(estado.rodar(a.estado, a.only))
else:
    import uvicorn; uvicorn.run("radar.api:app", host="0.0.0.0", port=a.port)
