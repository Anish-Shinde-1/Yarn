import socket
from dataclasses import dataclass, field
from typing import Optional, Tuple, Dict
import threading
import time

@dataclass
class ClientSession:
    username : str
    address: Tuple[str, int]
    conn : socket.socket 
    last_active : float = field(default_factory=time.time)
    room : Optional[str] = None
    buffer : bytearray = field(default_factory=bytearray)
    stream_lock : threading.Lock = field(default_factory=threading.Lock)
    
    def ping(self):
        self.last_active = time.time()
    
    def __hash__(self):
        return hash(self.username)
    

