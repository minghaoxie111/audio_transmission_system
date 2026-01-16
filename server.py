"""
服务器端程序
实现TCP服务器，接收音频数据，进行数据缓存、出错反馈、音频保存
"""
import socket
import threading
import os
import time
import logging
import sys
import warnings
# 屏蔽sipPyTypeDict()弃用警告
warnings.filterwarnings('ignore', message='sipPyTypeDict() is deprecated', category=DeprecationWarning)
from queue import Queue
from datetime import datetime

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QTextEdit, QLabel, 
                             QTableWidget, QTableWidgetItem, QHeaderView,
                             QMessageBox, QGroupBox)
from PyQt5.QtCore import Qt, QThread, pyqtSignal

from config import SERVER_CONFIG
from tcp_state_machine import TCPStateMachine, TCPState
from performance_analyzer import PerformanceAnalyzer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AudioReceiverThread(QThread):
    """音频接收线程"""
    data_received = pyqtSignal(str, int, float)  # filename, size, time
    error_occurred = pyqtSignal(str)
    connection_status = pyqtSignal(str)
    
    def __init__(self, client_socket, address, data_dir, analyzer):
        super().__init__()
        self.client_socket = client_socket
        self.address = address
        self.data_dir = data_dir
        # 为每个客户端连接创建独立的状态机实例
        self.state_machine = TCPStateMachine(is_server=True)
        self.analyzer = analyzer
        self.running = True
        
    def run(self):
        """接收数据"""
        try:
            # 状态转换：LISTEN -> SYN_RECEIVED -> ESTABLISHED
            # 当accept()被调用时，表示收到SYN，进入SYN_RECEIVED状态
            self.state_machine.transition('syn_received')
            # 当连接建立后，收到ACK，进入ESTABLISHED状态
            self.state_machine.transition('ack_received')
            self.connection_status.emit(f"客户端 {self.address} 已连接")
            
            # 接收文件信息（文件名、文件大小）
            file_info = self.client_socket.recv(1024).decode('utf-8')
            if not file_info:
                return
            
            # 解析文件信息，添加错误处理
            try:
                parts = file_info.split('|')
                if len(parts) != 2:
                    raise ValueError("文件信息格式错误，应为 '文件名|文件大小'")
                filename, file_size_str = parts
                file_size = int(file_size_str)
                if file_size <= 0:
                    raise ValueError(f"文件大小无效: {file_size}")
            except (ValueError, IndexError) as e:
                logger.error(f"文件信息解析失败: {e}, 接收到的信息: {file_info}")
                self.error_occurred.emit(f"文件信息解析失败: {e}")
                return
            
            # 生成保存文件名（添加时间戳）
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_name = os.path.splitext(filename)[0]
            ext = os.path.splitext(filename)[1]
            save_filename = f"{base_name}_{timestamp}{ext}"
            save_path = os.path.join(self.data_dir, save_filename)
            
            # 接收文件数据
            start_time = time.time()
            received_size = 0
            packet_id = 0
            
            with open(save_path, 'wb') as f:
                while received_size < file_size and self.running:
                    try:
                        data = self.client_socket.recv(SERVER_CONFIG['BUFFER_SIZE'])
                        if not data:
                            break
                        
                        f.write(data)
                        received_size += len(data)
                        packet_id += 1
                        
                        # 记录传输
                        transmission_time = time.time() - start_time
                        self.analyzer.record_transmission(
                            packet_id=packet_id,
                            packet_size=len(data),
                            received=True,
                            transmission_time=transmission_time / packet_id
                        )
                        
                        # 发送确认（模拟ACK）
                        ack = f"ACK|{packet_id}"
                        self.client_socket.send(ack.encode('utf-8'))
                        
                    except Exception as e:
                        logger.error(f"接收数据错误: {e}")
                        self.analyzer.record_transmission(
                            packet_id=packet_id + 1,
                            packet_size=0,
                            received=False,
                            error_message=str(e)
                        )
                        self.error_occurred.emit(f"接收错误: {str(e)}")
                        break
            
            total_time = time.time() - start_time
            
            if received_size == file_size:
                # 记录音频文件
                self.analyzer.record_audio_file(
                    save_filename, file_size, total_time, True
                )
                self.data_received.emit(save_filename, file_size, total_time)
                logger.info(f"文件接收完成: {save_filename}, 大小: {file_size}, 时间: {total_time:.2f}秒")
            else:
                self.error_occurred.emit(f"文件接收不完整: {received_size}/{file_size}")
                
        except Exception as e:
            logger.error(f"接收线程错误: {e}")
            self.error_occurred.emit(f"接收错误: {str(e)}")
        finally:
            self.client_socket.close()
            self.state_machine.transition('close')
            self.connection_status.emit(f"客户端 {self.address} 已断开")
    
    def stop(self):
        """停止接收"""
        self.running = False


class ServerWindow(QMainWindow):
    """服务器端主窗口"""
    
    def __init__(self):
        super().__init__()
        self.server_socket = None
        self.server_thread = None
        self.clients = []
        # 服务器主状态机（用于监听状态）
        self.server_state_machine = TCPStateMachine(is_server=True)
        self.analyzer = PerformanceAnalyzer()
        self.init_ui()
        self.setup_data_dir()
        
    def init_ui(self):
        """初始化UI"""
        self.setWindowTitle("音频通信服务器")
        self.setGeometry(100, 100, 1000, 700)
        
        # 主窗口部件
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        
        # 控制面板
        control_group = QGroupBox("服务器控制")
        control_layout = QHBoxLayout()
        
        self.start_btn = QPushButton("启动服务器")
        self.start_btn.clicked.connect(self.start_server)
        self.stop_btn = QPushButton("停止服务器")
        self.stop_btn.clicked.connect(self.stop_server)
        self.stop_btn.setEnabled(False)
        self.stats_btn = QPushButton("查看统计")
        self.stats_btn.clicked.connect(self.show_stats)
        self.reset_btn = QPushButton("重置统计")
        self.reset_btn.clicked.connect(self.reset_stats)
        
        control_layout.addWidget(self.start_btn)
        control_layout.addWidget(self.stop_btn)
        control_layout.addWidget(self.stats_btn)
        control_layout.addWidget(self.reset_btn)
        control_layout.addStretch()
        
        control_group.setLayout(control_layout)
        layout.addWidget(control_group)
        
        # 状态信息
        status_group = QGroupBox("服务器状态")
        status_layout = QVBoxLayout()
        
        self.status_label = QLabel("状态: 未启动")
        self.connection_label = QLabel("连接数: 0")
        self.state_label = QLabel(f"TCP状态: {self.server_state_machine.get_state().value}")
        
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.connection_label)
        status_layout.addWidget(self.state_label)
        status_group.setLayout(status_layout)
        layout.addWidget(status_group)
        
        # 日志区域
        log_group = QGroupBox("服务器日志")
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)
        
        # 文件列表
        file_group = QGroupBox("接收的文件")
        file_layout = QVBoxLayout()
        self.file_table = QTableWidget()
        self.file_table.setColumnCount(4)
        self.file_table.setHorizontalHeaderLabels(["文件名", "大小 (字节)", "接收时间 (秒)", "状态"])
        self.file_table.horizontalHeader().setStretchLastSection(True)
        file_layout.addWidget(self.file_table)
        file_group.setLayout(file_layout)
        layout.addWidget(file_group)
        
        self.log("服务器初始化完成")
        
    def setup_data_dir(self):
        """设置数据目录"""
        self.data_dir = SERVER_CONFIG['DATA_DIR']
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir)
            self.log(f"创建数据目录: {self.data_dir}")
    
    def start_server(self):
        """启动服务器"""
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((SERVER_CONFIG['HOST'], SERVER_CONFIG['PORT']))
            self.server_socket.listen(SERVER_CONFIG['MAX_CONNECTIONS'])
            
            # 服务器启动后进入LISTEN状态（已在初始化时设置）
            # 不需要额外的状态转换，因为服务器状态机初始状态就是LISTEN
            self.log(f"服务器启动在 {SERVER_CONFIG['HOST']}:{SERVER_CONFIG['PORT']}")
            
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.status_label.setText("状态: 运行中")
            self.state_label.setText(f"TCP状态: {self.server_state_machine.get_state().value}")
            
            # 启动服务器线程
            self.server_thread = threading.Thread(target=self.accept_clients, daemon=True)
            self.server_thread.start()
            
        except Exception as e:
            self.log(f"启动服务器失败: {str(e)}")
            QMessageBox.critical(self, "错误", f"启动服务器失败: {str(e)}")
    
    def accept_clients(self):
        """接受客户端连接"""
        while self.server_socket:
            try:
                client_socket, address = self.server_socket.accept()
                self.log(f"新客户端连接: {address}")
                
                # 创建接收线程（每个客户端连接有独立的状态机）
                receiver = AudioReceiverThread(
                    client_socket, address, self.data_dir,
                    self.analyzer
                )
                receiver.data_received.connect(self.on_data_received)
                receiver.error_occurred.connect(self.on_error)
                receiver.connection_status.connect(self.on_connection_status)
                receiver.start()
                
                self.clients.append(receiver)
                self.update_connection_count()
                
            except Exception as e:
                if self.server_socket:
                    logger.error(f"接受连接错误: {e}")
    
    def stop_server(self):
        """停止服务器"""
        try:
            # 停止所有客户端连接
            for client in self.clients:
                client.stop()
            self.clients.clear()
            
            if self.server_socket:
                self.server_socket.close()
                self.server_socket = None
            
            self.server_state_machine.reset()
            self.log("服务器已停止")
            
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.status_label.setText("状态: 已停止")
            self.state_label.setText(f"TCP状态: {self.server_state_machine.get_state().value}")
            self.update_connection_count()
            
        except Exception as e:
            self.log(f"停止服务器失败: {str(e)}")
    
    def on_data_received(self, filename, size, time_taken):
        """数据接收完成回调"""
        self.log(f"文件接收完成: {filename}, 大小: {size} 字节, 时间: {time_taken:.2f} 秒")
        self.add_file_to_table(filename, size, time_taken, "成功")
    
    def on_error(self, error_msg):
        """错误回调"""
        self.log(f"错误: {error_msg}", is_error=True)
    
    def on_connection_status(self, status):
        """连接状态回调"""
        self.log(status)
        self.update_connection_count()
    
    def add_file_to_table(self, filename, size, time_taken, status):
        """添加文件到表格"""
        row = self.file_table.rowCount()
        self.file_table.insertRow(row)
        self.file_table.setItem(row, 0, QTableWidgetItem(filename))
        self.file_table.setItem(row, 1, QTableWidgetItem(str(size)))
        self.file_table.setItem(row, 2, QTableWidgetItem(f"{time_taken:.2f}"))
        self.file_table.setItem(row, 3, QTableWidgetItem(status))
    
    def update_connection_count(self):
        """更新连接数"""
        active_connections = sum(1 for c in self.clients if c.isRunning())
        self.connection_label.setText(f"连接数: {active_connections}")
    
    def show_stats(self):
        """显示统计信息"""
        report = self.analyzer.get_performance_report()
        stats_text = "性能统计报告\n" + "=" * 40 + "\n"
        for key, value in report.items():
            stats_text += f"{key}: {value}\n"
        
        QMessageBox.information(self, "性能统计", stats_text)
    
    def reset_stats(self):
        """重置统计"""
        reply = QMessageBox.question(self, "确认", "确定要重置统计信息吗？",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.analyzer.reset_stats()
            self.file_table.setRowCount(0)
            self.log("统计信息已重置")
    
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
        self.stop_server()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = ServerWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()


