
class ClientPacket:
    @staticmethod
    def auth_packet(username:str, password: str) -> dict:
        packet = {"type":"auth", "name":username, "password":password}
        return packet
    
    @staticmethod
    def get_rooms_packet() -> dict:
        packet = {"type":"get_rooms"}
        return packet
    
    @staticmethod
    def join_packet(room:str) -> dict:
        packet = {"type":"join", "room":room}
        return packet
    
    @staticmethod
    def chat_packet(room:str, text:str) -> dict:
        packet = {"type":"chat", "room":room, "text":text}
        return packet    
    
    @staticmethod
    def leave_packet(room:str) -> dict:
        packet = {"type":"leave", "room":room}
        return packet
    
    @staticmethod
    def dm_packet(target:str, text:str) -> dict:
        packet = {"type":"dm", "target":target, "text":text}
        return packet
    
    @staticmethod
    def get_clients_packet(room: str):
        packet = {"type":"get_clients", "room":room}
        return packet
    
    @staticmethod
    def quit_packet():
        packet = {"type": "quit"}
        return packet 
    

    