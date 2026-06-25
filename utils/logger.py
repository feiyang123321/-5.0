"""
统一日志模块 - 班级学情分析系统 v5.0
支持文件日志、控制台输出和 Streamlit 集成
"""

import logging
import os
import sys
import traceback
from datetime import datetime


_logger_initialized = False
LOG_DIR = None


def setup_logger(name: str = "xqfx", log_dir: str = None, level: int = logging.DEBUG) -> logging.Logger:
    """初始化统一日志记录器（幂等，多次调用只生效一次）"""
    global _logger_initialized, LOG_DIR

    logger = logging.getLogger(name)

    if log_dir is None:
        from pathlib import Path
        log_dir = str(Path(__file__).resolve().parent.parent / "data" / "logs")
    LOG_DIR = log_dir

    if _logger_initialized:
        return logger

    logger.setLevel(level)
    os.makedirs(log_dir, exist_ok=True)

    log_file = os.path.join(log_dir, f"{datetime.now():%Y-%m-%d}.log")
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.WARNING)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(module)s:%(lineno)d %(funcName)s: %(message)s"
    ))

    ch = logging.StreamHandler(sys.stderr)
    ch.setLevel(logging.ERROR)
    ch.setFormatter(logging.Formatter(
        "[%(levelname)s] %(module)s: %(message)s"
    ))

    logger.addHandler(fh)
    logger.addHandler(ch)

    _logger_initialized = True
    return logger


def get_logger(name: str = "xqfx") -> logging.Logger:
    """获取日志记录器实例（未初始化时自动 setup）"""
    global _logger_initialized
    if not _logger_initialized:
        setup_logger(name)
    return logging.getLogger(name)


def log_exception(logger: logging.Logger, msg: str = ""):
    """记录异常和完整调用栈"""
    logger.warning(f"{msg}\n{traceback.format_exc()}")
