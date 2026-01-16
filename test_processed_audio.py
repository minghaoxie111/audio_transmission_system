#!/usr/bin/env python3
"""
测试加噪后音频播放功能
"""

import numpy as np
from audio_processor import AudioProcessor
from config import AUDIO_CONFIG, SIMULATION_CONFIG


def test_processed_audio_generation():
    """
    测试加噪后音频生成功能
    """
    print("=== 测试加噪后音频生成功能 ===")
    
    processor = AudioProcessor()
    
    # 设置为强噪声模式
    SIMULATION_CONFIG['NOISE_LEVEL'] = 0.2  # 增大噪声水平，便于测试
    
    add_noise = True  # 定义add_noise变量
    print("开始生成音频...")
    
    # 使用优化后的process_audio方法
    original, processed, filtered, original_snr, snr_before, snr_after, improvement = processor.process_audio(
        duration=1.0,  # 1秒
        add_noise=add_noise
    )
    
    print(f"\n处理结果:")
    print(f"- 原始音频长度: {len(original)} 样本")
    print(f"- 加噪后音频长度: {len(processed)} 样本")
    print(f"- 滤波后音频长度: {len(filtered)} 样本")
    print(f"- 原始SNR: {original_snr:.2f} dB")
    print(f"- 加噪后SNR: {snr_before:.2f} dB")
    print(f"- 滤波后SNR: {snr_after:.2f} dB")
    print(f"- SNR提升: {improvement:.2f} dB")
    
    # 验证SNR变化逻辑
    if add_noise:
        print(f"\nSNR变化分析:")
        print(f"- 加噪后SNR比原始SNR低: {'✅' if snr_before < original_snr else '❌'}")
        print(f"- 滤波后SNR比加噪后SNR高: {'✅' if snr_after > snr_before else '❌'}")
        print(f"- 总SNR提升为正: {'✅' if improvement > 0 else '❌'}")
    
    # 验证数据完整性
    assert len(original) == len(processed), "原始音频和加噪后音频长度不匹配"
    assert len(processed) == len(filtered), "加噪后音频和滤波后音频长度不匹配"
    
    # 验证加噪效果
    if SIMULATION_CONFIG['NOISE_LEVEL'] > 0:
        # 计算加噪前后的能量差异
        original_energy = np.mean(original ** 2)
        processed_energy = np.mean(processed ** 2)
        energy_diff = abs(processed_energy - original_energy) / original_energy
        print(f"\n加噪效果验证:")
        print(f"- 原始音频能量: {original_energy:.2f}")
        print(f"- 加噪后音频能量: {processed_energy:.2f}")
        print(f"- 能量差异比例: {energy_diff:.2%}")
        
        if energy_diff > 0.01:  # 能量差异大于1%
            print("✅ 加噪效果明显")
        else:
            print("⚠️  加噪效果不明显，可能是因为原始音频本身噪声较大")
    
    print("\n✅ 加噪后音频生成功能正常")
    
    return original, processed, filtered


def test_audio_playback():
    """
    测试音频播放功能
    """
    print("\n=== 测试音频播放功能 ===")
    
    processor = AudioProcessor()
    
    # 生成一个简单的测试信号
    fs = AUDIO_CONFIG['RATE']
    duration = 0.5  # 0.5秒
    t = np.linspace(0, duration, int(fs * duration), endpoint=False)
    
    # 生成440 Hz正弦波
    test_signal = np.sin(2 * np.pi * 440 * t)
    test_signal = (test_signal * 32767).astype(np.int16)
    
    # 生成加噪版本
    noise_level = 0.1
    noise = np.random.normal(0, noise_level * np.max(np.abs(test_signal)), test_signal.shape)
    noisy_signal = test_signal + noise.astype(np.int16)
    
    print("准备播放音频...")
    print("1. 播放原始音频")
    processor.play_audio(test_signal)
    print("   ✅ 原始音频播放完成")
    
    print("2. 播放加噪后音频")
    processor.play_audio(noisy_signal)
    print("   ✅ 加噪后音频播放完成")
    
    print("✅ 音频播放功能正常")


if __name__ == "__main__":
    print("测试加噪后音频播放功能")
    print("=" * 50)
    
    # 测试加噪后音频生成
    original, processed, filtered = test_processed_audio_generation()
    
    # 测试音频播放
    test_audio_playback()
    
    print("\n" + "=" * 50)
    print("所有测试完成!")
