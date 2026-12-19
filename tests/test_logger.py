
import logging
import pytest

from src.infrastructure.logger import LoggerManager


@pytest.fixture
def logger_manager(tmp_path):
    manager = LoggerManager(
        log_dir=tmp_path,
        level="DEBUG",
    )

    yield manager

    manager.close()


def test_create_logger(logger_manager):
    logger = logger_manager.get_logger("test_logger")

    assert logger.name == "test_logger"
    assert logger.level == logging.DEBUG


def test_logger_caching(logger_manager):
    first = logger_manager.get_logger("test_logger")
    second = logger_manager.get_logger("test_logger")

    assert first is second

    console_handlers = [
        handler for handler in first.handlers
        if type(handler) is logging.StreamHandler
    ]

    file_handlers = [
        handler for handler in first.handlers
        if isinstance(handler, logging.handlers.RotatingFileHandler)
    ]

    assert len(console_handlers) == 1
    assert len(file_handlers) == 1



def test_console_only(tmp_path):
    manager = LoggerManager(
        log_dir=tmp_path,
        console=True,
        file_logging=False,
    )

    logger = manager.get_logger("console_test")

    assert len(logger.handlers) == 1

    manager.close()


def test_file_logging(logger_manager, tmp_path):
    logger = logger_manager.get_logger("file_test")

    logger.info("Test log message")

    logger_manager.close()

    log_files = list(tmp_path.glob("file_test_*.log"))

    assert len(log_files) == 1

    content = log_files[0].read_text(encoding="utf-8")

    assert "Test log message" in content


def test_context_logger(logger_manager, tmp_path):
    logger = logger_manager.get_context_logger(
        "context_test",
        client_id="bot_01",
        team_id="team_01",
    )

    logger.info("Client initialized")

    logger_manager.close()

    log_files = list(tmp_path.glob("context_test_*.log"))
    content = log_files[0].read_text(encoding="utf-8")

    assert "client_id=bot_01" in content
    assert "team_id=team_01" in content
    assert "Client initialized" in content


def test_invalid_log_level():
    with pytest.raises(ValueError):
        LoggerManager(level="INVALID")


def test_close_logger(logger_manager):
    logger_manager.get_logger("close_test")

    logger_manager.close()

    assert logger_manager._loggers == {}


def test_debug_level(logger_manager):
    logger = logger_manager.get_logger("debug_test")

    assert logger.isEnabledFor(logging.DEBUG)


def test_warning_level(tmp_path):
    manager = LoggerManager(
        log_dir=tmp_path,
        level="WARNING",
        console=False,
        file_logging=False,
    )

    logger = manager.get_logger("warning_test")

    assert not logger.isEnabledFor(logging.INFO)
    assert logger.isEnabledFor(logging.WARNING)

    manager.close()
