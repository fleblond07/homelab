"""Read an existing cart without access to the browser profile or Docker."""
import json
import socket
import sys


def read_cart(path='/run/cart-reader/cart.sock'):
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(55)
            client.connect(path)
            client.sendall(b'cart\n')
            client.shutdown(socket.SHUT_WR)
            with client.makefile('rb') as stream:
                result = json.loads(stream.read(1024 * 1024))
        if isinstance(result, dict) and ('items' in result or 'error' in result):
            return result
    except (OSError, ValueError):
        pass
    return {'error': 'reader_unavailable'}


if __name__ == '__main__':
    reply = read_cart()
    print(json.dumps(reply, ensure_ascii=False))
    sys.exit(int('error' in reply))
