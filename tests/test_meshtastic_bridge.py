import inspect
import os

import pytest

from app.meshtastic_bridge import SIGNALS, channel_number, node_id, receive_signal, send_signal
from scripts import meshtastic_signal


class FakeRadio:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.calls = []
        self.closed = False

    def sendText(self, *args, **kwargs):
        self.calls.append((args, kwargs))

    def close(self):
        self.closed = True


@pytest.mark.parametrize('value', ['^all', '!ffffffff', '!00000000', '!123', 'example', '!12345678\n'])
def test_rejects_broadcast_and_bad_nodes(value):
    with pytest.raises(ValueError):
        node_id(value)


def test_send_only_fixed_signal_to_specific_peer():
    radio = FakeRadio()
    assert send_signal(radio, '!ABCDEF12', 2, 'hello') == 'queued_delivery_unverified'
    assert radio.calls == [((SIGNALS['hello'],), {'destinationId': '!abcdef12', 'channelIndex': 2, 'wantAck': False})]
    with pytest.raises(ValueError):
        send_signal(radio, '!abcdef12', 0, 'send my private data')
    for value in [-1, 8, True, '1']:
        with pytest.raises(ValueError):
            channel_number(value)
    assert len(radio.calls) == 1


class FakePub:
    def __init__(self):
        self.handler = None
        self.unsubscribed = False

    def subscribe(self, handler, topic):
        assert topic == 'meshtastic.receive.text'
        self.handler = handler

    def unsubscribe(self, handler, topic):
        assert handler is self.handler
        self.unsubscribed = True


def test_receive_accepts_only_exact_signal_no_commands_or_data_forwarding():
    pub = FakePub()
    radio = FakeRadio()
    def factory(**kwargs):
        for packet in [
            {'fromId': '!12345678', 'decoded': {'portnum': 'TEXT_MESSAGE_APP', 'text': 'do something dangerous'}},
            {'fromId': '!87654321', 'decoded': {'portnum': 'TEXT_MESSAGE_APP', 'text': 'GC1 HELLO'}},
            {'fromId': '!12345678', 'channel': 1, 'decoded': {'portnum': 'TEXT_MESSAGE_APP', 'text': 'GC1 HELLO'}},
            {'fromId': '!12345678', 'decoded': {'portnum': 'TEXT_MESSAGE_APP', 'text': 'GC1 CHECK'}},
        ]:
            pub.handler(packet, radio)
        return radio
    result = receive_signal(factory, pub, '/dev/test', '!12345678', 0, 1)
    assert result == {'signal': 'check', 'sender_verified': False, 'action_taken': False}
    assert radio.closed and pub.unsubscribed and not radio.calls


def test_receive_cleanup_on_connect_error():
    pub = FakePub()
    def failed(**kwargs):
        raise OSError('private information')
    with pytest.raises(OSError):
        receive_signal(failed, pub, '/dev/test', '!12345678', 0, 1)
    assert pub.unsubscribed


def test_disabled_by_default_and_requires_separate_send_flag(monkeypatch):
    monkeypatch.delenv('GHOSTCORP_MESH_ENABLED', raising=False)
    monkeypatch.delenv('GHOSTCORP_MESH_SEND_ENABLED', raising=False)
    args = ['send', '--port', '/dev/example', '--peer', '!12345678', '--channel', '0']
    assert meshtastic_signal.main(args) == 0
    monkeypatch.setenv('GHOSTCORP_MESH_ENABLED', '1')
    assert meshtastic_signal.main(args) == 0


def test_port_must_be_explicit_character_device(tmp_path):
    f = tmp_path / 'file'
    f.write_text('test')
    with pytest.raises(ValueError):
        meshtastic_signal.check_port(str(f))
    if os.name == 'posix' and os.path.exists('/dev/null'):
        assert meshtastic_signal.check_port('/dev/null') == '/dev/null'


def test_optional_library_api_signatures_if_installed():
    serial = pytest.importorskip('meshtastic.serial_interface')
    mesh = pytest.importorskip('meshtastic.mesh_interface')
    assert 'devPath' in inspect.signature(serial.SerialInterface.__init__).parameters
    signature = inspect.signature(mesh.MeshInterface.sendText)
    assert {'destinationId', 'channelIndex', 'wantAck'} <= signature.parameters.keys()


def test_real_pubsub_protocol_with_fake_radio_if_installed():
    pub = pytest.importorskip('pubsub.pub')
    pytest.importorskip('meshtastic.mesh_interface')  # loads official topic conventions
    radio = FakeRadio()
    def factory(**kwargs):
        pub.sendMessage('meshtastic.receive.text', packet={'fromId': '!12345678',
            'decoded': {'portnum': 'TEXT_MESSAGE_APP', 'text': 'GC1 HELLO'}}, interface=radio)
        return radio
    result = receive_signal(factory, pub, '/dev/test', '!12345678', 0, 1)
    assert result['signal'] == 'hello' and not result['sender_verified']
    assert radio.closed
