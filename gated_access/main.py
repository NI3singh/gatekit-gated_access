"""ASGI entrypoint.

Run the demo:           python -m gated_access
Run with a config:      GATED_ACCESS_CONFIG=gated-access.yaml python -m gated_access
Run with uvicorn:       uvicorn gated_access.main:app
"""
from .config import load_config
from .factory import create_app

app = create_app()


def run() -> None:
    import uvicorn

    cfg = load_config()
    uvicorn.run("gated_access.main:app", host=cfg.host, port=cfg.port, reload=False)


if __name__ == "__main__":
    run()
