"""Manually send/listen for fixed public test signals over an owned serial radio."""
import argparse
import os
import stat

from app.meshtastic_bridge import channel_number, node_id, receive_signal, send_signal


def flag(name):
    return os.environ.get(name, '0').strip().lower() in {'1', 'true', 'yes', 'on'}


def check_port(port):
    # Explicit Linux/macOS serial character device; no automatic device discovery.
    if os.name != 'posix' or not port.startswith('/dev/') or not os.path.isabs(port):
        raise ValueError('an explicit POSIX serial device is required')
    info = os.stat(port, follow_symlinks=False)
    if not stat.S_ISCHR(info.st_mode):
        raise ValueError('serial port must be a real character device, not a symlink')
    return port


def main(argv=None):
    parser = argparse.ArgumentParser(description='Manual, limited Meshtastic test signals only')
    parser.add_argument('action', choices=['send', 'listen'])
    parser.add_argument('--port', required=True)
    parser.add_argument('--peer', required=True, help='explicit ! followed by eight hex digits')
    parser.add_argument('--channel', required=True, type=int)
    parser.add_argument('--signal', choices=['hello', 'check'], default='hello')
    parser.add_argument('--timeout', type=int, default=15)
    args = parser.parse_args(argv)
    if not flag('GHOSTCORP_MESH_ENABLED'):
        print('Meshtastic adapter disabled.')
        return 0
    if args.action == 'send' and not flag('GHOSTCORP_MESH_SEND_ENABLED'):
        print('Radio transmission disabled.')
        return 0
    try:
        port = check_port(args.port)
        peer = node_id(args.peer)
        channel = channel_number(args.channel)
        if not 1 <= args.timeout <= 30:
            raise ValueError('invalid listen timeout')
        from meshtastic.serial_interface import SerialInterface
        from pubsub import pub
        if args.action == 'send':
            interface = SerialInterface(devPath=port, timeout=15)
            try:
                send_signal(interface, peer, channel, args.signal)
            finally:
                interface.close()
            print('Signal queued; delivery not verified.')
        else:
            result = receive_signal(SerialInterface, pub, port, peer, channel, args.timeout)
            print('Recognized signal received; sender not verified.' if result['signal'] else 'No recognized signal received.')
        return 0
    except (ValueError, OSError, ImportError):
        print('Radio unavailable or configuration invalid; see docs/MESHTASTIC-AND-OPTIMIZER.md.')
        return 2
    except Exception:
        # Never print peer data, raw packets, port paths or library exceptions.
        print('Radio operation failed; see docs/MESHTASTIC-AND-OPTIMIZER.md.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
