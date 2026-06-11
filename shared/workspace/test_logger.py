"""logger 模块的单元测试。"""

import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from logger import LogContext, get_logger, setup_logger


class TestSetupLogger(unittest.TestCase):
    """测试 setup_logger 函数。"""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        # 清理 logger handlers
        for name in ["test_basic", "test_no_console", "test_custom"]:
            logger = logging.getLogger(name)
            logger.handlers.clear()

    def test_basic_setup(self):
        logger = setup_logger("test_basic", log_dir=self.temp_dir)
        self.assertEqual(logger.name, "test_basic")
        self.assertEqual(logger.level, logging.INFO)
        self.assertTrue(len(logger.handlers) > 0)

    def test_no_duplicate_handlers(self):
        logger1 = setup_logger("test_basic", log_dir=self.temp_dir)
        handler_count = len(logger1.handlers)
        logger2 = setup_logger("test_basic", log_dir=self.temp_dir)
        self.assertEqual(len(logger2.handlers), handler_count)

    def test_console_output_disabled(self):
        logger = setup_logger(
            "test_no_console",
            log_dir=self.temp_dir,
            console_output=False,
        )
        stream_handlers = [
            h for h in logger.handlers
            if isinstance(h, logging.StreamHandler)
            and not isinstance(h, logging.handlers.RotatingFileHandler)
        ]
        self.assertEqual(len(stream_handlers), 0)

    def test_log_file_created(self):
        setup_logger("test_basic", log_dir=self.temp_dir)
        logger = logging.getLogger("test_basic")
        logger.info("test message")
        log_file = Path(self.temp_dir) / "test_basic.log"
        self.assertTrue(log_file.exists())

    def test_custom_level(self):
        logger = setup_logger(
            "test_custom",
            level=logging.DEBUG,
            log_dir=self.temp_dir,
        )
        self.assertEqual(logger.level, logging.DEBUG)


class TestGetLogger(unittest.TestCase):
    """测试 get_logger 函数。"""

    def test_get_existing_logger(self):
        temp_dir = tempfile.mkdtemp()
        try:
            original = setup_logger("test_get", log_dir=temp_dir)
            retrieved = get_logger("test_get")
            self.assertIs(original, retrieved)
        finally:
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)
            logging.getLogger("test_get").handlers.clear()

    def test_get_new_logger(self):
        logger = get_logger("test_new_logger")
        self.assertEqual(logger.name, "test_new_logger")
        self.assertTrue(len(logger.handlers) > 0)
        logging.getLogger("test_new_logger").handlers.clear()


class TestLogContext(unittest.TestCase):
    """测试 LogContext 上下文管理器。"""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.logger = setup_logger("test_ctx", log_dir=self.temp_dir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        self.logger.handlers.clear()

    def test_context_success(self):
        with self.assertLogs("test_ctx", level="INFO") as cm:
            with LogContext(self.logger, "测试操作"):
                pass
        self.assertTrue(any("开始: 测试操作" in msg for msg in cm.output))
        self.assertTrue(any("完成: 测试操作" in msg for msg in cm.output))

    def test_context_failure(self):
        with self.assertLogs("test_ctx", level="ERROR") as cm:
            with self.assertRaises(ValueError):
                with LogContext(self.logger, "失败操作"):
                    raise ValueError("test error")
        self.assertTrue(any("失败: 失败操作" in msg for msg in cm.output))


if __name__ == "__main__":
    unittest.main()
