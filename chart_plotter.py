"""
图表绘制模块
"""
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ChartPlotter:
    """图表绘制类"""
    
    def __init__(self):
        pass
    
    def plot_spectrum(self, audio_data, sample_rate=44100, title="频谱图"):
        """
        绘制频谱图
        :param audio_data: 音频数据
        :param sample_rate: 采样率
        :param title: 图表标题
        :return: matplotlib Figure对象
        """
        logger.info(f"绘制频谱图，数据长度: {len(audio_data)}")
        
        # 确保数据是float32类型
        if audio_data.dtype != np.float32:
            audio_data = audio_data.astype(np.float32)
        
        # 计算FFT
        n = len(audio_data)
        yf = np.fft.fft(audio_data)
        xf = np.fft.fftfreq(n, 1 / sample_rate)
        
        # 取前半部分（正频率）
        yf_half = yf[:n//2]
        xf_half = xf[:n//2]
        
        # 计算幅度
        magnitude = 2.0 / n * np.abs(yf_half)
        
        # 创建图表
        fig = Figure(figsize=(10, 6))
        ax = fig.add_subplot(111)
        ax.plot(xf_half, magnitude)
        ax.set_title(title)
        ax.set_xlabel("频率 (Hz)")
        ax.set_ylabel("幅度")
        ax.grid(True)
        
        # 设置x轴范围为0到采样率的一半
        ax.set_xlim(0, sample_rate / 2)
        
        logger.info("频谱图绘制完成")
        return fig
    
    def plot_eye_diagram(self, signal, symbol_period, samples_per_symbol, title="眼图"):
        """
        绘制眼图
        :param signal: 信号数据
        :param symbol_period: 符号周期
        :param samples_per_symbol: 每个符号的采样点数
        :param title: 图表标题
        :return: matplotlib Figure对象
        """
        logger.info(f"绘制眼图，信号长度: {len(signal)}")
        
        # 确保数据是float32类型
        if signal.dtype != np.float32:
            signal = signal.astype(np.float32)
        
        # 计算可以绘制的符号数量
        num_symbols = len(signal) // samples_per_symbol
        
        # 创建图表
        fig = Figure(figsize=(10, 6))
        ax = fig.add_subplot(111)
        
        # 绘制眼图
        for i in range(num_symbols - 1):
            start_idx = i * samples_per_symbol
            end_idx = start_idx + 2 * samples_per_symbol
            if end_idx > len(signal):
                break
            
            # 时间轴
            t = np.arange(0, 2 * symbol_period, symbol_period / samples_per_symbol)
            
            # 绘制当前符号和下一个符号的波形
            ax.plot(t, signal[start_idx:end_idx], color='blue', alpha=0.1)
        
        ax.set_title(title)
        ax.set_xlabel("时间")
        ax.set_ylabel("幅度")
        ax.grid(True)
        
        # 设置x轴范围
        ax.set_xlim(0, 2 * symbol_period)
        
        logger.info("眼图绘制完成")
        return fig
    
    def plot_ber_curve(self, snr_db_list, ber_list, title="误码率曲线"):
        """
        绘制误码率曲线
        :param snr_db_list: SNR（dB）列表
        :param ber_list: 误码率列表
        :param title: 图表标题
        :return: matplotlib Figure对象
        """
        logger.info(f"绘制误码率曲线，SNR点数量: {len(snr_db_list)}")
        
        # 创建图表
        fig = Figure(figsize=(10, 6))
        ax = fig.add_subplot(111)
        
        # 绘制误码率曲线
        ax.semilogy(snr_db_list, ber_list, 'o-', label='实测误码率')
        
        ax.set_title(title)
        ax.set_xlabel("SNR (dB)")
        ax.set_ylabel("误码率 (BER)")
        ax.grid(True)
        ax.legend()
        
        logger.info("误码率曲线绘制完成")
        return fig
    
    def plot_waveform(self, audio_data, sample_rate=44100, title="波形图"):
        """
        绘制波形图
        :param audio_data: 音频数据
        :param sample_rate: 采样率
        :param title: 图表标题
        :return: matplotlib Figure对象
        """
        logger.info(f"绘制波形图，数据长度: {len(audio_data)}")
        
        # 确保数据是float32类型
        if audio_data.dtype != np.float32:
            audio_data = audio_data.astype(np.float32)
        
        # 计算时间轴
        time = np.arange(0, len(audio_data)) / sample_rate
        
        # 创建图表
        fig = Figure(figsize=(10, 6))
        ax = fig.add_subplot(111)
        ax.plot(time, audio_data)
        ax.set_title(title)
        ax.set_xlabel("时间 (秒)")
        ax.set_ylabel("幅度")
        ax.grid(True)
        
        logger.info("波形图绘制完成")
        return fig
    
    def plot_comparison(self, original_data, processed_data, sample_rate=44100, title="信号对比"):
        """
        绘制原始信号和处理后信号的对比图
        :param original_data: 原始数据
        :param processed_data: 处理后的数据
        :param sample_rate: 采样率
        :param title: 图表标题
        :return: matplotlib Figure对象
        """
        logger.info(f"绘制信号对比图，数据长度: {len(original_data)}")
        
        # 确保数据是float32类型
        if original_data.dtype != np.float32:
            original_data = original_data.astype(np.float32)
        if processed_data.dtype != np.float32:
            processed_data = processed_data.astype(np.float32)
        
        # 计算时间轴
        time = np.arange(0, min(len(original_data), len(processed_data))) / sample_rate
        
        # 创建图表
        fig = Figure(figsize=(10, 8))
        
        # 原始信号
        ax1 = fig.add_subplot(211)
        ax1.plot(time, original_data[:len(time)], label="原始信号")
        ax1.set_title(title + " - 原始信号")
        ax1.set_xlabel("时间 (秒)")
        ax1.set_ylabel("幅度")
        ax1.grid(True)
        ax1.legend()
        
        # 处理后信号
        ax2 = fig.add_subplot(212)
        ax2.plot(time, processed_data[:len(time)], label="处理后信号", color="red")
        ax2.set_title(title + " - 处理后信号")
        ax2.set_xlabel("时间 (秒)")
        ax2.set_ylabel("幅度")
        ax2.grid(True)
        ax2.legend()
        
        fig.tight_layout()
        logger.info("信号对比图绘制完成")
        return fig
