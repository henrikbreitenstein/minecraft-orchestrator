

import logging
import logging.handlers
from pathlib import Path
from datetime import datetime


DEFAULT_LOG_FORMAT = (
    "%(asctime)s | %(levelname)-8s | "
    "%(name)s | %(message)s"
)

DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class ContextLogger(logging.LoggerAdapter):
    """Logger adapter that adds contextual information."""

    def process(self, msg, kwargs):
        context = self.extra

        if context:
            details = " ".join(
                f"{key}={value}"
                for key, value in context.items()
            )
            msg = f"[{details}] {msg}"

        return msg, kwargs


class LoggerManager:
    """Creates and manages application loggers."""

    def __init__(
        self,
        log_dir: str | Path = "logs",
        level: str = "INFO",
        console: bool = True,
        file_logging: bool = True,
    ):
        self.log_dir = Path(log_dir)
        self.level = self._parse_level(level)
        self.console = console
        self.file_logging = file_logging

        self._loggers: dict[str, logging.Logger] = {}

    @staticmethod
    def _parse_level(level: str) -> int:
        """Convert a log-level name into a logging constant."""

        numeric_level = logging.getLevelNamesMapping().get(
            level.upper()
        )

        if not isinstance(numeric_level, int):
            raise ValueError(f"Invalid log level: {level}")

        return numeric_level

    def get_logger(self, name: str) -> logging.Logger:
        """Create or retrieve a configured logger."""

        if name in self._loggers:
            return self._loggers[name]

        logger = logging.getLogger(name)
        logger.setLevel(self.level)
        logger.propagate = False

        formatter = logging.Formatter(
            DEFAULT_LOG_FORMAT,
            datefmt=DEFAULT_DATE_FORMAT,
        )

        if self.console:
            console_handler = logging.StreamHandler()
            console_handler.setFormatter(formatter)
            console_handler.setLevel(self.level)
            logger.addHandler(console_handler)

        if self.file_logging:
            self.log_dir.mkdir(parents=True, exist_ok=True)

            session_id = datetime.now().strftime(
                "%Y%m%d_%H%M%S_%f"
            )

            file_path = self.log_dir / (
                f"{name}_{session_id}.log"
            )

            file_handler = logging.handlers.RotatingFileHandler(
                file_path,
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )

            file_handler.setFormatter(formatter)
            file_handler.setLevel(self.level)
            logger.addHandler(file_handler)

        self._loggers[name] = logger

        return logger

    def get_context_logger(
        self,
        name: str,
        **context,
    ) -> ContextLogger:
        """Create a logger with additional context."""

        return ContextLogger(
            self.get_logger(name),
            context,
        )

    def close(self) -> None:
        """Flush and close all managed loggers."""

        for logger in self._loggers.values():
            for handler in logger.handlers[:]:
                handler.flush()
                handler.close()
                logger.removeHandler(handler)

        self._loggers.clear()
