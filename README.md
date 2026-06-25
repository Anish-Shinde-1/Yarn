# Yarn: Multithreaded TCP Chat Architecture v1

Yarn is a multithreaded chat server built entirely from raw Python sockets. Designed with a focus on concurrency, thread safety, and memory management, it features state-managed chat rooms, direct messaging, TLS encryption, and a custom JSON routing protocol.

This project was built from scratch as a learning experiment to deeply understand the low-level mechanics of network engineering, socket programming, and concurrent state management without relying on high-level web frameworks.

## Core Architecture & Features

* **Thread-Safe State Management:** The server utilizes a centralized `StateManager` protected by `threading.RLock` to prevent race conditions during concurrent user operations.
* **Custom JSON Protocol:** Uses a newline-delimited JSON packet system to route `auth`, `join`, `chat`, `dm`, `broadcast`, and `system` commands.
* **TLS Encryption:** Wraps raw TCP sockets in a secure TLS context, utilizing strict certificate pinning (SHA-256 HMAC comparison) to mitigate MITM attacks.
* **Decoupled Client Loops:** The terminal client relies on a background daemon thread for receiving network packets while the main thread blocks on user input, allowing for asynchronous, non-blocking communication.
* **Server Console:** The main server thread acts as a broadcast console, allowing the host to push system-wide alerts and trigger a graceful, state-clearing shutdown.

## Performance Testing & Architecture Limits

To understand the constraints of the synchronous Thread-Per-Connection model, I used an automated load-testing script (in `./load_testing`) to push the server until it crashed. I wanted to observe exactly how and why standard threading fails at scale.

By simulating different traffic profiles, the script found the server's hard physical limits:

* **OS/Memory Limit (~3,500 Connections):** When flooded with idle bots, the server maxed out around 3,500 concurrent connections. The host OS refused to allocate more file descriptors and thread stacks, throwing `10053 Software Caused Connection Abort` errors.
* **CPU/Context-Switching Limit (~450 Connections):** Under a balanced load (bots sending 20 messages a second), the server collapsed at 450 users. The CPU spent too much time context-switching between 450 active threads, causing TCP receive buffers to overflow, which fragmented the TLS stream and resulted in fatal `SSL: BAD_LENGTH` drops.
* **Lock Contention Limit (~180 Connections):** Under extreme, zero-delay throughput, the server gridlocked at 180 users. Because room broadcasts are $\mathcal{O}(N^2)$ operations, the threads violently fought for control of the central `RLock`, paralyzing the CPU.

---

## Getting Started

**Prerequisites:** You will need Python 3.10+ and OpenSSL installed on your machine.

### 1. Generate TLS Certificates

Since Yarn enforces TLS encryption, you must generate a local certificate and key before booting the server. Create a folder named `security` in the root directory and run the following OpenSSL command:

```bash
mkdir security
openssl req -x509 -newkey rsa:4096 -keyout security/key.pem -out security/cert.pem -days 365 -nodes

```

### 2. Update the Pinned Certificate Hash

Yarn uses strict certificate pinning. Every time you generate a new certificate, its SHA-256 fingerprint changes. You must provide this new hash to the client so it knows to trust your server.

First, get the hash of your newly generated certificate:

```bash
openssl x509 -in security/cert.pem -noout -fingerprint -sha256

```

Then, you can either:

* **Option A (Permanent):** Open `client.py` and replace the hardcoded `EXPECTED_HASH` variable at the top of the file with your new fingerprint.
* **Option B (Temporary):** Pass the hash dynamically via the command line when starting the client using the `--hash` flag.

### 3. Boot the Server

Start the server. It will bind to `127.0.0.1:6969` by default and drop you into the Admin Console.

```bash
python -m server.server

```

### 4. Connect a Client

Open a new terminal and connect using a chosen username. (If you didn't hardcode the hash in step 2, be sure to include the `--hash` flag here).

```bash
python -m client.client -u YourUsername

```

---

## Advanced Configuration: CLI Arguments

Both the server and client utilize Python's `argparse` to allow dynamic configuration at runtime without modifying the source code.

### Server Arguments

You can view these at any time by running `python -m server.server --help`.

| Argument | Default | Description |
| --- | --- | --- |
| `--host` | `127.0.0.1` | The IP address to bind the server to (use `0.0.0.0` to expose to a LAN/WAN). |
| `--port` | `6969` | The port the server will listen on (must be 1024-65535). |
| `--cert` | `./security/cert.pem` | Path to the generated TLS certificate file. |
| `--key` | `./security/key.pem` | Path to the generated TLS private key file. |
| `--password` | `joinserver` | The password required for clients to authenticate. |

### Client Arguments

You can view these at any time by running `python -m client.client --help`.

| Argument | Default | Description |
| --- | --- | --- |
| `-u`, `--username` | **Required** | The username you will appear as in the chat (3-12 alphanumeric characters). |
| `--host` | `127.0.0.1` | The server IP address to connect to. |
| `--port` | `6969` | The server port to connect to. |
| `-p`, `--password` | `joinserver` | The password required to authenticate with the server. |
| `--hash` | *Hardcoded* | Overrides the expected SHA-256 certificate hash for TLS verification. |

---

## Commands

### Client Commands

Once authenticated and connected, the client supports the following terminal commands:

* `/rooms` - Fetch a list of all active rooms on the server.
* `/join <room_name>` - Join a specific chat room.
* `/users` - List all currently connected users in your active room.
* `/dm <username> <message>` - Route a private direct message to a specific user anywhere on the server.
* `/leave` - Leave your currently active chat room.
* `/quit` - Disconnect from the server and safely close the application.
* **Standard Text:** Any input typed without a leading `/` is automatically routed as a chat broadcast to your current room.

### Server Admin Commands

* `/shutdown` - Safely closes all active client sockets, clears the memory state, and terminates the server.
* **Standard Text:** Any input typed directly into the server console broadcasts a `[SYSTEM]` packet to every connected user on the network.
