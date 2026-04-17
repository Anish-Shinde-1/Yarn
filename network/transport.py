import json
import socket
from typing import Optional, Dict
from models.client_session import ClientSession
from models.state_manager import StateManager

def send_packet(packet:dict, target_conn:socket.socket)-> None:
    payload = (json.dumps(packet, separators=(",", ":")) + "\n").encode('utf-8')
    target_conn.sendall(payload)

def send_to_client(packet:dict, target:ClientSession, state : StateManager):
    payload = (json.dumps(packet, separators=(",", ":")) + "\n").encode('utf-8')
    with target.stream_lock:
        try: 
            target.conn.sendall(payload)
        except Exception as e: 
            try:
                target.conn.close()
            except:
                pass
            state.remove_client(target)
            print(f"[ERROR] Connection lost for {target.username}: {e}")

def send_to_room(packet:dict, room:str, state : StateManager, sender : ClientSession):
    payload = (json.dumps(packet, separators=(",", ":")) + "\n").encode('utf-8')
    client_list = state.get_client_list(room, get_client_obj=True)
    for target in client_list:
        if target is sender:
            continue
        with target.stream_lock:
            try : 
                target.conn.sendall(payload)
            except Exception as e: 
                state.remove_client(target)
                print(f"[ERROR] Connection lost for {target.username}: {e}")
                
def receive_packet(target_conn:socket.socket, buffer:bytearray, max_packet_size:int = 1_000_000) -> Optional[Dict[str, object]]: 
    while True:
        new_line = buffer.find(b"\n") #this finds the \n delimiter we are using to seperate the packets
        if new_line != -1:
            line = bytes(buffer[:new_line])
            del buffer[:new_line+1] #del is used to free up memory by telling the garbage collector to clean up the unused memory
            
            if not line.strip():
                continue
            
            try:
                packet = json.loads(line.decode('utf-8'))
            except Exception:
                raise ValueError("[ERROR] Invalid protocol packet.")
            
            if not isinstance(packet, dict):
                raise ValueError("[ERROR] Protocol packet must be a JSON object type.")
            return packet
        
        chunk = target_conn.recv(4096)
        
        if not chunk:
            return None
        
        buffer.extend(chunk) #append the received chunk from bytestream to the client buffer 
        
        if len(buffer) > max_packet_size:
            raise ValueError("[ERROR] Protocol buffer exceeded limit.")