import socket
import ssl
import threading
import json
import time
import argparse
import sys


def parse_args():
    parser = argparse.ArgumentParser(description="Yarn V1 Automated Stress Profiler")

    parser.add_argument(
        "--host", type=str, default="127.0.0.1", help="Target server IP"
    )
    parser.add_argument("--port", type=int, default=6969, help="Target server port")
    parser.add_argument(
        "--password", type=str, default="joinserver", help="Server password"
    )

    # Ramp-Up Parameters
    parser.add_argument(
        "--start_bots", type=int, default=50, help="Initial number of bots"
    )
    parser.add_argument(
        "--step_bots", type=int, default=50, help="How many bots to add per stage"
    )
    parser.add_argument(
        "--messages", type=int, default=20, help="Messages per bot per stage"
    )
    parser.add_argument(
        "--delay", type=float, default=0.1, help="Delay between messages"
    )

    return parser.parse_args()


def send_packet(packet: dict, conn: socket.socket):
    payload = (json.dumps(packet, separators=(",", ":")) + "\n").encode("utf-8")
    conn.sendall(payload)


class LoadTestProfile:
    def __init__(self):
        self.failed_bots = 0
        self.lock = threading.Lock()
        self.stage_active = True

    def mark_failure(self):
        with self.lock:
            self.failed_bots += 1


def bot_lifecycle(bot_id: int, args: argparse.Namespace, profile: LoadTestProfile):
    raw_conn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        raw_conn.connect((args.host, args.port))
    except Exception:
        profile.mark_failure()
        return

    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE

    try:
        secure_conn = context.wrap_socket(raw_conn, server_hostname="localhost")
        secure_conn.settimeout(2.0)  # 2 second timeout for receiving data

        secure_conn.recv(1024)  # Hello

        bot_name = f"Bot_{bot_id}"
        send_packet(
            {"type": "auth", "name": bot_name, "password": args.password}, secure_conn
        )
        secure_conn.recv(1024)  # Auth Ack

        send_packet({"type": "join", "room": "general"}, secure_conn)
        secure_conn.recv(1024)  # Join Ack

        # 1. The Spam Loop
        for i in range(args.messages):
            if not profile.stage_active:
                break

            send_packet(
                {
                    "type": "chat",
                    "room": "general",
                    "text": f"Stress {i} from {bot_name}",
                },
                secure_conn,
            )

            try:
                secure_conn.settimeout(2.0)
                data = secure_conn.recv(4096)
                if not data:
                    raise Exception("Server silently closed the socket.")
            except socket.timeout:
                raise Exception("Server locked up (Timeout). Thread pool is paralyzed.")
            except Exception as e:
                raise Exception(f"Connection shattered: {e}")

            if args.delay > 0:
                time.sleep(args.delay)

        # 2. THE DRAIN PHASE (The New Fix)
        # Do NOT hang up while the server is still broadcasting the backlog!
        secure_conn.settimeout(2.0)
        while profile.stage_active:
            try:
                data = secure_conn.recv(4096)
                if not data:
                    raise Exception("Server disconnected during drain.")
            except socket.timeout:
                # If we wait 2 seconds and hear nothing, the server has
                # successfully routed all messages and caught up. We can safely exit.
                break
            except Exception as e:
                raise Exception(f"Socket corrupted during drain: {e}")

    except Exception:
        profile.mark_failure()
    finally:
        try:
            secure_conn.close()
        except:
            pass


def run_stage(num_bots: int, args: argparse.Namespace) -> float:
    """Runs a single stage and returns the failure rate (0.0 to 1.0)"""
    print(
        f"\n[STAGE] Ramp-up: {num_bots} Concurrent Bots | Load: {num_bots * args.messages} Messages"
    )
    profile = LoadTestProfile()
    threads = []

    # Spawn all bots
    for i in range(num_bots):
        bot_thread = threading.Thread(
            target=bot_lifecycle, args=(i, args, profile), daemon=True
        )
        threads.append(bot_thread)
        bot_thread.start()
        time.sleep(0.005)  # Tiny stagger

    # Wait for completion
    for thread in threads:
        thread.join()

    profile.stage_active = False  # Signal any lagging threads to stop

    failure_rate = profile.failed_bots / num_bots
    print(
        f"[RESULT] {num_bots - profile.failed_bots} Succeeded | {profile.failed_bots} Failed"
    )

    return failure_rate


def main():
    args = parse_args()
    print("--- Yarn V1 Automated Limit Discovery ---")

    current_bots = args.start_bots
    stage = 1

    while True:
        print(f"\n--- Epoch {stage} ---")
        failure_rate = run_stage(current_bots, args)

        if (
            failure_rate > 0.05
        ):  # If more than 5% of bots fail, we found the breaking point
            print("\n[!] SERVER LIMIT REACHED [!]")
            print(
                f"Architecture collapsed at ~{current_bots} concurrent connections under current load."
            )
            print(f"Failure Rate: {failure_rate * 100:.1f}%")
            break

        if failure_rate == 0.0:
            print("[+] Server survived without errors. Ramping up...")
        else:
            print(
                f"[~] Server survived with minor packet drops ({failure_rate * 100:.1f}%). Ramping up..."
            )

        current_bots += args.step_bots
        stage += 1
        time.sleep(2)  # Let the OS clear TIME_WAIT sockets before the next wave


if __name__ == "__main__":
    main()
