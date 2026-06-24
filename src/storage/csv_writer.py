"""CSV 数据写入器"""

import csv
import os
from typing import Any, Optional

from src.config.settings import CSV_ENCODING
from src.storage.base import BaseWriter


class CsvWriter(BaseWriter):
    """
    CSV 写入器，支持增量追加写入。
    每页爬取完成后立即追加，防止中途失败丢失已爬数据。
    """

    def __init__(self, filepath: str, fieldnames: list[str]):
        """
        Args:
            filepath: CSV 文件路径
            fieldnames: CSV 列名列表
        """
        self.filepath = filepath
        self.fieldnames = fieldnames
        self._file: Optional[Any] = None

    def write(self, rows: list[dict[str, Any]], is_first: bool = False) -> int:
        """
        写入多行数据。
        自动判断是否需要写入表头（文件不存在 / 为空 / is_first=True）。
        """
        file_exists = os.path.isfile(self.filepath)
        need_header = is_first or not file_exists or os.path.getsize(self.filepath) == 0

        with open(self.filepath, "a", newline="", encoding=CSV_ENCODING) as f:
            writer = csv.DictWriter(f, fieldnames=self.fieldnames)
            if need_header:
                writer.writeheader()
            for row in rows:
                writer.writerow(row)

        return len(rows)

    def close(self) -> None:
        """CSV 是逐行 flush 的，无需额外关闭"""
        pass
