"""存储抽象基类"""

from abc import ABC, abstractmethod
from typing import Any


class BaseWriter(ABC):
    """数据写入器抽象接口"""

    @abstractmethod
    def write(self, rows: list[dict[str, Any]], is_first: bool = False) -> int:
        """写入一行或多行数据，返回写入行数"""
        ...

    @abstractmethod
    def close(self) -> None:
        """关闭写入器，释放资源"""
        ...
