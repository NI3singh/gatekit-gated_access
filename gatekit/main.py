"""ASGI entrypoint.

Run the demo:           python -m gatekit
Run with a config:      GATEKIT_CONFIG=gatekit.yaml python -m gatekit
Run with uvicorn:       uvicorn gatekit.main:app
"""
from .config import load_config
from .factory import create_app

app = create_app()


def run() -> None:
    import uvicorn

    cfg = load_config()
    uvicorn.run("gatekit.main:app", host=cfg.host, port=cfg.port, reload=False)


if __name__ == "__main__":
    run()
