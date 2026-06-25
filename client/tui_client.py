import threading
from datetime import datetime

from textual import work
from textual.app import App, ComposeResult
from textual.widgets import (
    Header,
    Footer,
    RichLog,
    Input,
    Static,
)
from textual.containers import Horizontal, Vertical

from client.client import (
    establish_connection,
    wrap_in_tls,
    perform_handshake,
    parse_client_args,
)

from protocol.client_packet import ClientPacket
from network.transport import receive_packet, send_packet
from client.input_handler import parse

from rich.text import Text

CSS = """
#main-container {
    height: 1fr;
    layout: horizontal;
}

#sidebar {
    width: 28;
    height: 100%;
    border: round white;
    padding: 0 1;
}

#chat {
    width: 1fr;
    height: 100%;
    layout: vertical;
}

#messages {
    height: 1fr;
    border: round white;
}

#input {
    height: 3;
    margin-top: 1;
}

.section-title {
    text-style: bold;
    color: cyan;
    padding-top: 1;
    padding-bottom: 1;
}

#rooms {
    height: auto;
}

#users {
    height: auto;
}
"""


class YarnApp(App):
    CSS = CSS
    TITLE = "Yarn"

    def __init__(
        self,
        secure_conn,
        packet_builder,
        stop_event,
        username,
    ):
        super().__init__()

        self.secure_conn = secure_conn
        self.packet_builder = packet_builder
        self.stop_event = stop_event
        self.username = username

        self.buffer = bytearray()

        self.client_state = {
            "current_room": None,
        }

    def compose(self) -> ComposeResult:

        self.chat_log = RichLog(id="messages", markup=False)
        self.room_list = Static("general\ntech\ngaming", id="rooms")
        self.user_list = Static("No users", id="users")
        self.input_box = Input(
            placeholder="Type a message...",
            id="input",
        )

        yield Header(show_clock=True)

        with Horizontal(id="main-container"):
            with Vertical(id="sidebar"):
                yield Static("Rooms", classes="section-title")
                yield self.room_list

                yield Static("Users", classes="section-title")
                yield self.user_list

            with Vertical(id="chat"):
                yield self.chat_log
                yield self.input_box

        yield Footer()

    # --- UI Formatting Helpers ---
    def write_chat(self, timestamp: str, sender: str, text: str) -> None:
        self.chat_log.write(
            Text.from_markup(f"[cyan]{timestamp}[/] [bold]{sender}[/]: {text}")
        )

    def write_dm(self, timestamp: str, sender: str, text: str) -> None:
        self.chat_log.write(
            Text.from_markup(
                f"[magenta]{timestamp}[/] [bold]DM from {sender}[/]: {text}"
            )
        )

    def write_system(self, message: str) -> None:
        self.chat_log.write(Text.from_markup(f"[yellow]{message}[/]"))

    def write_error(self, message: str) -> None:
        self.chat_log.write(Text.from_markup(f"[red]{message}[/]"))

    def write_success(self, message: str) -> None:
        self.chat_log.write(Text.from_markup(f"[green]{message}[/]"))

    def write_plain(self, message: str) -> None:
        self.chat_log.write(Text(message))

    # -----------------------------

    def on_mount(self):

        self.input_box.focus()

        self.write_success(f"Connected as {self.username}")

        self.network_receive_loop()
        send_packet(
            self.packet_builder.get_rooms_packet(),
            self.secure_conn,
        )

    @work(thread=True)
    def network_receive_loop(self):

        while not self.stop_event.is_set():
            try:
                packet = receive_packet(
                    self.secure_conn,
                    self.buffer,
                )

                if packet is None:
                    self.call_from_thread(
                        self.write_error,
                        "Disconnected from server",
                    )
                    break

                self.call_from_thread(
                    self.route_packet,
                    packet,
                )

            except Exception as e:
                self.call_from_thread(
                    self.write_error,
                    str(e),
                )
                break

    def route_packet(self, packet):

        packet_type = packet.get("type")

        match packet_type:
            case "chat":
                timestamp = packet.get(
                    "timestamp",
                    datetime.now().strftime("%H:%M:%S"),
                )

                sender = packet["sender"]

                if sender == self.username:
                    sender = f"{sender} (You)"

                self.write_chat(timestamp, sender, packet["text"])

            case "dm":
                timestamp = packet.get(
                    "timestamp",
                    datetime.now().strftime("%H:%M:%S"),
                )

                self.write_dm(timestamp, packet["sender"], packet["text"])

            case "broadcast":
                self.write_success(packet["text"])

            case "system":
                text = packet.get("text")

                self.write_system(text)

                if text.startswith("You left room"):
                    self.client_state["current_room"] = None

                    send_packet(
                        self.packet_builder.get_rooms_packet(),
                        self.secure_conn,
                    )

            case "join_ack":
                if packet.get("success"):
                    room = packet.get("room")

                    self.client_state["current_room"] = room

                    self.write_plain(f"Joined room '{room}'")

                    send_packet(
                        self.packet_builder.get_clients_packet(room),
                        self.secure_conn,
                    )

                    send_packet(
                        self.packet_builder.get_rooms_packet(),
                        self.secure_conn,
                    )

                else:
                    self.write_error(packet.get("reason"))

            case "room_list":
                rooms = packet.get("room_list", [])

                current = self.client_state["current_room"]

                lines = []

                for room in rooms:
                    if room == current:
                        lines.append(f"▶ {room}")
                    else:
                        lines.append(f"  {room}")

                self.room_list.update("\n".join(lines))

            case "client_list":
                users = packet.get("client_list", [])

                lines = []

                for user in users:
                    if user == self.username:
                        lines.append(f"● {user} (You)")
                    else:
                        lines.append(f"● {user}")

                self.user_list.update("\n".join(lines))

            case _:
                self.chat_log.write(
                    Text.from_markup(f"[dim]Unhandled packet: {packet_type}[/]")
                )

    def on_input_submitted(self, event: Input.Submitted):

        text = event.value.strip()

        event.input.value = ""

        if not text:
            return

        parsed = parse(text)

        if not parsed:
            return

        command, args = parsed

        packet = None

        match command:
            case "chat":
                if not self.client_state["current_room"]:
                    self.write_error("Join a room first")
                    return

                packet = self.packet_builder.chat_packet(
                    self.client_state["current_room"],
                    args,
                )

            case "join":
                packet = self.packet_builder.join_packet(args)

            case "leave":
                if not self.client_state["current_room"]:
                    self.write_error("Not in a room")
                    return

                packet = self.packet_builder.leave_packet(
                    self.client_state["current_room"]
                )

            case "rooms" | "get_rooms":
                packet = self.packet_builder.get_rooms_packet()

            case "users" | "get_clients":
                if not self.client_state["current_room"]:
                    self.write_error("Join a room first")
                    return

                packet = self.packet_builder.get_clients_packet(
                    self.client_state["current_room"]
                )

            case "dm":
                parts = args.split(" ", 1)

                if len(parts) != 2:
                    self.write_error("/dm <user> <message>")
                    return

                packet = self.packet_builder.dm_packet(
                    parts[0],
                    parts[1],
                )

            case _:
                self.write_error(f"Unknown command: /{command}")
                return

        if packet:
            try:
                send_packet(
                    packet,
                    self.secure_conn,
                )
            except Exception as e:
                self.write_error(str(e))

    def on_unmount(self):

        self.stop_event.set()

        try:
            self.secure_conn.close()
        except Exception:
            pass


def main():

    args = parse_client_args()

    packet_builder = ClientPacket()
    stop_event = threading.Event()
    buffer = bytearray()

    try:
        raw_conn = establish_connection(
            args.host,
            args.port,
        )

        secure_conn = wrap_in_tls(
            raw_conn,
            args.hash,
        )

        authenticated = perform_handshake(
            secure_conn,
            buffer,
            args.username,
            args.password,
            stop_event,
            packet_builder,
        )

        if not authenticated:
            return

        app = YarnApp(
            secure_conn=secure_conn,
            packet_builder=packet_builder,
            stop_event=stop_event,
            username=args.username,
        )

        app.run()

    except Exception as e:
        print(f"[FATAL] {e}")


if __name__ == "__main__":
    main()
