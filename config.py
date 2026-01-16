# 系统配置文件

# 音频采集配置
AUDIO_CONFIG = {
    'CHUNK': 1024,              # 每次读取的帧数
    'FORMAT': 'int16',          # 音频格式
    'CHANNELS': 1,              # 单声道
    'RATE': 44100,              # 采样率
    'DURATION': 180,            # 录音时长（秒）- 3分钟
    'TRANSMIT_TIMEOUT': 10,     # 传输超时时间（秒）
}

# 服务器配置
SERVER_CONFIG = {
    'HOST': 'localhost',        # 服务器地址
    'PORT': 8888,               # 服务器端口
    'BUFFER_SIZE': 4096,        # 缓冲区大小
    'MAX_CONNECTIONS': 5,       # 最大连接数
    'DATA_DIR': 'audio_data',   # 音频数据保存目录
}

# 滤波配置
FILTER_CONFIG = {
    'LOWCUT': 80.0,             # 低通滤波截止频率
    'HIGHCUT': 8000.0,          # 高通滤波截止频率
    'ORDER': 5,                 # 滤波器阶数
}

# 性能统计配置
PERFORMANCE_CONFIG = {
    'STATS_DURATION': 3600,     # 统计时长（秒）- 1小时
    'PACKET_SIZE': 4096,        # 数据包大小
}

# 模拟场景配置
SIMULATION_CONFIG = {
    'HIGH_NOISE_MODE': False,   # 强噪声模式
    'HIGH_SPEED_MODE': False,   # 高速传输模式
    'NOISE_LEVEL': 0.1,         # 噪声水平（0-1）
    'TRANSMISSION_SPEED': 1.0,  # 传输速度倍数
}




