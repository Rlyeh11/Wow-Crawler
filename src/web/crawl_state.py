"""爬虫进度状态管理器（全局单例）"""

import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CrawlProgress:
    """爬虫实时进度"""
    status: str = "idle"              # idle / running / done / error
    zone_name: str = ""
    zone_total: int = 0
    zone_done: int = 0
    detail_found: int = 0
    overall_total: int = 0
    overall_done: int = 0
    current_quest: str = ""
    message: str = ""
    start_time: Optional[float] = None
    end_time: Optional[float] = None


# 全局进度实例
progress = CrawlProgress()


def reset_progress():
    """重置进度到初始状态"""
    global progress
    progress = CrawlProgress()


def start_crawl():
    """标记爬取开始"""
    global progress
    progress.status = "running"
    progress.start_time = time.time()
    progress.end_time = None


def update_zone(zone_name: str, total: int):
    """更新当前区域"""
    global progress
    progress.zone_name = zone_name
    progress.zone_total = total
    progress.zone_done = 0
    progress.detail_found = 0


def update_progress(detail_found: int, current_quest: str = ""):
    """更新单任务进度"""
    global progress
    progress.zone_done += 1
    progress.overall_done += 1
    progress.detail_found = detail_found
    progress.current_quest = current_quest


def finish_crawl(total: int, message: str = ""):
    """标记爬取完成"""
    global progress
    progress.status = "done"
    progress.overall_total = total
    progress.overall_done = total
    progress.end_time = time.time()
    progress.message = message or f"完成，共 {total} 条"
