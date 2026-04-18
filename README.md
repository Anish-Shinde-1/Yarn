
# Yarn: Secure Multithreaded TCP Chat Architecture

Yarn is a robust, multithreaded chat server and asynchronous terminal client built entirely from raw Python sockets. Designed with a strict focus on concurrency, thread safety, and memory management, it features state-managed chat rooms, direct messaging, TLS encryption, and a custom JSON routing protocol.

This project was built from scratch to deeply understand the low-level mechanics of network engineering, socket programming, and concurrent state management without relying on high-level web frameworks.

## Core Architecture & Features

* **Thread-Safe State Management:** The server utilizes a centralized `StateManager` protected by `threading.RLock`. 

* **Custom JSON Protocol:** Replaces standard text streaming with a flattened, highly efficient JSON packet system. The `client_handler` precisely handles `auth`, `join`, `chat`, `dm`, `broadcast`, and `system` packets.

* **TLS Encryption:** Wraps raw TCP sockets in a secure TLS context, utilizing certificate pinning using SHA-256 and HMAC comparison to mitigate MITM attacks.

* **Decoupled Client Loops:** The client relies on background daemon threads for the receiving packets while the main thread acts as the input handler, allowing asynchronous, non-blocking communication.

* **Server Console:** The main server thread acts as a broadcast console, allowing the host to push system-wide alerts to all connected sockets and trigger a graceful, state-clearing shutdown.

***

### Getting Started

#### 1. Generate TLS Certificates
Because Yarn enforces TLS encryption, you must generate a local certificate and key before booting the server. 
Create a folder named `security` in the root directory and run the following OpenSSL command:

```bash
mkdir security
openssl req -x509 -newkey rsa:4096 -keyout security/key.pem -out security/cert.pem -days 365 -nodes
```

#### 2. Update the Pinned Certificate Hash
Yarn uses strict certificate pinning. Every time you generate a new certificate, its SHA-256 fingerprint changes. You must provide this new hash to the client so it knows to trust your server.

First, get the hash of your newly generated certificate:
```bash
openssl x509 -in security/cert.pem -noout -fingerprint -sha256
```

Then, you can either:
* **Option A (Permanent):** Open `client.py` and replace the hardcoded `EXPECTED_HASH` variable at the top of the file with your new fingerprint.
* **Option B (Temporary):** Pass the hash dynamically via the command line when starting the client using the `--hash` flag.

#### 3. Boot the Server
Start the server. It will bind to `127.0.0.1:6969` by default and drop you into the Admin Console.
```bash
python -m server.server
```

#### 4. Connect a Client
Open a new terminal and connect using a chosen username. (If you didn't hardcode the hash in step 2, be sure to include the `--hash` flag here).
```bash
python -m client.client -u YourUsername
```
## Client Commands

Once authenticated and connected, the client supports the following terminal commands:

* `/rooms` - Fetch a list of all active rooms on the server.
* `/join <room_name>` - Join a specific chat room.
* `/users` - List all currently connected users in your active room.
* `/dm <username> <message>` - Route a private direct message to a specific user anywhere on the server.
* `/leave` - Leave your currently active chat room.
* `/quit` - Disconnect from the server and safely close the application.
* `<text>` - Standard text input is automatically routed as a chat broadcast to your current room.

## Server Admin Commands
* `<text>` - Broadcasts a `[SYSTEM]` packet to every connected user on the server.
* `/shutdown` - Safely closes all active client sockets, clears the memory state, and terminates the server.

---

