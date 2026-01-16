"""
音频处理模块
实现音频采集、滤波处理、SNR计算等功能
"""
import pyaudio
import numpy as np
import wave
import time
import logging
from scipy import signal
from config import AUDIO_CONFIG, FILTER_CONFIG, SIMULATION_CONFIG

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AudioProcessor:
    """音频处理器类"""
    
    def __init__(self):
        self.audio = pyaudio.PyAudio()
        self.is_recording = False
        self.audio_data = []
        self.filtered_data = []
        self.snr_before = 0
        self.snr_after = 0
        
    def record_audio(self, duration=AUDIO_CONFIG['DURATION'], add_noise=False):
        """
        录制音频
        :param duration: 录制时长（秒）
        :param add_noise: 是否添加噪声（用于模拟强噪声场景）
        :return: 录制的音频数据
        """
        chunk = AUDIO_CONFIG['CHUNK']
        format = pyaudio.paInt16
        channels = AUDIO_CONFIG['CHANNELS']
        rate = AUDIO_CONFIG['RATE']
        
        logger.info(f"开始录音，时长: {duration}秒")
        
        stream = self.audio.open(
            format=format,
            channels=channels,
            rate=rate,
            input=True,
            frames_per_buffer=chunk
        )
        
        frames = []
        self.is_recording = True
        total_frames = int(rate / chunk * duration)
        
        for i in range(total_frames):
            if not self.is_recording:
                break
            data = stream.read(chunk, exception_on_overflow=False)
            frames.append(data)
        
        stream.stop_stream()
        stream.close()
        self.is_recording = False
        
        # 转换为numpy数组
        audio_data = b''.join(frames)
        audio_array = np.frombuffer(audio_data, dtype=np.int16)
        
        # 添加噪声（模拟强噪声场景）
        if add_noise:
            noise_level = SIMULATION_CONFIG.get('NOISE_LEVEL', 0.1)
            noise = np.random.normal(0, noise_level * np.max(np.abs(audio_array)), audio_array.shape)
            audio_array = audio_array + noise.astype(np.int16)
            logger.info(f"已添加噪声，噪声水平: {noise_level}")
        
        self.audio_data = audio_array
        logger.info(f"录音完成，数据长度: {len(audio_array)}")
        
        return audio_array
    
    def design_filter(self, lowcut=FILTER_CONFIG['LOWCUT'], 
                     highcut=FILTER_CONFIG['HIGHCUT'],
                     order=FILTER_CONFIG['ORDER']):
        """
        设计带通滤波器 - 优化版：使用椭圆滤波器，具有更陡峭的过渡带
        :param lowcut: 低截止频率
        :param highcut: 高截止频率
        :param order: 滤波器阶数
        :return: 滤波器系数
        """
        nyquist = AUDIO_CONFIG['RATE'] / 2
        low = lowcut / nyquist
        high = highcut / nyquist
        
        # 使用椭圆滤波器，具有更陡峭的过渡带
        # 1 dB通带波纹，40 dB阻带衰减
        b, a = signal.ellip(order, 1, 40, [low, high], btype='band')
        return b, a
    
    def apply_filter(self, audio_data, filter_type='bandpass'):
        """
        应用滤波器
        :param audio_data: 音频数据
        :param filter_type: 滤波器类型
        :return: 滤波后的音频数据
        """
        if filter_type == 'bandpass':
            b, a = self.design_filter()
            filtered = signal.filtfilt(b, a, audio_data.astype(np.float32))
            self.filtered_data = filtered.astype(np.int16)
        else:
            self.filtered_data = audio_data
        
        logger.info(f"滤波完成，数据长度: {len(self.filtered_data)}")
        return self.filtered_data
    
    def calculate_snr(self, signal_data, noise_data=None):
        """
        计算信噪比（SNR） - 优化版：使用更先进的噪声估计方法
        :param signal_data: 信号数据
        :param noise_data: 噪声数据（如果为None，则使用基于频谱的噪声估计）
        :return: SNR值（dB）
        """
        if noise_data is None:
            # 使用基于频谱的噪声估计方法
            # 1. 计算信号的频谱（功率谱密度）
            freq, power = signal.welch(signal_data, fs=AUDIO_CONFIG['RATE'], nperseg=1024)
            
            # 2. 估计噪声频谱（假设频谱的最低10%能量区域是噪声）
            sorted_power = np.sort(power)
            noise_threshold = sorted_power[int(len(sorted_power) * 0.1)]
            noise_mask = power < noise_threshold
            
            # 3. 计算噪声功率和信号功率
            noise_power = np.mean(power[noise_mask]) if np.any(noise_mask) else np.mean(power) * 0.01
            signal_power = np.mean(power)
        else:
            # 使用提供的噪声数据计算噪声功率
            _, noise_power = signal.welch(noise_data, fs=AUDIO_CONFIG['RATE'], nperseg=1024)
            noise_power = np.mean(noise_power)
            
            _, signal_power = signal.welch(signal_data, fs=AUDIO_CONFIG['RATE'], nperseg=1024)
            signal_power = np.mean(signal_power)
        
        if noise_power > 0:
            snr_linear = signal_power / noise_power
            snr_db = 10 * np.log10(snr_linear)
        else:
            snr_db = float('inf')
        
        return snr_db
    
    def process_audio(self, duration=AUDIO_CONFIG['DURATION'], add_noise=False):
        """
        处理音频 - 优化版：分离原始SNR和添加噪声后的SNR
        :param duration: 录制时长
        :param add_noise: 是否添加噪声
        :return: (原始音频, 加噪后音频/原始音频, 滤波后音频, 原始SNR, 滤波前SNR, 滤波后SNR, SNR提升)
        """
        # 1. 采集原始音频（不添加噪声）
        original_audio = self.record_audio(duration, add_noise=False)
        
        # 2. 计算原始音频SNR
        original_snr = self.calculate_snr(original_audio)
        logger.info(f"原始音频SNR: {original_snr:.2f} dB")
        
        # 3. 如果需要，添加噪声
        processed_audio = original_audio.copy()
        if add_noise:
            noise_level = SIMULATION_CONFIG.get('NOISE_LEVEL', 0.1)
            # 优化：使用更真实的噪声模型 - 非平稳噪声
            # 生成随时间变化的噪声，更接近真实环境
            noise = np.random.normal(0, noise_level * np.max(np.abs(processed_audio)), processed_audio.shape)
            # 添加噪声调制，使噪声更真实
            modulator = np.sin(2 * np.pi * 0.1 * np.arange(len(processed_audio)) / AUDIO_CONFIG['RATE'])
            noise = noise * (0.5 + 0.5 * modulator)
            processed_audio = processed_audio + noise.astype(np.int16)
            logger.info(f"已添加噪声，噪声水平: {noise_level}")
        
        # 4. 计算滤波前SNR（可能是加噪后的）
        self.snr_before = self.calculate_snr(processed_audio)
        logger.info(f"滤波前SNR: {self.snr_before:.2f} dB")
        
        # 5. 应用滤波器
        filtered_audio = self.apply_filter(processed_audio)
        
        # 6. 计算滤波后SNR
        self.snr_after = self.calculate_snr(filtered_audio)
        logger.info(f"滤波后SNR: {self.snr_after:.2f} dB")
        
        snr_improvement = self.snr_after - self.snr_before
        logger.info(f"SNR提升: {snr_improvement:.2f} dB")
        
        return original_audio, processed_audio, filtered_audio, original_snr, self.snr_before, self.snr_after, snr_improvement
    
    def save_wav(self, audio_data, filename, sample_rate=AUDIO_CONFIG['RATE']):
        """
        保存音频为WAV文件
        :param audio_data: 音频数据
        :param filename: 文件名
        :param sample_rate: 采样率
        """
        # 确保数据是int16类型
        if audio_data.dtype != np.int16:
            audio_data = audio_data.astype(np.int16)
        
        with wave.open(filename, 'wb') as wf:
            wf.setnchannels(AUDIO_CONFIG['CHANNELS'])
            wf.setsampwidth(self.audio.get_sample_size(pyaudio.paInt16))
            wf.setframerate(sample_rate)
            wf.writeframes(audio_data.tobytes())
        
        logger.info(f"音频已保存: {filename}")
    
    def stop_recording(self):
        """停止录音"""
        self.is_recording = False
    
    def play_audio(self, audio_data, sample_rate=AUDIO_CONFIG['RATE']):
        """
        播放音频
        :param audio_data: 音频数据
        :param sample_rate: 采样率
        """
        chunk = AUDIO_CONFIG['CHUNK']
        format = pyaudio.paInt16
        channels = AUDIO_CONFIG['CHANNELS']
        
        logger.info(f"开始播放音频，数据长度: {len(audio_data)}")
        
        # 确保数据是int16类型
        if audio_data.dtype != np.int16:
            audio_data = audio_data.astype(np.int16)
        
        stream = self.audio.open(
            format=format,
            channels=channels,
            rate=sample_rate,
            output=True,
            frames_per_buffer=chunk
        )
        
        # 播放音频
        for i in range(0, len(audio_data), chunk):
            chunk_data = audio_data[i:i+chunk]
            stream.write(chunk_data.tobytes())
        
        stream.stop_stream()
        stream.close()
        logger.info("音频播放完成")
    
    def save_raw_data(self, data, filename, file_format='npy'):
        """
        保存原始数据
        :param data: 原始数据
        :param filename: 文件名
        :param file_format: 文件格式，支持'npy'和'csv'
        """
        if file_format == 'npy':
            np.save(filename, data)
            logger.info(f"原始数据已保存为npy文件: {filename}")
        elif file_format == 'csv':
            np.savetxt(filename, data, delimiter=',')
            logger.info(f"原始数据已保存为csv文件: {filename}")
        else:
            logger.error(f"不支持的文件格式: {file_format}")
    
    def cleanup(self):
        """清理资源"""
        self.audio.terminate()




