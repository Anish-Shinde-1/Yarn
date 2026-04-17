from typing import Set, Dict, Optional, Tuple
import threading
from models.client_session import ClientSession
import socket

class StateManager:
    def __init__(self):
        self.username_to_client: Dict[str, ClientSession] = {}
        self.socket_to_client: Dict[socket.socket, ClientSession] = {}
        self.rooms: Dict[str, Set[ClientSession]] = {}
        self.state_lock: threading.RLock = threading.RLock()
        
    def add_client(self, client: ClientSession) -> Tuple[bool, str]:
        with self.state_lock:
            if client.username in self.username_to_client:
                return False, "Username is already taken."
            
            self.username_to_client[client.username] = client
            self.socket_to_client[client.conn] = client
            return True, "Client added successfully."

    def move_client(self, client: ClientSession, to_room: str) -> Tuple[bool, str]:
        with self.state_lock:
            if to_room not in self.rooms:
                return False, f"Target room '{to_room}' does not exist."
            
            current_room = client.room
            
            if current_room is None:
                self.rooms[to_room].add(client)
                client.room = to_room
                return True, f"Client successfully moved to '{to_room}'."
                
            if current_room == to_room:
                return False, f"Client is already in '{to_room}'."
            
            if current_room in self.rooms:
                if client in self.rooms[current_room]:
                    self.rooms[current_room].remove(client)

            
            self.rooms[to_room].add(client)
            client.room = to_room
            return True, f"Client successfully moved to '{to_room}'."
        
    def remove_client(self, client: ClientSession) -> Tuple[bool, str]:
        with self.state_lock:
            if client.room is not None:
                if client.room in self.rooms and client in self.rooms[client.room]:
                    self.rooms[client.room].remove(client)
            
            removed_user = self.username_to_client.pop(client.username, None) is not None              
            removed_conn = self.socket_to_client.pop(client.conn, None) is not None
               
            if removed_user or removed_conn:
                return True, "Client successfully removed from state."
            return False, "Client was not found in state."
        
    def remove_client_by_socket(self, sock: socket.socket) -> Tuple[bool, str]:
        with self.state_lock:
            if sock in self.socket_to_client:
                client = self.socket_to_client[sock]
            else:
                return False, "Socket connection not found in state."      
            
            return self.remove_client(client)
        
    def remove_all_clients(self) -> Tuple[bool, str]:
        with self.state_lock:
            all_clients = list(self.username_to_client.values())
            for client in all_clients:
                try:
                    client.conn.close()
                except: 
                    pass
                self.remove_client(client)
        
        return True, "All clients have been cleanly disconnected and removed."
    
    def get_client_list(self, room: str = "", get_client_obj: bool = False) -> list:
        with self.state_lock:
            
            if not room:
                global_client_list = list(self.username_to_client.keys())
                return global_client_list
            
            if room and room not in self.rooms:
                return []
            
            if not get_client_obj: 
                client_list = [client.username for client in self.rooms[room]] 
            else: 
                client_list = [client for client in self.rooms[room]]
            
        return client_list
            
    def get_room_list(self) -> list:
        with self.state_lock:
            room_list = list(self.rooms.keys())
            
        return room_list
    
    def initialize_rooms(self):
        with self.state_lock:
            room_names = ["general", "tech", "gaming", "anime", "movies"]
            self.rooms = {room: set() for room in room_names}