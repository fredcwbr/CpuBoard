"""W2 mux48 wire contract. Legacy 0..9 retain their exact selectors.

Academia Co-scientist / Academia.edu, GPT-6.1 Sol; Frederico's direction.
No guest addresses, device IDs, SLIP fields or printer framing are allocated here.
"""
ESC = 0x1D
MAX_ENDPOINTS = 48


def check_channel(channel):
    if type(channel) is not int or not 0 <= channel < MAX_ENDPOINTS:
        raise ValueError('endpoint must be an integer in 0..47')
    return channel


def encode_packet(channel, data, scheduled_channel):
    check_channel(channel)
    prefix = b'' if channel == scheduled_channel else bytes((ESC, 0x30 + channel))
    return prefix + data.replace(bytes((ESC,)), bytes((ESC, ESC)))


class Decoder:
    """Incremental decoder; invalid selectors quarantine data, never redirect it."""
    def __init__(self, channels=MAX_ENDPOINTS):
        if type(channels) is not int or not 1 <= channels <= MAX_ENDPOINTS:
            raise ValueError('channel count must be in 1..48')
        self.channels = channels
        self.channel = 0
        self.escape = False
        self.invalid_selectors = 0
        self.quarantined_bytes = 0

    def feed(self, data):
        out = []
        buf = bytearray()
        ch = self.channel
        for byte in data:
            if self.escape:
                self.escape = False
                if byte == ESC:
                    if ch is not None:
                        buf.append(byte)
                    else:
                        self.quarantined_bytes += 1
                else:
                    if buf:
                        out.append((ch, bytes(buf)))
                        buf.clear()
                    candidate = byte - 0x30
                    if 0 <= candidate < self.channels:
                        ch = candidate
                    else:
                        ch = None
                        self.invalid_selectors += 1
            elif byte == ESC:
                self.escape = True
            elif ch is not None:
                buf.append(byte)
            else:
                self.quarantined_bytes += 1
        if buf:
            out.append((ch, bytes(buf)))
        self.channel = ch
        return out


def endpoint_identity(channel):
    """Retained board0 bindings only. Spare endpoints do not invent guest devices."""
    check_channel(channel)
    if channel == 0:
        device, kind, unit, name = 0, 'panel', 0, 'PANEL'
    elif 1 <= channel <= 4:
        device, kind, unit, name = channel + 4, 'ti911', channel - 1, f'ST{channel:02}'
    elif 5 <= channel <= 8:
        device, kind, unit, name = channel + 5, 'legacy_eia', channel - 5, f'EIA{channel-5}'
    elif channel == 9:
        device, kind, unit, name = 9, 'lp', 1, 'LP01'
    else:
        return dict(endpoint=channel, selector=0x30+channel, binding=None, mode='raw-unbound')
    return dict(endpoint=channel, selector=0x30+channel,
                binding=dict(board=0, device=device, **{'class': kind}, unit=unit,
                             function=0, name=name), mode='legacy')
