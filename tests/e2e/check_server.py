"""Check what's running on port 8000"""
import socket
import psutil

def check_port_8000():
    for conn in psutil.net_connections():
        if conn.laddr.port == 8000 and conn.status == 'LISTEN':
            try:
                proc = psutil.Process(conn.pid)
                print(f"PID: {conn.pid}")
                print(f"Process: {proc.name()}")
                print(f"Cmdline: {proc.cmdline()}")
            except:
                pass

check_port_8000()