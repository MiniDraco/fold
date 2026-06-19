"""`fold-coordinator` entrypoint."""
from __future__ import annotations

import uvicorn

from .. import config


def main() -> None:
    print(f"Fold coordinator -> http://{config.HOST}:{config.PORT}  (db: {config.DB_PATH})")
    uvicorn.run("fold.coordinator.app:app", host=config.HOST, port=config.PORT,
                log_level="info")


if __name__ == "__main__":
    main()
