"""
客户端程序
实现音频采集、滤波处理、TCP传输等功能
"""

import os
import sys

# 先设置Qt平台插件路径
try:
    # 先尝试导入QtCore来获取插件路径
    from PyQt5 import QtCore
    qt_plugins_path = os.path.join(os.path.dirname(QtCore.__file__), 'Qt5', 'plugins')
    if os.path.exists(os.path.join(qt_plugins_path, 'platforms')):
        os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = qt_plugins_path
        print(f"已设置QT_QPA_PLATFORM_PLUGIN_PATH: {qt_plugins_path}")
except ImportError:
    # 如果导入失败，使用硬编码的常见路径
    common_paths = [
        r'C:\Users\谢明浩\AppData\Local\Programs\Python\Python312\Lib\site-packages\PyQt5\Qt5\plugins',
        os.path.join(os.path.dirname(sys.executable), 'Lib', 'site-packages', 'PyQt5', 'Qt5', 'plugins')
    ]
    for path in common_paths:
        if os.path.exists(os.path.join(path, 'platforms')):
            os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = path
            print(f"已设置QT_QPA_PLATFORM_PLUGIN_PATH: {path}")
            break

# 确保使用PyQt5
os.environ['QT_API'] = 'pyqt5'
os.environ['QT_QPA_PLATFORM'] = 'windows'
os.environ['QT_OPENGL'] = 'software'

# 现在才导入其他模块
import socket
import time
import logging
import warnings
# 屏蔽sipPyTypeDict()弃用警告
warnings.filterwarnings('ignore', message='sipPyTypeDict() is deprecated', category=DeprecationWarning)
import numpy as np
from datetime import datetime

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QPushButton, QTextEdit, QLabel,
                             QGroupBox, QMessageBox, QCheckBox, QLineEdit,
                             QProgressBar, QSpinBox, QDialog, QTabWidget)
from PyQt5.QtCore import Qt, QThread, pyqtSignal

# 完全移除PyQtGraph相关代码，避免内存访问错误

from config import SERVER_CONFIG, AUDIO_CONFIG, SIMULATION_CONFIG
from tcp_state_machine import TCPStateMachine
from audio_processor import AudioProcessor
from performance_analyzer import PerformanceAnalyzer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AudioCaptureThread(QThread):
    """音频采集线程"""
    progress_updated = pyqtSignal(int, str)  # progress, message
    capture_finished = pyqtSignal(np.ndarray, np.ndarray, np.ndarray, float, float, float, float)  # original, processed (加噪后), filtered, original_snr, snr_before, snr_after, snr_improvement
    error_occurred = pyqtSignal(str)
    
    def __init__(self, duration, add_noise=False):
        super().__init__()
        self.duration = duration
        self.add_noise = add_noise
        self.processor = AudioProcessor()
        self.running = True
        
    def run(self):
        """执行音频采集和处理"""
        try:
            # 处理音频（采集 + 滤波） - 适配优化后的process_audio方法
            original, processed, filtered, original_snr, snr_before, snr_after, snr_improvement = self.processor.process_audio(
                duration=self.duration,
                add_noise=self.add_noise
            )
            
            self.capture_finished.emit(original, processed, filtered, original_snr, snr_before, snr_after, snr_improvement)
            
        except Exception as e:
            self.error_occurred.emit(f"音频采集错误: {str(e)}")
            logger.error(f"音频采集错误: {e}")
    
    def stop(self):
        """停止采集"""
        self.running = False
        if self.processor:
            self.processor.stop_recording()


class AudioPlayThread(QThread):
    """音频播放线程"""
    play_finished = pyqtSignal()
    error_occurred = pyqtSignal(str)
    
    def __init__(self, audio_data, processor):
        super().__init__()
        self.audio_data = audio_data
        self.processor = processor
        self.running = True
    
    def run(self):
        """执行音频播放"""
        try:
            # 调用音频处理器的播放方法
            self.processor.play_audio(self.audio_data)
            self.play_finished.emit()
        except Exception as e:
            error_msg = f"音频播放错误: {str(e)}"
            self.error_occurred.emit(error_msg)
            logger.error(error_msg)
    
    def stop(self):
        """停止播放"""
        self.running = False


# 完全移除ChartDialog类，避免内存访问错误


class AudioTransmitThread(QThread):
    """音频传输线程"""
    progress_updated = pyqtSignal(int, str)
    transmission_finished = pyqtSignal(bool, str)
    error_occurred = pyqtSignal(str)
    
    def __init__(self, audio_data, server_host, server_port, 
                 state_machine, analyzer, high_speed=False):
        super().__init__()
        self.audio_data = audio_data
        self.server_host = server_host
        self.server_port = server_port
        self.state_machine = state_machine
        self.analyzer = analyzer
        self.high_speed = high_speed
        self.socket = None
        self.processor = None
        
    def run(self):
        """执行传输"""
        packet_id = 0  # 初始化packet_id，避免异常时未定义
        temp_filename = None
        
        try:
            # 连接到服务器
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(30)
            
            self.state_machine.transition('connect')
            self.progress_updated.emit(10, "正在连接服务器...")
            
            self.socket.connect((self.server_host, self.server_port))
            
            self.state_machine.transition('syn_ack_received')
            self.progress_updated.emit(20, "已连接到服务器")
            
            # 将音频数据保存为临时文件
            temp_filename = f"temp_audio_{int(time.time())}.wav"
            self.processor = AudioProcessor()
            self.processor.save_wav(self.audio_data, temp_filename)
            
            file_size = os.path.getsize(temp_filename)
            filename = "audio_transmission.wav"
            
            # 发送文件信息
            file_info = f"{filename}|{file_size}"
            self.socket.send(file_info.encode('utf-8'))
            self.progress_updated.emit(30, "文件信息已发送")
            
            # 发送文件数据
            start_time = time.time()
            buffer_size = SERVER_CONFIG['BUFFER_SIZE']
            
            # 高速传输模式：增大缓冲区
            if self.high_speed:
                buffer_size = buffer_size * 4
            
            with open(temp_filename, 'rb') as f:
                sent_size = 0
                while sent_size < file_size:
                    data = f.read(buffer_size)
                    if not data:
                        break
                    
                    packet_start_time = time.time()
                    self.socket.sendall(data)
                    packet_transmission_time = time.time() - packet_start_time
                    
                    sent_size += len(data)
                    packet_id += 1
                    
                    # 记录传输
                    self.analyzer.record_transmission(
                        packet_id=packet_id,
                        packet_size=len(data),
                        received=True,
                        transmission_time=packet_transmission_time
                    )
                    
                    # 接收ACK
                    try:
                        ack = self.socket.recv(1024).decode('utf-8')
                    except socket.timeout:
                        logger.warning("ACK接收超时，继续传输")
                    except Exception as e:
                        logger.warning(f"ACK接收失败: {e}")
                    
                    progress = int(30 + (sent_size / file_size) * 70)
                    self.progress_updated.emit(progress, f"传输中: {sent_size}/{file_size} 字节")
            
            total_time = time.time() - start_time
            
            # 记录音频文件传输
            self.analyzer.record_audio_file(
                filename, file_size, total_time, True
            )
            
            self.state_machine.transition('close')
            self.transmission_finished.emit(True, f"传输完成，耗时: {total_time:.2f} 秒")
            
        except Exception as e:
            error_msg = f"传输错误: {str(e)}"
            self.error_occurred.emit(error_msg)
            logger.error(error_msg)
            
            if self.socket:
                # 记录传输失败
                self.analyzer.record_transmission(
                    packet_id=packet_id + 1,
                    packet_size=0,
                    received=False,
                    error_message=str(e)
                )
            
            self.transmission_finished.emit(False, error_msg)
        finally:
            # 清理临时文件和资源
            if temp_filename and os.path.exists(temp_filename):
                try:
                    os.remove(temp_filename)
                except Exception as e:
                    logger.error(f"清理临时文件失败: {e}")
            
            if self.processor:
                try:
                    self.processor.cleanup()
                except Exception as e:
                    logger.error(f"清理音频处理器失败: {e}")
            
            if self.socket:
                try:
                    self.socket.close()
                except Exception as e:
                    logger.error(f"关闭socket失败: {e}")
            
            # 确保线程资源被正确释放
            self.socket = None
            self.processor = None


class ClientWindow(QMainWindow):
    """客户端主窗口"""
    
    def __init__(self):
        super().__init__()
        self.capture_thread = None
        self.transmit_thread = None
        self.play_thread = None
        self.audio_processor = AudioProcessor()
        self.state_machine = TCPStateMachine(is_server=False)
        self.analyzer = PerformanceAnalyzer()
        self.current_audio_data = None
        self.current_processed_data = None  # 加噪后的音频数据
        self.current_filtered_data = None
        # 保存SNR数据，用于统计显示
        self.snr_data = {}
        
        # 保存最近10次的音频数据，用于图表统计
        self.recent_data = {
            'snr_before': [],  # 最近10次滤波前SNR
            'snr_after': [],   # 最近10次滤波后SNR
            'snr_improvement': [],  # 最近10次SNR提升
            'throughput': [],  # 最近10次吞吐量
            'packet_loss_rate': [],  # 最近10次丢包率
            'audio_count': 0  # 音频采集次数
        }
        self.init_ui()
        
    def init_ui(self):
        """初始化UI"""
        self.setWindowTitle("音频通信客户端")
        self.setGeometry(100, 100, 900, 700)
        
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        
        # 服务器配置
        server_group = QGroupBox("服务器配置")
        server_layout = QHBoxLayout()
        server_layout.addWidget(QLabel("服务器地址:"))
        self.server_host_input = QLineEdit(SERVER_CONFIG['HOST'])
        server_layout.addWidget(self.server_host_input)
        server_layout.addWidget(QLabel("端口:"))
        self.server_port_input = QSpinBox()
        self.server_port_input.setRange(1, 65535)
        self.server_port_input.setValue(SERVER_CONFIG['PORT'])
        server_layout.addWidget(self.server_port_input)
        server_group.setLayout(server_layout)
        layout.addWidget(server_group)
        
        # 音频采集配置
        capture_group = QGroupBox("音频采集配置")
        capture_layout = QVBoxLayout()
        
        duration_layout = QHBoxLayout()
        duration_layout.addWidget(QLabel("录音时长（秒）:"))
        self.duration_input = QSpinBox()
        self.duration_input.setRange(1, 600)
        self.duration_input.setValue(AUDIO_CONFIG['DURATION'])
        duration_layout.addWidget(self.duration_input)
        duration_layout.addStretch()
        capture_layout.addLayout(duration_layout)
        
        mode_layout = QHBoxLayout()
        self.noise_mode_checkbox = QCheckBox("强噪声模式")
        self.high_speed_checkbox = QCheckBox("高速传输模式")
        mode_layout.addWidget(self.noise_mode_checkbox)
        mode_layout.addWidget(self.high_speed_checkbox)
        mode_layout.addStretch()
        capture_layout.addLayout(mode_layout)
        
        capture_group.setLayout(capture_layout)
        layout.addWidget(capture_group)
        
        # 控制按钮
        control_group = QGroupBox("控制")
        control_layout = QHBoxLayout()
        
        self.capture_btn = QPushButton("开始采集")
        self.capture_btn.clicked.connect(self.start_capture)
        self.transmit_btn = QPushButton("传输音频")
        self.transmit_btn.clicked.connect(self.start_transmission)
        self.transmit_btn.setEnabled(False)
        self.stats_btn = QPushButton("查看统计")
        self.stats_btn.clicked.connect(self.show_stats)
        
        # 新增图表按钮
        self.chart_btn = QPushButton("显示图表")
        self.chart_btn.clicked.connect(self.show_chart)
        self.chart_btn.setEnabled(False)  # 初始禁用，有数据时启用
        
        # 新增播放按钮
        self.play_original_btn = QPushButton("播放原始音频")
        self.play_original_btn.clicked.connect(self.play_original_audio)
        self.play_original_btn.setEnabled(False)
        self.play_processed_btn = QPushButton("播放加噪后音频")
        self.play_processed_btn.clicked.connect(self.play_processed_audio)
        self.play_processed_btn.setEnabled(False)
        self.play_filtered_btn = QPushButton("播放滤波后音频")
        self.play_filtered_btn.clicked.connect(self.play_filtered_audio)
        self.play_filtered_btn.setEnabled(False)
        
        control_layout.addWidget(self.capture_btn)
        control_layout.addWidget(self.transmit_btn)
        control_layout.addWidget(self.stats_btn)
        control_layout.addWidget(self.chart_btn)
        control_layout.addWidget(self.play_original_btn)
        control_layout.addWidget(self.play_processed_btn)
        control_layout.addWidget(self.play_filtered_btn)
        control_layout.addStretch()
        
        control_group.setLayout(control_layout)
        layout.addWidget(control_group)
        
        # 状态信息
        status_group = QGroupBox("状态信息")
        status_layout = QVBoxLayout()
        
        self.state_label = QLabel(f"TCP状态: {self.state_machine.get_state().value}")
        self.original_snr_label = QLabel("原始SNR: --")  # 原始音频SNR
        self.snr_before_label = QLabel("滤波前SNR: --")  # 加噪后/滤波前SNR
        self.snr_after_label = QLabel("滤波后SNR: --")
        self.snr_improvement_label = QLabel("SNR提升: --")
        
        status_layout.addWidget(self.state_label)
        status_layout.addWidget(self.original_snr_label)
        status_layout.addWidget(self.snr_before_label)
        status_layout.addWidget(self.snr_after_label)
        status_layout.addWidget(self.snr_improvement_label)
        
        status_group.setLayout(status_layout)
        layout.addWidget(status_group)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        layout.addWidget(self.progress_bar)
        
        # 日志区域
        log_group = QGroupBox("日志")
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)
        
        self.log("客户端初始化完成")
        
    def start_capture(self):
        """开始音频采集"""
        if self.capture_thread and self.capture_thread.isRunning():
            QMessageBox.warning(self, "警告", "音频采集正在进行中")
            return
        
        duration = self.duration_input.value()
        add_noise = self.noise_mode_checkbox.isChecked()
        
        self.capture_btn.setEnabled(False)
        self.transmit_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        
        self.log(f"开始音频采集，时长: {duration}秒, 强噪声模式: {add_noise}")
        
        self.capture_thread = AudioCaptureThread(duration, add_noise)
        self.capture_thread.progress_updated.connect(self.on_progress_updated)
        self.capture_thread.capture_finished.connect(self.on_capture_finished)
        self.capture_thread.error_occurred.connect(self.on_error)
        self.capture_thread.start()
        
    def on_capture_finished(self, original, processed, filtered, original_snr, snr_before, snr_after, snr_improvement):
        """采集完成回调"""
        self.current_audio_data = original
        self.current_processed_data = processed  # 保存加噪后的音频数据
        self.current_filtered_data = filtered
        
        # 保存SNR数据，用于图表显示
        self.snr_data = {
            'original_snr': original_snr,
            'snr_before': snr_before,
            'snr_after': snr_after,
            'snr_improvement': snr_improvement
        }
        
        # 更新最近10次数据
        self.recent_data['audio_count'] += 1
        
        # 保存SNR相关数据，只保留最近10次
        self.recent_data['snr_before'].append(snr_before)
        self.recent_data['snr_after'].append(snr_after)
        self.recent_data['snr_improvement'].append(snr_improvement)
        
        # 只保留最近10次数据
        if len(self.recent_data['snr_before']) > 10:
            self.recent_data['snr_before'] = self.recent_data['snr_before'][-10:]
        if len(self.recent_data['snr_after']) > 10:
            self.recent_data['snr_after'] = self.recent_data['snr_after'][-10:]
        if len(self.recent_data['snr_improvement']) > 10:
            self.recent_data['snr_improvement'] = self.recent_data['snr_improvement'][-10:]
        
        # 更新SNR信息
        self.original_snr_label.setText(f"原始SNR: {original_snr:.2f} dB")  # 显示原始SNR
        self.snr_before_label.setText(f"滤波前SNR: {snr_before:.2f} dB")  # 滤波前SNR（加噪后）
        self.snr_after_label.setText(f"滤波后SNR: {snr_after:.2f} dB")
        self.snr_improvement_label.setText(f"SNR提升: {snr_improvement:.2f} dB")
        
        # 记录日志，包括原始SNR
        self.log(f"音频采集完成，原始SNR: {original_snr:.2f} dB, 加噪后SNR: {snr_before:.2f} dB, 滤波后SNR: {snr_after:.2f} dB, SNR提升: {snr_improvement:.2f} dB")
        self.progress_bar.setValue(100)
        self.capture_btn.setEnabled(True)
        self.transmit_btn.setEnabled(True)
        # 启用播放按钮
        self.play_original_btn.setEnabled(True)
        self.play_processed_btn.setEnabled(True)  # 启用播放加噪后音频按钮
        self.play_filtered_btn.setEnabled(True)
        # 启用图表按钮（因为已有SNR数据）
        self.chart_btn.setEnabled(True)
    
    def play_original_audio(self):
        """播放原始音频"""
        if self.current_audio_data is None:
            QMessageBox.warning(self, "警告", "没有可用的原始音频数据")
            return
        
        if self.play_thread and self.play_thread.isRunning():
            QMessageBox.warning(self, "警告", "音频播放正在进行中")
            return
        
        self.log("开始播放原始音频")
        try:
            # 创建并启动播放线程
            self.play_thread = AudioPlayThread(self.current_audio_data, self.audio_processor)
            self.play_thread.play_finished.connect(self.on_play_finished)
            self.play_thread.error_occurred.connect(self.on_error)
            self.play_thread.start()
        except Exception as e:
            self.log(f"播放原始音频失败: {str(e)}", is_error=True)
            QMessageBox.critical(self, "错误", f"播放原始音频失败: {str(e)}")
    
    def play_processed_audio(self):
        """播放加噪后音频"""
        if self.current_processed_data is None:
            QMessageBox.warning(self, "警告", "没有可用的加噪后音频数据")
            return
        
        if self.play_thread and self.play_thread.isRunning():
            QMessageBox.warning(self, "警告", "音频播放正在进行中")
            return
        
        self.log("开始播放加噪后音频")
        try:
            # 创建并启动播放线程
            self.play_thread = AudioPlayThread(self.current_processed_data, self.audio_processor)
            self.play_thread.play_finished.connect(self.on_play_finished)
            self.play_thread.error_occurred.connect(self.on_error)
            self.play_thread.start()
        except Exception as e:
            self.log(f"播放加噪后音频失败: {str(e)}", is_error=True)
            QMessageBox.critical(self, "错误", f"播放加噪后音频失败: {str(e)}")
    
    def play_filtered_audio(self):
        """播放滤波后音频"""
        if self.current_filtered_data is None:
            QMessageBox.warning(self, "警告", "没有可用的滤波后音频数据")
            return
        
        if self.play_thread and self.play_thread.isRunning():
            QMessageBox.warning(self, "警告", "音频播放正在进行中")
            return
        
        self.log("开始播放滤波后音频")
        try:
            # 创建并启动播放线程
            self.play_thread = AudioPlayThread(self.current_filtered_data, self.audio_processor)
            self.play_thread.play_finished.connect(self.on_play_finished)
            self.play_thread.error_occurred.connect(self.on_error)
            self.play_thread.start()
        except Exception as e:
            self.log(f"播放滤波后音频失败: {str(e)}", is_error=True)
            QMessageBox.critical(self, "错误", f"播放滤波后音频失败: {str(e)}")
    
    def on_play_finished(self):
        """播放完成回调"""
        self.log("音频播放完成")
        self.play_thread = None
    
    def start_transmission(self):
        """开始传输"""
        if self.current_filtered_data is None:
            QMessageBox.warning(self, "警告", "请先采集音频")
            return
        
        if self.transmit_thread and self.transmit_thread.isRunning():
            QMessageBox.warning(self, "警告", "传输正在进行中")
            return
        
        server_host = self.server_host_input.text()
        server_port = self.server_port_input.value()
        high_speed = self.high_speed_checkbox.isChecked()
        
        self.transmit_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        
        self.log(f"开始传输音频到 {server_host}:{server_port}, 高速模式: {high_speed}")
        
        self.transmit_thread = AudioTransmitThread(
            self.current_filtered_data,
            server_host,
            server_port,
            self.state_machine,
            self.analyzer,
            high_speed
        )
        self.transmit_thread.progress_updated.connect(self.on_progress_updated)
        self.transmit_thread.transmission_finished.connect(self.on_transmission_finished)
        self.transmit_thread.error_occurred.connect(self.on_error)
        self.transmit_thread.start()
        
        self.state_label.setText(f"TCP状态: {self.state_machine.get_state().value}")
    
    def on_transmission_finished(self, success, message):
        """传输完成回调"""
        self.log(message)
        self.progress_bar.setValue(100 if success else 0)
        self.transmit_btn.setEnabled(True)
        self.state_label.setText(f"TCP状态: {self.state_machine.get_state().value}")
        
        # 获取性能报告，保存最近10次的吞吐量和丢包率数据
        if success:
            report = self.analyzer.get_performance_report()
            
            # 保存吞吐量数据，只保留最近10次
            throughput = report.get('吞吐量（bytes/s）', 0)
            self.recent_data['throughput'].append(throughput)
            if len(self.recent_data['throughput']) > 10:
                self.recent_data['throughput'] = self.recent_data['throughput'][-10:]
            
            # 保存丢包率数据，只保留最近10次
            packet_loss_rate = report.get('丢包率（%）', 0)
            self.recent_data['packet_loss_rate'].append(packet_loss_rate)
            if len(self.recent_data['packet_loss_rate']) > 10:
                self.recent_data['packet_loss_rate'] = self.recent_data['packet_loss_rate'][-10:]
        
        # 无论传输是否成功，都启用图表按钮（因为可能有部分数据）
        self.chart_btn.setEnabled(True)
        
        if success:
            QMessageBox.information(self, "成功", message)
        else:
            QMessageBox.warning(self, "失败", message)
    
    def on_progress_updated(self, progress, message):
        """进度更新回调"""
        self.progress_bar.setValue(progress)
        if message:
            self.log(message)
    
    def on_error(self, error_msg):
        """错误回调"""
        self.log(error_msg, is_error=True)
        QMessageBox.critical(self, "错误", error_msg)
        self.capture_btn.setEnabled(True)
        self.transmit_btn.setEnabled(True)
    
    def show_stats(self):
        """显示统计信息（文本形式）"""
        try:
            # 获取性能报告
            report = self.analyzer.get_performance_report()
            stats_text = "性能统计报告\n" + "=" * 40 + "\n"
            for key, value in report.items():
                stats_text += f"{key}: {value}\n"
            
            # 显示文本统计信息
            QMessageBox.information(self, "性能统计", stats_text)
        except Exception as e:
            logger.error(f"显示统计信息失败: {e}")
            QMessageBox.critical(self, "错误", f"显示统计信息失败: {e}")
    
    def show_chart(self):
        """显示统计图表"""
        try:
            # 如果没有数据，显示提示信息
            if self.recent_data['audio_count'] == 0:
                QMessageBox.information(self, "提示", "没有足够的数据生成图表，请先采集或传输音频")
                return
            
            # 动态导入matplotlib，避免在程序启动时就加载，减少与PyQt5的冲突
            import matplotlib
            # 设置非交互后端，避免GUI冲突
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
            
            # 设置中文支持
            plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'DejaVu Sans']
            plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题
            
            # 创建图表
            fig, axs = plt.subplots(2, 2, figsize=(12, 10))
            fig.suptitle('性能统计图表', fontsize=16)
            
            # 1. SNR对比图表
            ax = axs[0, 0]
            ax.set_title('最近10次音频SNR对比')
            ax.set_xlabel('音频序号')
            ax.set_ylabel('SNR (dB)')
            
            # 准备数据
            x_values = list(range(1, len(self.recent_data['snr_before']) + 1))
            
            # 这里我们需要获取原始SNR数据，由于recent_data中没有保存原始SNR，我们需要从self.snr_data中获取
            # 为了简化，我们可以假设每个audio_count对应一个原始SNR，这里我们只显示当前的原始SNR
            # 注意：如果需要完整的历史数据，需要修改recent_data结构来保存原始SNR
            ax.plot(x_values, self.recent_data['snr_before'], marker='o', label='滤波前SNR', color='salmon')
            ax.plot(x_values, self.recent_data['snr_after'], marker='s', label='滤波后SNR', color='lightcoral')
            ax.plot(x_values, self.recent_data['snr_improvement'], marker='^', label='SNR提升', color='green')
            
            # 添加原始SNR到图例（使用点线表示）
            # 由于我们没有完整的历史原始SNR数据，我们可以用一条水平线表示当前原始SNR
            if 'original_snr' in self.snr_data:
                ax.axhline(y=self.snr_data['original_snr'], linestyle='--', color='blue', label=f'当前原始SNR ({self.snr_data["original_snr"]:.1f} dB)')
            
            ax.legend()
            ax.grid(True, alpha=0.3)
            
            # 2. 吞吐量图表
            ax = axs[0, 1]
            ax.set_title('最近10次音频吞吐量')
            ax.set_xlabel('音频序号')
            ax.set_ylabel('吞吐量 (bytes/s)')
            
            if self.recent_data['throughput']:
                x_values = list(range(1, len(self.recent_data['throughput']) + 1))
                ax.plot(x_values, self.recent_data['throughput'], marker='o', color='skyblue')
            else:
                ax.text(0.5, 0.5, '暂无吞吐量数据', ha='center', va='center', transform=ax.transAxes, fontsize=12)
            ax.grid(True, alpha=0.3)
            
            # 3. 丢包率图表
            ax = axs[1, 0]
            ax.set_title('最近10次音频丢包率')
            ax.set_xlabel('音频序号')
            ax.set_ylabel('丢包率 (%)')
            
            if self.recent_data['packet_loss_rate']:
                x_values = list(range(1, len(self.recent_data['packet_loss_rate']) + 1))
                ax.plot(x_values, self.recent_data['packet_loss_rate'], marker='o', color='mediumpurple')
            else:
                ax.text(0.5, 0.5, '暂无丢包率数据', ha='center', va='center', transform=ax.transAxes, fontsize=12)
            ax.grid(True, alpha=0.3)
            
            # 4. 综合统计图表
            ax = axs[1, 1]
            ax.set_title('综合统计')
            ax.set_xlabel('统计项')
            ax.set_ylabel('数值')
            
            # 综合统计数据
            stats_labels = ['音频采集次数', '平均SNR提升']
            stats_values = [
                self.recent_data['audio_count'],
                sum(self.recent_data['snr_improvement']) / len(self.recent_data['snr_improvement']) if self.recent_data['snr_improvement'] else 0
            ]
            
            bars = ax.bar(stats_labels, stats_values, color=['lightgreen', 'salmon'])
            ax.grid(True, alpha=0.3)
            
            # 添加数值标签
            for bar, v in zip(bars, stats_values):
                height = bar.get_height()
                ax.text(bar.get_x() + bar.get_width()/2., height + 0.5, f'{v:.2f}', ha='center', va='bottom')
            
            # 调整布局
            plt.tight_layout()
            plt.subplots_adjust(top=0.9)
            
            # 保存图表为临时文件，避免直接显示
            import tempfile
            import os
            
            # 创建临时文件
            temp_dir = tempfile.gettempdir()
            temp_file = os.path.join(temp_dir, f"stats_chart_{id(self)}.png")
            
            # 保存图表
            plt.savefig(temp_file, dpi=100, bbox_inches='tight')
            
            # 关闭图表，释放资源
            plt.close(fig)
            
            # 使用系统默认图片查看器打开图表
            import subprocess
            subprocess.Popen(['start', temp_file], shell=True)
            
        except Exception as e:
            logger.error(f"显示图表失败: {e}")
            QMessageBox.critical(
                self, 
                "图表显示失败", 
                f"无法显示图表: {str(e)}\n\n建议: 您可以使用'查看统计'功能查看文本形式的统计信息。"
            )
    
    def log(self, message, is_error=False):
        """添加日志"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        prefix = "[错误]" if is_error else "[信息]"
        log_message = f"{timestamp} {prefix} {message}"
        self.log_text.append(log_message)
        
        if is_error:
            logger.error(message)
        else:
            logger.info(message)
    
    def closeEvent(self, event):
        """关闭事件"""
        if self.capture_thread and self.capture_thread.isRunning():
            self.capture_thread.stop()
            self.capture_thread.wait()
        
        if self.transmit_thread and self.transmit_thread.isRunning():
            self.transmit_thread.wait()
        
        if self.audio_processor:
            self.audio_processor.cleanup()
        
        event.accept()


def main():
    # 确保使用PyQt5而不是PyQt6
    import os
    
    # 解决Qt平台插件问题 - 使用测试脚本中验证过的方法
    try:
        from PyQt5 import QtCore
        # 设置正确的插件路径
        qt_plugins_path = os.path.join(os.path.dirname(QtCore.__file__), 'Qt5', 'plugins')
        if os.path.exists(os.path.join(qt_plugins_path, 'platforms')):
            os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = qt_plugins_path
            print(f"已设置QT_QPA_PLATFORM_PLUGIN_PATH: {qt_plugins_path}")
    except Exception as e:
        logger.error(f"设置Qt插件路径失败: {e}")
    
    # 确保使用PyQt5
    os.environ['QT_API'] = 'pyqt5'
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    
    # 禁用OpenGL以避免其他问题
    os.environ['QT_OPENGL'] = 'software'
    
    app = QApplication(sys.argv)
    window = ClientWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()

