#!/usr/bin/env python3
"""
测试优化后的算法效果
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy import signal
import time
from audio_processor import AudioProcessor
from config import AUDIO_CONFIG, SIMULATION_CONFIG


def test_snr_calculation():
    """
    测试优化后的SNR计算算法
    """
    print("\n=== 测试SNR计算算法 ===")
    
    # 创建一个简单的测试信号：正弦波 + 噪声
    fs = AUDIO_CONFIG['RATE']
    duration = 1.0  # 1秒
    t = np.linspace(0, duration, int(fs * duration), endpoint=False)
    
    # 生成信号
    signal_clean = np.sin(2 * np.pi * 440 * t)  # 440 Hz正弦波
    signal_clean = (signal_clean * 32767).astype(np.int16)  # 转换为16位整数
    
    # 生成不同信噪比的测试信号
    snr_levels = [30, 20, 10, 5]  # dB
    
    processor = AudioProcessor()
    
    for target_snr in snr_levels:
        # 计算所需的噪声功率
        signal_power = np.mean(signal_clean ** 2)
        noise_power = signal_power / (10 ** (target_snr / 10))
        noise_std = np.sqrt(noise_power)
        
        # 生成噪声
        noise = np.random.normal(0, noise_std, signal_clean.shape)
        signal_noisy = signal_clean + noise.astype(np.int16)
        
        # 计算SNR
        start_time = time.time()
        calculated_snr = processor.calculate_snr(signal_noisy)
        end_time = time.time()
        
        print(f"目标SNR: {target_snr} dB, 计算SNR: {calculated_snr:.2f} dB, 计算时间: {(end_time - start_time)*1000:.2f} ms")


def test_filter_performance():
    """
    测试优化后的滤波算法性能
    """
    print("\n=== 测试滤波算法性能 ===")
    
    # 创建测试信号：包含多个频率分量
    fs = AUDIO_CONFIG['RATE']
    duration = 2.0  # 2秒
    t = np.linspace(0, duration, int(fs * duration), endpoint=False)
    
    # 生成包含多个频率的信号
    test_signal = (
        0.5 * np.sin(2 * np.pi * 100 * t) +  # 100 Hz
        0.3 * np.sin(2 * np.pi * 1000 * t) +  # 1000 Hz
        0.2 * np.sin(2 * np.pi * 10000 * t)  # 10000 Hz
    )
    test_signal = (test_signal * 32767).astype(np.int16)  # 转换为16位整数
    
    # 添加噪声
    noise = np.random.normal(0, 0.1 * np.max(np.abs(test_signal)), test_signal.shape)
    signal_noisy = test_signal + noise.astype(np.int16)
    
    processor = AudioProcessor()
    
    # 计算滤波前SNR
    snr_before = processor.calculate_snr(signal_noisy)
    print(f"滤波前SNR: {snr_before:.2f} dB")
    
    # 应用滤波器
    start_time = time.time()
    signal_filtered = processor.apply_filter(signal_noisy)
    end_time = time.time()
    
    # 计算滤波后SNR
    snr_after = processor.calculate_snr(signal_filtered)
    snr_improvement = snr_after - snr_before
    
    print(f"滤波后SNR: {snr_after:.2f} dB")
    print(f"SNR提升: {snr_improvement:.2f} dB")
    print(f"滤波时间: {(end_time - start_time)*1000:.2f} ms")
    
    # 绘制频谱图
    def plot_spectrum(signal_data, title):
        freq, power = signal.welch(signal_data, fs=fs, nperseg=1024)
        plt.semilogy(freq, power, label=title)
    
    plt.figure(figsize=(12, 6))
    plot_spectrum(signal_noisy, '滤波前')
    plot_spectrum(signal_filtered, '滤波后')
    plt.xlabel('频率 (Hz)')
    plt.ylabel('功率谱密度')
    plt.title('滤波前后频谱对比')
    plt.legend()
    plt.grid(True)
    plt.savefig('filter_performance.png')
    print("频谱图已保存为 filter_performance.png")


def test_noise_generation():
    """
    测试优化后的噪声生成算法
    """
    print("\n=== 测试噪声生成算法 ===")
    
    # 创建一个干净的信号
    fs = AUDIO_CONFIG['RATE']
    duration = 1.0
    t = np.linspace(0, duration, int(fs * duration), endpoint=False)
    signal_clean = np.sin(2 * np.pi * 440 * t)
    signal_clean = (signal_clean * 32767).astype(np.int16)
    
    processor = AudioProcessor()
    
    # 测试原始噪声生成
    SIMULATION_CONFIG['NOISE_LEVEL'] = 0.1
    
    # 使用优化后的process_audio方法
    print("使用优化后的噪声生成算法...")
    start_time = time.time()
    original, processed, filtered, original_snr, snr_before, snr_after, improvement = processor.process_audio(duration=1.0, add_noise=True)
    end_time = time.time()
    
    print(f"原始SNR: {original_snr:.2f} dB")
    print(f"加噪后SNR: {snr_before:.2f} dB")
    print(f"滤波后SNR: {snr_after:.2f} dB")
    print(f"处理时间: {(end_time - start_time)*1000:.2f} ms")


if __name__ == "__main__":
    print("优化算法测试脚本")
    print("=" * 50)
    
    test_snr_calculation()
    test_filter_performance()
    test_noise_generation()
    
    print("\n" + "=" * 50)
    print("测试完成!")
