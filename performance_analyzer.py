"""
性能分析模块
实现丢包率统计、系统性能分析等功能
"""
import time
import logging
from collections import deque
from dataclasses import dataclass, field
from typing import List, Dict, Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class TransmissionRecord:
    """传输记录"""
    timestamp: float
    packet_id: int
    packet_size: int
    received: bool = True
    transmission_time: float = 0.0
    error_message: str = ""


@dataclass
class PerformanceStats:
    """性能统计"""
    total_packets_sent: int = 0
    total_packets_received: int = 0
    total_bytes_sent: int = 0
    total_bytes_received: int = 0
    total_transmission_time: float = 0.0
    error_count: int = 0
    start_time: float = field(default_factory=time.time)
    last_update_time: float = field(default_factory=time.time)
    
    @property
    def packet_loss_rate(self) -> float:
        """计算丢包率"""
        if self.total_packets_sent == 0:
            return 0.0
        return (self.total_packets_sent - self.total_packets_received) / self.total_packets_sent * 100
    
    @property
    def average_transmission_time(self) -> float:
        """平均传输时间"""
        if self.total_packets_received == 0:
            return 0.0
        return self.total_transmission_time / self.total_packets_received
    
    @property
    def throughput(self) -> float:
        """吞吐量 (bytes/second)"""
        duration = self.last_update_time - self.start_time
        if duration == 0:
            return 0.0
        return self.total_bytes_received / duration
    
    @property
    def error_rate(self) -> float:
        """错误率"""
        if self.total_packets_sent == 0:
            return 0.0
        return self.error_count / self.total_packets_sent * 100


class PerformanceAnalyzer:
    """性能分析器"""
    
    def __init__(self, stats_duration=3600):
        """
        初始化性能分析器
        :param stats_duration: 统计时长（秒）
        """
        self.stats_duration = stats_duration
        self.records: deque = deque(maxlen=10000)  # 最多保存10000条记录
        self.stats = PerformanceStats()
        self.audio_file_stats: Dict[str, Dict] = {}
        
    def record_transmission(self, packet_id: int, packet_size: int, 
                          received: bool = True, transmission_time: float = 0.0,
                          error_message: str = ""):
        """
        记录传输事件
        :param packet_id: 数据包ID
        :param packet_size: 数据包大小
        :param received: 是否成功接收
        :param transmission_time: 传输时间
        :param error_message: 错误信息
        """
        record = TransmissionRecord(
            timestamp=time.time(),
            packet_id=packet_id,
            packet_size=packet_size,
            received=received,
            transmission_time=transmission_time,
            error_message=error_message
        )
        
        self.records.append(record)
        
        # 更新统计
        self.stats.total_packets_sent += 1
        if received:
            self.stats.total_packets_received += 1
            self.stats.total_bytes_received += packet_size
            self.stats.total_transmission_time += transmission_time
        else:
            self.stats.error_count += 1
        
        self.stats.total_bytes_sent += packet_size
        self.stats.last_update_time = time.time()
        
    def record_audio_file(self, filename: str, file_size: int, 
                         transmission_time: float, success: bool):
        """
        记录音频文件传输
        :param filename: 文件名
        :param file_size: 文件大小
        :param transmission_time: 传输时间
        :param success: 是否成功
        """
        self.audio_file_stats[filename] = {
            'file_size': file_size,
            'transmission_time': transmission_time,
            'success': success,
            'timestamp': time.time(),
            'throughput': file_size / transmission_time if transmission_time > 0 else 0
        }
    
    def get_recent_stats(self, duration: Optional[float] = None) -> PerformanceStats:
        """
        获取最近一段时间的统计 - 优化版：使用二分查找提高查询效率
        :param duration: 时长（秒），如果为None则使用配置的统计时长
        :return: 性能统计对象
        """
        if duration is None:
            duration = self.stats_duration
        
        current_time = time.time()
        cutoff_time = current_time - duration
        
        recent_stats = PerformanceStats(start_time=cutoff_time)
        
        # 优化：使用二分查找找到第一个符合条件的记录，减少遍历次数
        # 将records转换为列表以便使用二分查找
        records_list = list(self.records)
        
        # 如果记录为空，直接返回空统计
        if not records_list:
            recent_stats.last_update_time = current_time
            return recent_stats
        
        # 二分查找找到第一个时间戳大于等于cutoff_time的记录
        left, right = 0, len(records_list) - 1
        start_index = len(records_list)  # 默认从末尾开始
        
        while left <= right:
            mid = (left + right) // 2
            if records_list[mid].timestamp >= cutoff_time:
                start_index = mid
                right = mid - 1
            else:
                left = mid + 1
        
        # 只遍历符合条件的记录
        for record in records_list[start_index:]:
            recent_stats.total_packets_sent += 1
            if record.received:
                recent_stats.total_packets_received += 1
                recent_stats.total_bytes_received += record.packet_size
                recent_stats.total_transmission_time += record.transmission_time
            else:
                recent_stats.error_count += 1
            recent_stats.total_bytes_sent += record.packet_size
        
        recent_stats.last_update_time = current_time
        
        return recent_stats
    
    def get_packet_loss_rate(self, duration: Optional[float] = None) -> float:
        """
        获取丢包率
        :param duration: 统计时长
        :return: 丢包率（百分比）
        """
        stats = self.get_recent_stats(duration)
        return stats.packet_loss_rate
    
    def get_performance_report(self, duration: Optional[float] = None) -> Dict:
        """
        获取性能报告
        :param duration: 统计时长
        :return: 性能报告字典
        """
        stats = self.get_recent_stats(duration)
        
        report = {
            '统计时长（秒）': duration if duration else self.stats_duration,
            '总发送包数': stats.total_packets_sent,
            '总接收包数': stats.total_packets_received,
            '总发送字节数': stats.total_bytes_sent,
            '总接收字节数': stats.total_bytes_received,
            '丢包率（%）': round(stats.packet_loss_rate, 2),
            '平均传输时间（秒）': round(stats.average_transmission_time, 4),
            '吞吐量（bytes/s）': round(stats.throughput, 2),
            '错误率（%）': round(stats.error_rate, 2),
            '错误次数': stats.error_count,
            '音频文件数量': len(self.audio_file_stats)
        }
        
        return report
    
    def reset_stats(self):
        """重置统计"""
        self.stats = PerformanceStats()
        self.records.clear()
        self.audio_file_stats.clear()
        logger.info("性能统计已重置")
    
    def cleanup_old_records(self, max_age: float = None):
        """
        清理旧记录
        :param max_age: 最大保留时长（秒）
        """
        if max_age is None:
            max_age = self.stats_duration * 2
        
        current_time = time.time()
        cutoff_time = current_time - max_age
        
        # 由于使用了deque，旧记录会自动被删除
        # 这里只需要清理audio_file_stats
        filenames_to_remove = [
            filename for filename, data in self.audio_file_stats.items()
            if data['timestamp'] < cutoff_time
        ]
        
        for filename in filenames_to_remove:
            del self.audio_file_stats[filename]
        
        logger.info(f"已清理 {len(filenames_to_remove)} 个旧记录")


