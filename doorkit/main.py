"""ASGI entrypoint.

Run the demo:           python -m doorkit
Run with a config:      DOORKIT_CONFIG=doorkit.yaml python -m doorkit
Run with uvicorn:       uvicorn doorkit.main:app
"""
from .config import load_config
from .factory import create_app

app = create_app()


def run() -> None:
    import uvicorn

    cfg = load_config()
    uvicorn.run("doorkit.main:app", host=cfg.host, port=cfg.port, reload=False)


if __name__ == "__main__":
    run()
