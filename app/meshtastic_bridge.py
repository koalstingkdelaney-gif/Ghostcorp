"""Manual, narrow Meshtastic test signals; no automatic bridging or commands."""
import re
import threading

SIGNALS = {'hello': 'GC1 HELLO', 'check': 'GC1 CHECK'}
MAX_LISTEN_SECONDS = 30


def node_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'![0-9a-fA-F]{8}', value):
        raise ValueError('an explicit node ID is required')
    normalized = value.lower()
    if normalized in {'!ffffffff', '!00000000'}:
        raise ValueError('broadcast or invalid node IDs are not allowed')
    return normalized


def channel_number(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 7:
        raise ValueError('channel must be 0 through 7')
    return value


def send_signal(interface, destination, channel, signal):
    destination = node_id(destination)
    channel = channel_number(channel)
    if signal not in SIGNALS:
        raise ValueError('unsupported signal')
    # No free-text input, automatic broadcast, acknowledgement retry, or payload forwarding.
    interface.sendText(SIGNALS[signal], destinationId=destination, channelIndex=channel, wantAck=False)
    return 'queued_delivery_unverified'


def receive_signal(interface_factory, pub, port, expected_node, channel, timeout):
    expected_node = node_id(expected_node)
    channel = channel_number(channel)
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= MAX_LISTEN_SECONDS:
        raise ValueError('listen timeout must be between 1 and 30 seconds')
    event = threading.Event()
    signal = []
    lock = threading.Lock()
    def on_receive(packet, interface):
        if not isinstance(packet, dict):
            return
        source = packet.get('fromId')
        decoded = packet.get('decoded')
        if (not isinstance(source, str) or source.lower() != expected_node or
                packet.get('channel', 0) != channel or not isinstance(decoded, dict) or
                decoded.get('portnum') != 'TEXT_MESSAGE_APP'):
            return
        text = decoded.get('text')
        for key, message in SIGNALS.items():
            if text == message:
                with lock:
                    if not event.is_set():
                        signal.append(key)
                        event.set()
                return
    pub.subscribe(on_receive, 'meshtastic.receive.text')
    interface = None
    try:
        interface = interface_factory(devPath=port, timeout=15)
        event.wait(timeout)
        return {'signal': signal[0] if signal else None, 'sender_verified': False,
                'action_taken': False}
    finally:
        try:
            if interface is not None:
                interface.close()
        finally:
            pub.unsubscribe(on_receive, 'meshtastic.receive.text')
