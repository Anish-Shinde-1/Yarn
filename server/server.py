import socket
import threading
import ssl
import argparse
from models.state_manager import StateManager
from protocol.server_packet import ServerPacket
from server.client_handler import handle_client
from utility.utils import valid_ip, valid_port, valid_file_path
from network.transport import send_to_client

def parse_server_args():
    parser = argparse.ArgumentParser(description="Secure Multithreaded Chat Server")
    
    # Notice the type= arguments!
    parser.add_argument("--host", type=valid_ip, default="127.0.0.1", help="IP address to bind to")
    parser.add_argument("--port", type=valid_port, default=6969, help="Port to listen on (1024-65535)")
    parser.add_argument("--cert", type=valid_file_path, default="./security/cert.pem", help="Path to cert.pem")
    parser.add_argument("--key", type=valid_file_path, default="./security/key.pem", help="Path to key.pem")
    parser.add_argument("--password", type=str, default="joinserver", help="Server password")
    
    return parser.parse_args()

def setup_server(host: str, port: int) -> socket.socket:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((host, port))
    server.listen()
    server.settimeout(0.5)
    
    print(f"[INITIALIZATION] Server listening on IP: {host} at Port: {port}.")
    return server

def wrap_in_tls(raw_conn, input_args):    
    
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(certfile=input_args.cert, keyfile=input_args.key)
    secure_conn = context.wrap_socket(raw_conn, server_side=True)
    return secure_conn

def main():
    input_args = parse_server_args()
    state = StateManager()
    state.initialize_rooms()
    stop_event = threading.Event()
    packet_builder = ServerPacket()
    
    server = setup_server(input_args.host, input_args.port)
                
    def accept_loop():
        while not stop_event.is_set():
            try:
                raw_conn, client_addr = server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            except Exception as e:
                if not stop_event.is_set():
                    print(f"[ERROR] Connection accept error: {e}.")
                continue
            
            print(f"[CONNECTION] Client connected from address: {client_addr}.")
            
            try:
                secure_conn = wrap_in_tls(raw_conn, input_args)
                print(f"[SECURITY] Wrapped client socket {client_addr} in TLS.")
                
                client_thread = threading.Thread(target=handle_client, args=(secure_conn, client_addr, state, packet_builder, input_args.password, stop_event), daemon=True)
                client_thread.start()
                
            except ssl.SSLError as e:
                print(f"[ERROR] Secure Handshake Failed for {client_addr}: {e}")
                raw_conn.close()
                
          
    def send_loop(state: StateManager, packet_builder: ServerPacket, stop_event: threading.Event):
        print("\n[ADMIN] Console ready. Type a message to broadcast to all users, or type '/shutdown' to shutdown the server.")
        try:
            while not stop_event.is_set():
                msg = input("")
                if not msg:
                    continue
                    
                if msg.lower() == '/shutdown':
                    print("[SHUTDOWN] Admin triggered server shutdown...")
                    stop_event.set()
                    break
                    
                sys_packet = packet_builder.system_packet(text=f"SERVER ADMIN: {msg}", status=True)
                
                with state.state_lock:
                    all_clients = list(state.username_to_client.values())
                    
                if not all_clients:
                    print("[ADMIN] No users currently connected to receive the message.")
                    continue
                    
                success_count = 0
                for client in all_clients:
                    try:
                        send_to_client(sys_packet, client, state)
                        success_count += 1
                    except Exception as e:
                        print(f"[ERROR] Failed to send system message to {client.username}: {e}")
                        
                print(f"[ADMIN] Broadcast sent to {success_count} user(s).")
                
        except Exception as e:
            print(f"[FATAL] Admin console crashed: {e}")
            stop_event.set()
            
    accept_thread = threading.Thread(target=accept_loop, daemon=True)
    accept_thread.start()
    
    send_loop(state, packet_builder, stop_event)
    
    print("[TEARDOWN] Disconnecting all active clients...")
    state.remove_all_clients()
    server.close()
    print("[SHUTDOWN] Server successfully offline.")

if __name__ == "__main__":
    main()
