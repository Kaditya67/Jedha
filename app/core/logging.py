import logging
import os
from types import FrameType
from typing import cast

from loguru import logger

LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)


class InterceptHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = cast(FrameType, frame.f_back)
            depth += 1

        logger.opt(
            depth=depth,
            exception=record.exc_info,
            lazy=True,
        ).log(level, record.getMessage())


def setup_logging() -> None:
    logger.remove()

    logger.add(
        f"{LOG_DIR}/app.log",
        level="INFO",
        rotation="10 MB",
        retention="14 days",
        compression="zip",
        enqueue=True,
        backtrace=False,
        diagnose=False,
        format=(
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | "
            "{level:<8} | "
            "{process}:{thread} | "
            "{name}:{function}:{line} - {message}"
        ),
    )

    logger.add(
        f"{LOG_DIR}/error.log",
        level="ERROR",
        rotation="10 MB",
        retention="30 days",
        compression="zip",
        enqueue=True,
        backtrace=True,
        diagnose=True,
        format=(
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | "
            "{level:<8} | "
            "{name}:{function}:{line} - {message}\n{exception}"
        ),
    )

    logger.add(
        f"{LOG_DIR}/debug.log",
        level="DEBUG",
        rotation="5 MB",
        retention="7 days",
        enqueue=True,
        format=("{time:HH:mm:ss} | {level:<8} | {name}:{function}:{line} - {message}"),
    )

    logging.root.handlers = [InterceptHandler()]
    logging.root.setLevel(logging.DEBUG)

    for logger_name in (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "fastapi",
        "sqlalchemy",
    ):
        logging.getLogger(logger_name).handlers = [InterceptHandler()]
        logging.getLogger(logger_name).propagate = False

    logger.add(
        f"{LOG_DIR}/access.log",
        level="INFO",
        filter=lambda record: "uvicorn.access" in record["name"],
        rotation="10 MB",
        retention="7 days",
        enqueue=True,
        format="{time} | {message}",
    )
