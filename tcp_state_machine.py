"""
TCP状态机实现模块
参考TCP协议的状态切换过程实现连接状态管理
"""
import enum
import logging
import threading
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TCPState(enum.Enum):
    """TCP连接状态枚举"""
    CLOSED = "CLOSED"           # 关闭状态
    LISTEN = "LISTEN"           # 监听状态
    SYN_SENT = "SYN_SENT"       # SYN已发送
    SYN_RECEIVED = "SYN_RECEIVED"  # SYN已接收
    ESTABLISHED = "ESTABLISHED"  # 连接已建立
    FIN_WAIT_1 = "FIN_WAIT_1"   # FIN等待1
    FIN_WAIT_2 = "FIN_WAIT_2"   # FIN等待2
    CLOSE_WAIT = "CLOSE_WAIT"   # 关闭等待
    CLOSING = "CLOSING"         # 正在关闭
    LAST_ACK = "LAST_ACK"       # 最后确认
    TIME_WAIT = "TIME_WAIT"     # 时间等待


class TCPStateMachine:
    """TCP状态机类"""
    
    def __init__(self, is_server=False):
        self.state = TCPState.CLOSED if not is_server else TCPState.LISTEN
        self.is_server = is_server
        self.lock = threading.Lock()
        self.state_history = []
        self.transition_callbacks = {}
        
    def get_state(self):
        """获取当前状态"""
        with self.lock:
            return self.state
    
    def transition(self, event, data=None):
        """
        状态转换
        :param event: 事件名称（如 'connect', 'accept', 'close', 'send', 'receive'）
        :param data: 附加数据
        :return: True表示状态已转换，False表示状态未改变
        """
        with self.lock:
            old_state = self.state
            new_state = self._state_transition_logic(old_state, event)
            
            if new_state != old_state:
                self.state = new_state
                self.state_history.append({
                    'time': time.time(),
                    'from': old_state.value,
                    'to': new_state.value,
                    'event': event
                })
                logger.info(f"状态转换: {old_state.value} -> {new_state.value} (事件: {event})")
                
                # 执行状态转换回调
                callback_key = f"{old_state.value}_{new_state.value}"
                if callback_key in self.transition_callbacks:
                    try:
                        self.transition_callbacks[callback_key](data)
                    except Exception as e:
                        logger.error(f"状态转换回调执行失败: {e}")
                
                return True
            else:
                # 状态未改变，可能是无效事件（已在_state_transition_logic中记录警告）
                return False
    
    def _state_transition_logic(self, current_state, event):
        """
        状态转换逻辑
        参考TCP协议的状态转换图
        """
        if self.is_server:
            # 服务器端状态转换
            if current_state == TCPState.LISTEN:
                if event == 'accept' or event == 'syn_received':
                    return TCPState.SYN_RECEIVED
            elif current_state == TCPState.SYN_RECEIVED:
                if event == 'ack_received':
                    return TCPState.ESTABLISHED
            elif current_state == TCPState.ESTABLISHED:
                if event == 'fin_received':
                    return TCPState.CLOSE_WAIT
                elif event == 'close':
                    return TCPState.FIN_WAIT_1
            elif current_state == TCPState.CLOSE_WAIT:
                if event == 'close':
                    return TCPState.LAST_ACK
            elif current_state == TCPState.LAST_ACK:
                if event == 'ack_received':
                    return TCPState.CLOSED
            elif current_state == TCPState.FIN_WAIT_1:
                if event == 'ack_received':
                    return TCPState.FIN_WAIT_2
                elif event == 'fin_received':
                    return TCPState.CLOSING
            elif current_state == TCPState.FIN_WAIT_2:
                if event == 'fin_received':
                    return TCPState.TIME_WAIT
            elif current_state == TCPState.CLOSING:
                if event == 'ack_received':
                    return TCPState.TIME_WAIT
            elif current_state == TCPState.TIME_WAIT:
                if event == 'timeout':
                    return TCPState.CLOSED
        else:
            # 客户端状态转换
            if current_state == TCPState.CLOSED:
                if event == 'connect':
                    return TCPState.SYN_SENT
            elif current_state == TCPState.SYN_SENT:
                if event == 'syn_ack_received':
                    return TCPState.ESTABLISHED
            elif current_state == TCPState.ESTABLISHED:
                if event == 'close':
                    return TCPState.FIN_WAIT_1
            elif current_state == TCPState.FIN_WAIT_1:
                if event == 'ack_received':
                    return TCPState.FIN_WAIT_2
                elif event == 'fin_received':
                    return TCPState.CLOSING
            elif current_state == TCPState.FIN_WAIT_2:
                if event == 'fin_received':
                    return TCPState.TIME_WAIT
            elif current_state == TCPState.CLOSING:
                if event == 'ack_received':
                    return TCPState.TIME_WAIT
            elif current_state == TCPState.TIME_WAIT:
                if event == 'timeout':
                    return TCPState.CLOSED
        
        # 如果事件在当前状态下无效，记录警告
        if current_state != TCPState.CLOSED and current_state != TCPState.LISTEN:
            logger.warning(f"无效的状态转换事件: 当前状态={current_state.value}, 事件={event}")
        
        return current_state
    
    def register_callback(self, from_state, to_state, callback):
        """注册状态转换回调函数"""
        callback_key = f"{from_state.value}_{to_state.value}"
        self.transition_callbacks[callback_key] = callback
    
    def get_state_history(self):
        """获取状态历史"""
        with self.lock:
            return self.state_history.copy()
    
    def reset(self):
        """重置状态机"""
        with self.lock:
            self.state = TCPState.CLOSED if not self.is_server else TCPState.LISTEN
            self.state_history.clear()


