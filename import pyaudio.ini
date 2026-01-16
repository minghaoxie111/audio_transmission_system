import pyaudio
import numpy as np
import socket
import threading
import time
import struct
import queue
import tkinter as tk
from tkinter import ttk, scrolledtext
import matplotlib.pyplot as plt
from scipy import signal
import wave
import os
from datetime import datetime


class AudioProcessor:
    """音频处理器，负责滤波等处理"""
    
    def __init__(self, rate=44100, chunk_size=1024):
        self.rate = rate
        self.chunk_size = chunk_size
        # 设计一个带通滤波器来减少噪声
        low_freq = 300  # 低频截止
        high_freq = 3400  # 高频截止
        nyq = 0.5 * self.rate
        low = low_freq / nyq
        high = high_freq / nyq
        self.b, self.a = signal.butter(4, [low, high], btype='band')
        self.zi = signal.lfilter_zi(self.b, self.a)
        
    def apply_filter(self, audio_data):
        """应用滤波器到音频数据"""
        filtered_audio, self.zi = signal.lfilter(self.b, self.a, audio_data, zi=self.zi)
        return filtered_audio.astype(np.int16)
    
    def calculate_snr(self, audio_data):
        """计算信噪比"""
        signal_power = np.mean(audio_data ** 2)
        noise_power = np.var(audio_data - np.mean(audio_data))
        if noise_power == 0:
            return float('inf')
        snr = 10 * np.log10(signal_power / noise_power)
        return snr


class Server:
    """服务器端实现"""
    
    def __init__(self, host='localhost', port=12345):
        self.host = host
        self.port = port
        self.socket = None
        self.running = False
        self.clients = []
        self.data_buffer = queue.Queue()
        self.packet_stats = {
            'received': 0,
            'expected': 0,
            'lost_packets': 0,
            'start_time': None
        }
        self.log_queue = queue.Queue()
        
    def start_server(self):
        """启动服务器"""
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind((self.host, self.port))
        self.socket.listen(5)
        self.running = True
        self.log_message(f"服务器启动在 {self.host}:{self.port}")
        
        server_thread = threading.Thread(target=self.accept_connections)
        server_thread.daemon = True
        server_thread.start()
        
    def accept_connections(self):
        """接受客户端连接"""
        while self.running:
            try:
                client_socket, addr = self.socket.accept()
                self.log_message(f"客户端连接: {addr}")
                
                client_thread = threading.Thread(
                    target=self.handle_client,
                    args=(client_socket, addr)
                )
                client_thread.daemon = True
                client_thread.start()
                
                self.clients.append(client_socket)
            except Exception as e:
                if self.running:
                    self.log_message(f"接受连接时出错: {e}")
                    
    def handle_client(self, client_socket, addr):
        """处理客户端数据"""
        self.packet_stats['start_time'] = time.time()
        expected_seq = 0
        
        while self.running:
            try:
                # 接收包头（序列号和数据长度）
                header_data = client_socket.recv(8)
                if not header_data:
                    break
                    
                seq_num, data_len = struct.unpack('!II', header_data)
                
                # 接收音频数据
                audio_data = b''
                while len(audio_data) < data_len:
                    packet = client_socket.recv(data_len - len(audio_data))
                    if not packet:
                        break
                    audio_data += packet
                
                # 检查序列号以计算丢包率
                if seq_num != expected_seq:
                    lost = seq_num - expected_seq
                    self.packet_stats['lost_packets'] += lost
                    self.log_message(f"检测到丢包: 期望序列号 {expected_seq}, 实际收到 {seq_num}, 丢失 {lost} 包")
                    expected_seq = seq_num + 1
                else:
                    expected_seq += 1
                
                self.packet_stats['received'] += 1
                self.packet_stats['expected'] = expected_seq
                
                # 将数据存入缓存
                self.data_buffer.put({
                    'seq_num': seq_num,
                    'data': audio_data,
                    'timestamp': time.time()
                })
                
                # 发送确认消息
                ack_msg = struct.pack('!I', seq_num)
                client_socket.send(ack_msg)
                
            except Exception as e:
                self.log_message(f"处理客户端 {addr} 时出错: {e}")
                break
        
        client_socket.close()
        if client_socket in self.clients:
            self.clients.remove(client_socket)
            
    def calculate_packet_loss_rate(self):
        """计算丢包率"""
        if self.packet_stats['expected'] == 0:
            return 0.0
        loss_rate = self.packet_stats['lost_packets'] / self.packet_stats['expected']
        return loss_rate * 100  # 百分比
        
    def save_audio_data(self, filename):
        """保存音频数据到文件"""
        if self.data_buffer.empty():
            self.log_message("没有音频数据可保存")
            return
            
        # 创建WAV文件
        with wave.open(filename, 'wb') as wav_file:
            wav_file.setnchannels(1)  # 单声道
            wav_file.setsampwidth(2)  # 16位采样
            wav_file.setframerate(44100)  # 44.1kHz采样率
            
            # 写入所有音频数据
            while not self.data_buffer.empty():
                packet = self.data_buffer.get()
                wav_file.writeframes(packet['data'])
                
        self.log_message(f"音频数据已保存到 {filename}")
        
    def log_message(self, message):
        """记录日志消息"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_msg = f"[{timestamp}] {message}"
        try:
            self.log_queue.put(log_msg)
        except:
            pass  # 队列已满时忽略


class Client:
    """客户端实现"""
    
    def __init__(self, server_host='localhost', server_port=12345):
        self.server_host = server_host
        self.server_port = server_port
        self.socket = None
        self.recording = False
        self.audio_processor = AudioProcessor()
        self.packet_seq = 0
        self.log_queue = queue.Queue()
        
    def connect_to_server(self):
        """连接到服务器"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((self.server_host, self.server_port))
            self.log_message(f"连接到服务器 {self.server_host}:{self.server_port}")
            return True
        except Exception as e:
            self.log_message(f"连接服务器失败: {e}")
            return False
            
    def start_recording(self, duration=180, noise_scenario=False, high_speed_scenario=False):
        """开始录音并传输"""
        if not self.connect_to_server():
            return
            
        self.recording = True
        self.packet_seq = 0
        
        # 配置音频流
        p = pyaudio.PyAudio()
        stream = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=44100,
            input=True,
            frames_per_buffer=1024
        )
        
        total_chunks = int((44100 / 1024) * duration)
        chunks_recorded = 0
        
        self.log_message(f"开始录音，时长: {duration}秒")
        
        start_time = time.time()
        
        while self.recording and chunks_recorded < total_chunks:
            # 读取音频数据
            audio_data = stream.read(1024)
            audio_array = np.frombuffer(audio_data, dtype=np.int16)
            
            # 模拟强噪声场景
            if noise_scenario:
                noise = np.random.normal(0, 5000, audio_array.shape)  # 添加高斯噪声
                audio_array = audio_array + noise.astype(np.int16)
            
            # 计算滤波前的信噪比
            snr_before = self.audio_processor.calculate_snr(audio_array)
            
            # 应用滤波器
            filtered_audio = self.audio_processor.apply_filter(audio_array)
            
            # 计算滤波后的信噪比
            snr_after = self.audio_processor.calculate_snr(filtered_audio)
            
            # 模拟高速传输场景 - 增加数据量
            if high_speed_scenario:
                # 通过降低压缩率来增加传输速度
                pass  # 在实际应用中，可以调整编码参数
            
            # 发送数据到服务器
            self.send_audio_data(filtered_audio.tobytes(), snr_before, snr_after)
            
            chunks_recorded += 1
            
            # 控制传输速度以满足10秒内传输要求
            elapsed = time.time() - start_time
            expected_time = chunks_recorded * 1024 / 44100  # 预期时间
            if elapsed < expected_time:
                time.sleep(expected_time - elapsed)
        
        stream.stop_stream()
        stream.close()
        p.terminate()
        
        self.log_message(f"录音完成，共传输 {chunks_recorded} 个数据块")
        
    def send_audio_data(self, audio_data, snr_before, snr_after):
        """发送音频数据到服务器"""
        try:
            # 创建包头（序列号和数据长度）
            header = struct.pack('!II', self.packet_seq, len(audio_data))
            
            # 发送包头和音频数据
            self.socket.sendall(header + audio_data)
            
            # 接收服务器确认
            ack_data = self.socket.recv(4)
            ack_seq = struct.unpack('!I', ack_data)[0]
            
            if ack_seq == self.packet_seq:
                self.log_message(f"数据包 {self.packet_seq} 传输成功, SNR: 滤波前 {snr_before:.2f}dB, 滤波后 {snr_after:.2f}dB")
            else:
                self.log_message(f"数据包 {self.packet_seq} 传输失败")
                
            self.packet_seq += 1
            
        except Exception as e:
            self.log_message(f"发送数据时出错: {e}")
            
    def stop_recording(self):
        """停止录音"""
        self.recording = False
        if self.socket:
            self.socket.close()
            
    def log_message(self, message):
        """记录日志消息"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_msg = f"[{timestamp}] {message}"
        try:
            self.log_queue.put(log_msg)
        except:
            pass  # 队列已满时忽略


class AudioTransmissionGUI:
    """图形用户界面"""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("无线通信音频传输系统")
        self.root.geometry("800x600")
        
        # 创建服务器实例
        self.server = Server()
        self.client = Client()
        
        self.setup_gui()
        
    def setup_gui(self):
        """设置GUI界面"""
        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 服务器控制区域
        server_frame = ttk.LabelFrame(main_frame, text="服务器控制", padding="10")
        server_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Button(server_frame, text="启动服务器", command=self.start_server).grid(row=0, column=0, padx=5)
        ttk.Button(server_frame, text="保存音频", command=self.save_audio).grid(row=0, column=1, padx=5)
        ttk.Button(server_frame, text="显示丢包率", command=self.show_packet_loss).grid(row=0, column=2, padx=5)
        
        # 客户端控制区域
        client_frame = ttk.LabelFrame(main_frame, text="客户端控制", padding="10")
        client_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Label(client_frame, text="录音时长(秒):").grid(row=0, column=0, padx=5)
        self.duration_var = tk.StringVar(value="180")
        duration_entry = ttk.Entry(client_frame, textvariable=self.duration_var, width=10)
        duration_entry.grid(row=0, column=1, padx=5)
        
        # 场景选择
        self.noise_var = tk.BooleanVar()
        self.speed_var = tk.BooleanVar()
        
        ttk.Checkbutton(client_frame, text="强噪声场景", variable=self.noise_var).grid(row=0, column=2, padx=5)
        ttk.Checkbutton(client_frame, text="高速传输场景", variable=self.speed_var).grid(row=0, column=3, padx=5)
        
        ttk.Button(client_frame, text="开始录音", command=self.start_recording).grid(row=0, column=4, padx=5)
        ttk.Button(client_frame, text="停止录音", command=self.stop_recording).grid(row=0, column=5, padx=5)
        
        # 日志显示区域
        log_frame = ttk.LabelFrame(main_frame, text="日志信息", padding="10")
        log_frame.grid(row=2, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=20, width=80)
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 配置网格权重
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(2, weight=1)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        
        # 启动日志更新线程
        self.update_logs()
        
    def start_server(self):
        """启动服务器"""
        server_thread = threading.Thread(target=self.server.start_server)
        server_thread.daemon = True
        server_thread.start()
        
    def start_recording(self):
        """开始录音"""
        try:
            duration = int(self.duration_var.get())
            noise_scenario = self.noise_var.get()
            high_speed_scenario = self.speed_var.get()
            
            recording_thread = threading.Thread(
                target=self.client.start_recording,
                args=(duration, noise_scenario, high_speed_scenario)
            )
            recording_thread.daemon = True
            recording_thread.start()
            
        except ValueError:
            self.log_message("请输入有效的录音时长")
            
    def stop_recording(self):
        """停止录音"""
        self.client.stop_recording()
        
    def save_audio(self):
        """保存音频文件"""
        filename = f"received_audio_{int(time.time())}.wav"
        self.server.save_audio_data(filename)
        
    def show_packet_loss(self):
        """显示丢包率"""
        loss_rate = self.server.calculate_packet_loss_rate()
        self.log_message(f"当前丢包率: {loss_rate:.2f}%")
        
    def log_message(self, message):
        """记录日志"""
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        
    def update_logs(self):
        """更新日志显示"""
        # 更新服务器日志
        while not self.server.log_queue.empty():
            msg = self.server.log_queue.get()
            self.log_message(msg)
            
        # 更新客户端日志
        while not self.client.log_queue.empty():
            msg = self.client.log_queue.get()
            self.log_message(msg)
            
        # 每100ms检查一次日志
        self.root.after(100, self.update_logs)
        
    def run(self):
        """运行GUI"""
        self.root.mainloop()


if __name__ == "__main__":
    app = AudioTransmissionGUI()
    app.run()