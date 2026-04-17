from typing import Tuple, Optional

def parse(input_text:str) -> Optional[Tuple]:
    
    text = input_text.strip()
    if text is None:
        return None
    
    if not text.startswith('/'):
        return ("chat", text)
    else:
        parsed_text : list = text[1:].split(" ", 1)
        if parsed_text:
            command = parsed_text[0].lower()
            args = parsed_text[1].strip() if len(parsed_text) > 1 else ""
        return (command,args)
    
server_packet_types = ["chat", "dm", "system", "broadcast", "join_ack", "room_list", "client_list"]

def handle_server_chat(packet: dict):
    print(f"\n[{packet.get('room')}] {packet.get('sender')}: {packet.get('text')}")

def handle_server_dm(packet: dict):
    print(f"\n[DM from {packet.get('sender')}]: {packet.get('text')}")

def handle_server_system(packet: dict):
    print(f"\n[SYSTEM] {packet.get('text')}")

def handle_server_broadcast(packet: dict):
    print(f"\n[BROADCAST] {packet.get('text')}")

def handle_server_join_ack(packet: dict, client_state: dict):
    """Updates local state ONLY if the server confirmed the join."""
    if packet.get("success"):
        room = packet.get("room")
        client_state["current_room"] = room
        print(f"\n[SUCCESS] You joined {room}!")
    else:
        print(f"\n[ERROR] Could not join: {packet.get('reason')}")

def handle_server_room_list(packet: dict):
    rooms = ", ".join(packet.get('room_list', []))
    print(f"\n[ROOMS AVAILABLE]: {rooms}")

def handle_server_client_list(packet: dict):
    users = ", ".join(packet.get('client_list', []))
    print(f"\n[USERS IN {packet.get('room')}]: {users}")
    