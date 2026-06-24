"""爬虫基类"""

from abc import ABC, abstractmethod
from typing import Optional

import httpx

from src.config.settings import HOST, REQUEST_TIMEOUT


class BaseCrawler(ABC):
    """所有爬虫的抽象基类"""

    host: str = HOST

    def __init__(self):
        self.client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)

    async def get(self, api: str, **kwargs) -> httpx.Response:
        """发送 GET 请求"""
        url = self.host.rstrip("/") + "/" + api.lstrip("/")
        return await self.client.get(url, **kwargs)

    @abstractmethod
    async def crawl(self, **kwargs) -> int:
        """
        爬取入口方法。
        Returns:
            爬取的数据条数
        """
        ...

    async def close(self) -> None:
        """关闭 HTTP 客户端"""
        try:
            await self.client.aclose()
        except Exception:
            pass
