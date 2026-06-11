"""日志模块使用示例。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from logger import LogContext, get_logger, setup_logger


def main():
    # 基本用法
    logger = setup_logger("my_app", level="DEBUG")
    logger.debug("调试信息")
    logger.info("应用启动")
    logger.warning("警告示例")
    logger.error("错误示例")

    # 使用上下文管理器记录操作
    with LogContext(logger, "数据库查询"):
        # 模拟一些操作
        pass

    # 获取已存在的 logger
    same_logger = get_logger("my_app")
    same_logger.info("同一个 logger 实例")

    # 模拟异常
    try:
        with LogContext(logger, "可能失败的操作"):
            raise ValueError("模拟错误")
    except ValueError:
        pass


if __name__ == "__main__":
    main()
