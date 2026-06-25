from models.client_session import ClientSession
from models.state_manager import StateManager
from protocol.server_packet import ServerPacket
import hmac
import ssl
import threading
from network.transport import send_packet, receive_packet, send_to_client, send_to_room
from utility.utils import validate_name
from typing import Tuple, Optional

PASSWORD = "joinserver"
packet_types = [
    "auth",
    "get_rooms",
    "dm",
    "join",
    "chat",
    "leave",
    "get_clients",
    "quit",
]


def handle_join(
    join_packet: dict,
    client: ClientSession,
    state: StateManager,
    packet_builder: ServerPacket,
):
    try:
        to_room = join_packet.get("room")
        if not to_room:
            print("[Error] Room parameter cannot be empty")
            join_ack_packet = packet_builder.join_ack_packet(
                False, "", "Room parameter cannot be empty"
            )
            send_to_client(join_ack_packet, client, state)
            return

        success, message = state.move_client(client, to_room)

        if success:
            join_ack_packet = packet_builder.join_ack_packet(True, to_room, None)
            send_to_client(join_ack_packet, client, state)

            broadcast_packet = packet_builder.broadcast_packet(
                f"New client {client.username} has joined the room {client.room}"
            )
            send_to_room(broadcast_packet, to_room, state)
            broadcast_client_list(to_room, state, packet_builder)

        else:
            join_ack_packet = packet_builder.join_ack_packet(False, to_room, message)
            send_to_client(join_ack_packet, client, state)
    except Exception as e:
        raise Exception(
            f"Client : {client.username}, could not join room : {to_room} due to : {e}"
        )


def handle_leave(
    client: ClientSession, state: StateManager, packet_builder: ServerPacket
):
    try:
        if not client.room:
            error_packet = packet_builder.system_packet(
                text="You are not in any room", status=False
            )
            send_to_client(error_packet, client, state)
            return

        room = client.room

        with state.state_lock:
            if room in state.rooms:
                state.rooms[room].discard(client)

        client.room = None

        broadcast_packet = packet_builder.broadcast_packet(
            text=f"{client.username} has left the room {room}"
        )
        send_to_room(broadcast_packet, room, state)

        success_packet = packet_builder.system_packet(
            text=f"You left room {room}", status=True
        )
        send_to_client(success_packet, client, state)
        broadcast_client_list(room, state, packet_builder)

    except Exception as e:
        print(f"[ERROR] Leave room failed: {e}")


def handle_get_rooms(
    packet: dict,
    client: ClientSession,
    state: StateManager,
    packet_builder: ServerPacket,
):
    try:
        room_list = state.get_room_list()
        room_list_packet = packet_builder.room_list_packet(room_list)
        send_to_client(room_list_packet, client, state)
    except Exception as e:
        raise Exception(f"Couldn't send room list to {client.username} : {e}")


def handle_chat(
    packet: dict,
    client: ClientSession,
    state: StateManager,
    packet_builder: ServerPacket,
):
    message = packet.get("text")
    room = packet.get("room")
    if message is None or room is None:
        error_packet = packet_builder.system_packet(
            text=("Message or Room cannot be empty"), status=False
        )
        send_to_client(error_packet, client, state)
        return

    if client.room != room:
        error_packet = packet_builder.system_packet(
            text="You are not in this room", status=False
        )
        send_to_client(error_packet, client, state)
        return

    try:
        chat_packet = packet_builder.chat_broadcast_packet(
            room, client.username, message
        )
        send_to_room(chat_packet, room, state)
    except Exception as e:
        raise Exception(f"Unexpected error while routing message to room {room} : {e}")


def handle_dm(
    packet: dict,
    client: ClientSession,
    state: StateManager,
    packet_builder: ServerPacket,
):
    message = packet.get("text")
    target_username = packet.get("target")

    if message is None:
        print("[ERROR] Message is empty")
        error_packet = packet_builder.system_packet(
            text=("Message cannot be empty"), status=False
        )
        send_to_client(error_packet, client, state)
        return

    if target_username is None:
        error_packet = packet_builder.system_packet(
            text=("Target cannot be empty"), status=False
        )
        send_to_client(error_packet, client, state)
        return

    target = state.username_to_client.get(target_username)
    if target is None:
        error_packet = packet_builder.system_packet(
            text=("Target client not found"), status=False
        )
        send_to_client(error_packet, client, state)
        return

    try:
        dm_packet = packet_builder.dm_packet(client.username, message)
        send_to_client(dm_packet, target, state)
    except Exception as e:
        raise Exception(
            f"Unexpected error while routing message to client {target_username}: {e}"
        )


def handle_get_clients(
    packet: dict,
    client: ClientSession,
    state: StateManager,
    packet_builder: ServerPacket,
):
    in_room = packet.get("room")

    if in_room is None:
        error_packet = packet_builder.system_packet(
            text=("Room cannot be empty"), status=False
        )
        send_to_client(error_packet, client, state)
        return
    try:
        client_list = state.get_client_list(room=in_room, get_client_obj=False)
        client_list_packet = packet_builder.client_list_packet(
            room=in_room, client_list=client_list
        )
        send_to_client(client_list_packet, client, state)
    except Exception as e:
        raise Exception(f"Couldn't send room list to {client.username} : {e}")


def disconnect_client(client: ClientSession, state: StateManager):
    try:
        if client.room:
            with state.state_lock:
                state.rooms[client.room].discard(client)

        state.remove_client(client)

        try:
            client.conn.close()
        except:
            pass

        print(f"[DISCONNECT] {client.username} disconnected")

    except Exception as e:
        print(f"[ERROR] Disconnect failed: {e}")


def broadcast_client_list(room: str, state: StateManager, packet_builder: ServerPacket):
    client_list = state.get_client_list(room=room, get_client_obj=False)

    packet = packet_builder.client_list_packet(
        room=room,
        client_list=client_list,
    )

    clients = state.get_client_list(room=room, get_client_obj=True)

    for client in clients:
        send_to_client(packet, client, state)


def authenticate_client(
    secure_conn: ssl.SSLSocket,
    client_addr: Tuple[str, int],
    state: StateManager,
    packet_builder: ServerPacket,
    PASSWORD: str,
) -> Optional[ClientSession]:
    buffer = bytearray()
    auth_packet = receive_packet(secure_conn, buffer)

    if auth_packet is None:
        secure_conn.close()
        return None

    if not auth_packet.get("type") == "auth" or not isinstance(
        auth_packet.get("password"), str
    ):
        response_packet = packet_builder.auth_ack_packet(
            result=False, reason="Authentication required."
        )
        send_packet(response_packet, secure_conn)
        secure_conn.close()
        return None

    if not hmac.compare_digest(str(auth_packet.get("password")), PASSWORD):
        response_packet = packet_builder.auth_ack_packet(
            result=False, reason="Incorrect Password."
        )
        send_packet(response_packet, secure_conn)
        secure_conn.close()
        return None

    requested_name = str(auth_packet.get("name"))
    if not requested_name:
        response_packet = packet_builder.auth_ack_packet(
            result=False, reason="Name cannot be empty."
        )
        send_packet(response_packet, secure_conn)
        secure_conn.close()
        return None

    name_is_valid, string = validate_name(requested_name)
    if name_is_valid:
        client = ClientSession(username=string, address=client_addr, conn=secure_conn)
        client.buffer = buffer
        is_client_added, message = state.add_client(client)
        if not is_client_added:
            response_packet = packet_builder.auth_ack_packet(
                result=is_client_added, reason=message
            )
            send_packet(response_packet, secure_conn)
            secure_conn.close()
            return None
        else:
            response_packet = packet_builder.auth_ack_packet(result=is_client_added)
            send_to_client(response_packet, client, state)
            print(f"[AUTH] {message}")
            return client
    else:
        response_packet = packet_builder.auth_ack_packet(result=False, reason=string)
        send_packet(response_packet, secure_conn)
        secure_conn.close()
        return None


def handle_client(
    secure_conn: ssl.SSLSocket,
    client_addr: Tuple[str, int],
    state: StateManager,
    packet_builder: ServerPacket,
    PASSWORD: str,
    stop_event: threading.Event,
):
    hello_packet = packet_builder.hello_packet()
    send_packet(hello_packet, secure_conn)

    client = authenticate_client(
        secure_conn, client_addr, state, packet_builder, PASSWORD
    )

    if client is None:
        return

    try:
        while not stop_event.is_set():
            packet = receive_packet(secure_conn, client.buffer)
            if packet is None:
                print("[ERROR] CLient did not send any packets, disconnecting client")
                secure_conn.close()
                break

            packet_type = packet.get("type")
            if packet_type not in packet_types:
                print("[ERROR] CLient send invalid packet type, disconnecting client")
                secure_conn.close()
                break

            try:
                match packet_type:
                    case "join":
                        handle_join(packet, client, state, packet_builder)
                    case "leave":
                        handle_leave(client, state, packet_builder)
                    case "get_rooms":
                        handle_get_rooms(packet, client, state, packet_builder)
                    case "chat":
                        handle_chat(packet, client, state, packet_builder)
                    case "dm":
                        handle_dm(packet, client, state, packet_builder)
                    case "get_clients":
                        handle_get_clients(packet, client, state, packet_builder)
                    case "quit":
                        break
            except Exception as routing_error:
                print(
                    f"[ROUTER ERROR] Failed to route packet for {client.username}: {routing_error}"
                )

    except ConnectionAbortedError:
        pass
    except ConnectionResetError:
        pass
    except Exception as routing_error:
        print(f"[FATAL] Client thread crashed for {client.username}: {routing_error}")
    finally:
        print("[TEARDOWN] Removing client from server state ")
        if client and client.username in state.username_to_client:
            disconnect_client(client, state)
