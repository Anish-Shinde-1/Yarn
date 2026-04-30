import socket
import ssl
import threading
import hmac
import hashlib
import argparse
from network.transport import receive_packet, send_packet
from protocol.client_packet import ClientPacket
from utility.utils import valid_ip, valid_port, valid_cli_username, valid_hash
from client.input_handler import handle_server_chat, parse, handle_server_broadcast, handle_server_client_list, handle_server_dm, handle_server_join_ack, handle_server_room_list, handle_server_system, server_packet_types


EXPECTED_HASH=("40:88:49:8B:6F:87:EB:DE:51:F3:4C:03:1A:33:9E:DF:5D:C1:F6:F3:A7:CE:04:69:45:1F:3C:EF:F9:A6:30:ED").lower().replace(":","")

def parse_client_args():
    parser = argparse.ArgumentParser(description="Secure Chat Client")

    parser.add_argument("--host", type=valid_ip, default="127.0.0.1", help="Server IP address")
    parser.add_argument("--port", type=valid_port, default=6969, help="Server port")
    parser.add_argument("--username", "-u", type=valid_cli_username, help="Your username")
    parser.add_argument("--password", "-p", type=str, default="joinserver", help="Server password")
    parser.add_argument("--hash", type=valid_hash, help="Override expected server certificate hash")
    
    return parser.parse_args()

def establish_connection(host: str, port: int) -> socket.socket:
    raw_conn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    raw_conn.connect((host, port))
    print(f"[CONNECTION] Connected to server at IP: {host} an Port: {port}")
    return raw_conn

def wrap_in_tls(raw_conn: socket.socket, hash: str) -> ssl.SSLSocket:
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    secure_conn = context.wrap_socket(raw_conn, server_hostname="localhost")
    
    cert = secure_conn.getpeercert(binary_form=True)
    
    if cert is None:
        secure_conn.close()
        raise ssl.SSLError("Server did not provide a certificate.")
    
    CERT_HASH = hashlib.sha256(cert).hexdigest()
    
    expected_hash = EXPECTED_HASH
    if hash: 
        expected_hash = (hash).lower().replace(":","")
    
    if not hmac.compare_digest(CERT_HASH, expected_hash):
        secure_conn.close()
        raise ssl.SSLError("Hash mismatch.")
    
    print("[SECURITY] TLS connection secured and hash verified.")
    return secure_conn

def perform_handshake(secure_conn : ssl.SSLSocket, buffer: bytearray, username:str, password:str, stop_event:threading.Event, packet_builder: ClientPacket) -> bool:
    hello_packet = receive_packet(secure_conn, buffer)

    if hello_packet is None or not hello_packet.get("type") == "hello":
        print("[ERROR] Did not receive initialization acknowledgement. Closing connection.")
        secure_conn.close()
        stop_event.set()
        return False
    else:
        print("[HANDSHAKE] Server Hello received. Commencing authentication.")
    
    auth_packet = packet_builder.auth_packet(username, password)
    send_packet(auth_packet, secure_conn)
    
    auth_ack = receive_packet(secure_conn, buffer)
    
    if auth_ack is None or not auth_ack.get("type") == "auth_ack" :
        print("[ERROR] Did not receive authentication acknowledgement. Closing connection.")
        secure_conn.close()
        stop_event.set()
        return False
    
    success = auth_ack.get("success")
    if not success:
        print(f"[Error] Authentication error. Reason: {auth_ack.get('reason')}")
        secure_conn.close()
        stop_event.set()
        return False

    print("[SUCCESS] Authentication successful.")
    return True

def receive_loop(secure_conn: socket.socket, buffer: bytearray, stop_event: threading.Event, client_state: dict):    
    try:
        while not stop_event.is_set():
            packet = receive_packet(secure_conn, buffer)
            
            if packet is None:
                print("\n[DISCONNECT] Server closed the connection.")
                stop_event.set()
                break
            
            packet_type = packet.get("type")
            
            if packet_type not in server_packet_types:
                print(f"\n[ERROR] Server sent invalid packet type: {packet_type}")
                continue # We don't break here, we just ignore the bad packet
                
            try:    
                match packet_type:
                    case "chat":
                        handle_server_chat(packet)
                    case "dm":
                        handle_server_dm(packet)
                    case "system":
                        handle_server_system(packet)
                    case "broadcast":
                        handle_server_broadcast(packet)
                    case "join_ack":
                        # Passes state so we can update our current_room
                        handle_server_join_ack(packet, client_state) 
                    case "room_list":
                        handle_server_room_list(packet)
                    case "client_list":
                        handle_server_client_list(packet)
                        
            except Exception as handler_error:
                print(f"\n[CLIENT ROUTER ERROR] Failed to route packet: {handler_error}")
                
    except ConnectionResetError:
        if not stop_event.is_set():
            print("\n[DISCONNECT] Server shut down unexpectedly.")
            stop_event.set()
    except ConnectionAbortedError:
        pass
    except Exception as e:
        if not stop_event.is_set():
            print(f"\n[FATAL] Receive loop crashed: {e}")
            stop_event.set()
    
    
def send_loop(secure_conn: socket.socket, stop_event: threading.Event, packet_builder: ClientPacket, client_state: dict):
    try:
        while not stop_event.is_set():
            msg = input("").strip()
            
            if not msg:
                continue
                
            if msg.lower() == '/quit':
                packet = packet_builder.quit_packet()
                try:
                    send_packet(packet, secure_conn)
                except:
                    pass
                stop_event.set()
                break
            
            parsed = parse(msg) 
            if not parsed:
                continue
                
            command, args = parsed
            packet = None
            
            try:
                match command:
                    case "chat":
                        if not client_state["current_room"]:
                            print("[!] You must join a room first! Try: /join general")
                            continue
                        packet = packet_builder.chat_packet(client_state["current_room"], args)
                        
                    case "join":
                        if not args:
                            print("[!] Usage: /join <room_name>")
                            continue
                        packet = packet_builder.join_packet(args)
                        
                    case "leave":
                        if not client_state["current_room"]:
                            print("[!] You are not in a room.")
                            continue
                        packet = packet_builder.leave_packet(client_state["current_room"])
                        
                    case "rooms" | "get_rooms":
                        packet = packet_builder.get_rooms_packet()
                        
                    case "users" | "get_clients":
                        if not client_state["current_room"]:
                            print("[!] You must be in a room to see its users.")
                            continue
                        packet = packet_builder.get_clients_packet(client_state["current_room"])
                        
                    case "dm":
                        parts = args.split(" ", 1)
                        if len(parts) < 2:
                            print("[!] Usage: /dm <username> <message>")
                            continue
                        packet = packet_builder.dm_packet(target=parts[0], text=parts[1])
                        
                    case _:
                        print(f"[!] Unknown command: /{command}. Available: /join, /leave, /rooms, /users, /dm")
                        
            except Exception as parse_error:
                print(f"[!] Error building packet: {parse_error}")
                continue
                
            if packet:
                send_packet(packet, secure_conn)
                
    except Exception as e:
        if not stop_event.is_set():
            print(f"\n[FATAL] Send loop crashed: {e}")
            stop_event.set()

def main():
    
    input_args = parse_client_args()
    packet_builder = ClientPacket()
    buffer = bytearray()
    stop_event = threading.Event()

    try:
        raw_conn = establish_connection(input_args.host, input_args.port)
        secure_conn = wrap_in_tls(raw_conn, input_args.hash)    
        is_authenticated = perform_handshake(secure_conn, buffer, input_args.username, input_args.password, stop_event, packet_builder)
        
        if not is_authenticated:
            secure_conn.close()
            return

        client_state = {"current_room": None}

        recv_thread = threading.Thread(target=receive_loop, args=(secure_conn, buffer, stop_event, client_state), daemon=True)
        recv_thread.start()
        
        send_loop(secure_conn, stop_event, packet_builder, client_state)

    except Exception as exc:
        print(f"[FATAL] Client crashed : {exc}")
        
        
if __name__ == "__main__":
    main()



