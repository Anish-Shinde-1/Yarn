from typing import Optional
from datetime import datetime


class ServerPacket:
    @staticmethod
    def hello_packet() -> dict:
        packet = {"type": "hello", "secure": True}
        return packet

    @staticmethod
    def auth_ack_packet(result: bool, reason: Optional[str] = None) -> dict:
        packet = {"type": "auth_ack", "success": result}
        if not result:
            packet["reason"] = reason
        return packet

    @staticmethod
    def join_ack_packet(result: bool, room: str, reason: Optional[str]) -> dict:
        packet = {"type": "join_ack", "success": result, "room": room}
        if not result:
            packet["reason"] = reason
        return packet

    @staticmethod
    def room_list_packet(room_list: list) -> dict:
        packet = {"type": "room_list", "room_list": room_list}
        return packet

    @staticmethod
    def system_packet(text: str, status: bool) -> dict:
        packet = {"type": "system", "status": status, "text": text}
        return packet

    @staticmethod
    def broadcast_packet(text: str) -> dict:
        packet = {"type": "broadcast", "text": text}
        return packet

    @staticmethod
    def chat_broadcast_packet(room: str, sender: str, text: str) -> dict:
        packet = {
            "type": "chat",
            "room": room,
            "sender": sender,
            "text": text,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }
        return packet

    @staticmethod
    def dm_packet(sender: str, text: str) -> dict:
        packet = {
            "type": "dm",
            "sender": sender,
            "text": text,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }
        return packet

    @staticmethod
    def client_list_packet(room: str, client_list: list):
        packet = {"type": "client_list", "room": room, "client_list": client_list}
        return packet
