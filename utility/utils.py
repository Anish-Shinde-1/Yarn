import argparse
import ipaddress
import os
import re
from typing import Tuple

def validate_name(input_name: str) -> Tuple[bool, str]:
    clean_name = input_name.strip()
    if len(clean_name) < 3: return False, "Name must be at least 3 characters long."
    if len(clean_name) > 12: return False, "Name must be 12 characters or less."
    if not all(char.isalnum() or char == '_' for char in clean_name):
        return False, "Name can only contain letters, numbers, and underscores."
    return True, clean_name


def valid_ip(ip_str: str) -> str:
    if ip_str.lower() == "localhost":
        return "127.0.0.1"
    try:
        ipaddress.ip_address(ip_str)
        return ip_str
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid IP address format: '{ip_str}'")

def valid_port(port_str: str) -> int:
    try:
        port = int(port_str)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Port must be an integer. Got: '{port_str}'")
    
    if not (1024 <= port <= 65535):
        raise argparse.ArgumentTypeError(f"Port must be between 1024 and 65535. Got: {port}")
    return port

def valid_file_path(path_str: str) -> str:
    if not os.path.isfile(path_str):
        raise argparse.ArgumentTypeError(f"File not found: '{path_str}'")
    return path_str

def valid_cli_username(name_str: str) -> str:
    is_valid, result = validate_name(name_str)
    if not is_valid:
        raise argparse.ArgumentTypeError(result)
    return result

def valid_hash(hash_str: str) -> str:
    clean_hash = hash_str.lower().replace(":", "")
    if not re.match(r"^[a-f0-9]{64}$", clean_hash):
        raise argparse.ArgumentTypeError("Hash must be exactly 64 characters of valid SHA256 hexadecimal.")
    return clean_hash