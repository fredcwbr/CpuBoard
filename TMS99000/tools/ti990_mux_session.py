"""W2 single-owner mux event loop; real serial is opened only on explicit run."""
import json
import os
import queue
import select
import signal
import sys

from ti990_mux_io import PTYSet, PTYOutput, open_serial, close_serial
from ti990_mux_protocol import Decoder, endpoint_identity
from ti990_usb_mirror import USBMirror, PendingUSB, RX


def run_session(args):
    # Lazy UI import; unit tests and dry-run inventory do not create a GUI/tty.
    from ti990_mux import (TI911FrameBuffer, start_fb_gui, prepare_rx_payload,
                           translate_vt102_to_ti911, _log_rx)
    identities = [dict(endpoint_identity(ch), pty=args.prefix+str(ch)) for ch in range(args.channels)]
    if args.list_endpoints:
        print(json.dumps(dict(channels=args.channels, endpoints=identities,
                              actual_resources_opened=False), indent=2))
        return
    translated = set(args.ti911_channels if args.ti911 else [])
    if any(ch <= 0 or ch >= args.channels for ch in translated):
        raise ValueError('translated endpoints must be provisioned, non-panel endpoints')
    if 9 in translated:
        raise ValueError('LP01 endpoint9 must remain raw')
    ser_fd = None
    owned = None
    mirror = None
    pending = PendingUSB(args.tx_buffer_bytes)
    outputs = PTYOutput(args.channels, args.rx_buffer_bytes)
    decoder = Decoder(args.channels)
    running = True
    rotate = False
    old_signals = {}
    redraws = queue.Queue(maxsize=16)

    def request_redraw(channel):
        try:
            redraws.put_nowait(channel)
        except queue.Full:
            print('[GUI] redraw queue full; request refused', file=sys.stderr, flush=True)

    def stop(_sig, _frame):
        nonlocal running
        running = False

    def request_rotation(_sig, _frame):
        nonlocal rotate
        rotate = True

    def state():
        return dict(rx_ch=decoder.channel, rx_esc=decoder.escape,
                    invalid_selectors=decoder.invalid_selectors,
                    quarantined_bytes=decoder.quarantined_bytes,
                    tx_ch=pending.accepted_channel, tx_esc=pending.accepted_escape,
                    tx_scheduled_ch=pending.scheduled_channel, unsent_tx_bytes=pending.size,
                    unsent_pty_bytes=[len(b) for b in outputs.parts],
                    tx_queue_stats=pending.snapshot_stats(),
                    pty_queue_stats=outputs.snapshot_stats())
    try:
        # Refuse ownership conflicts; undo only our links if serial setup fails.
        owned = PTYSet(args.prefix, args.channels)
        ser_fd = open_serial(args.port)
        for ch, (link, target, _dev, _ino) in enumerate(owned.links):
            print(f'Channel {ch}: {link} -> {target}', flush=True)
        fbs = {ch: TI911FrameBuffer() for ch in range(1, min(5, args.channels))}
        for ch in translated:
            fbs.setdefault(ch, TI911FrameBuffer())
        if args.mirror:
            mirror = USBMirror(args.mirror_dir,
                dict(port=args.port, channels=args.channels, endpoint_bindings=identities,
                     translation_mode='ti911' if args.ti911 else 'off',
                     translated_endpoints=sorted(translated), software_revision=args.mirror_revision,
                     recorder_revision='ti990-usbmirror-v1', synthetic=False,
                     tx_observation='accepted by host OS/driver; not firmware ACK'),
                max_bytes=args.mirror_queue_bytes, max_records=args.mirror_queue_records)
        if args.gui:
            start_fb_gui(fbs, owned.masters, mirror, redraw_request=request_redraw)
        for sig, handler in [(signal.SIGINT, stop), (signal.SIGTERM, stop)]:
            old_signals[sig] = signal.signal(sig, handler)
        if mirror is not None and hasattr(signal, 'SIGUSR1'):
            old_signals[signal.SIGUSR1] = signal.signal(signal.SIGUSR1, request_rotation)
        print(f'Multiplexing {args.channels} PTYs over {args.port}; '
              f'translated endpoints={sorted(translated)}. Ctrl-C to stop.', flush=True)
        first = 0
        fd_channels = {fd: ch for ch, fd in enumerate(owned.masters)}
        while running:
            for _ in range(16):
                try:
                    channel = redraws.get_nowait()
                except queue.Empty:
                    break
                outputs.enqueue(channel, fbs[channel].diff_vt102(force_full=True))
            if mirror is not None:
                if rotate:
                    rotate = False
                    mirror.request_rotate()
                mirror.poll_controls(state())
            ordered = owned.masters[first:] + owned.masters[:first]
            readers = [ser_fd] + (ordered if pending.observe_read_gate() else [])
            writers = ([ser_fd] if pending.size else []) + [
                fd for ch, fd in enumerate(owned.masters) if outputs.parts[ch]]
            try:
                ready, writable, _ = select.select(readers, writers, [], 0.1)
            except InterruptedError:
                continue
            for fd in ready:
                if fd == ser_fd:
                    try:
                        data = os.read(ser_fd, 4096)
                    except (BlockingIOError, InterruptedError):
                        continue
                    if not data:
                        raise ConnectionError('USB EOF: restart explicitly; no queued replay')
                    if mirror is not None:
                        mirror.record(RX, data)
                    for channel, raw in decoder.feed(data):
                        _log_rx(channel, raw)
                        payload = prepare_rx_payload(channel, raw, fbs,
                            ti911=channel in translated, inspect=args.gui)
                        outputs.enqueue(channel, payload)
                elif pending.can_read():
                    try:
                        raw = os.read(fd, 512)
                    except (BlockingIOError, InterruptedError):
                        continue
                    if raw:
                        ch = fd_channels[fd]
                        data = translate_vt102_to_ti911(raw) if ch in translated else raw
                        pending.enqueue(ch, data)
            # Fairness: a fresh start channel each turn; never busy-drain one PTY.
            first = (first + 1) % args.channels
            for fd in writable:
                if fd == ser_fd:
                    pending.write_ready(ser_fd, mirror.record if mirror else None)
                else:
                    outputs.write_ready(fd_channels[fd], fd)
    finally:
        final = state()
        incomplete = pending.size or any(final['unsent_pty_bytes'])
        reason = 'normal exit'
        if sys.exc_info()[0] is not None:
            reason = 'mux exception: ' + sys.exc_info()[0].__name__
        elif incomplete:
            reason = 'mux exit with unsent bytes; not claimed delivered or replayed'
        if mirror is not None:
            mirror.poll_controls(final)
            mirror.close(final, reason=reason)
        if incomplete or decoder.invalid_selectors:
            print('[MUX boundary] ' + json.dumps(final), file=sys.stderr, flush=True)
        for sig, handler in old_signals.items():
            signal.signal(sig, handler)
        if ser_fd is not None:
            close_serial(ser_fd)
        if owned is not None:
            owned.close()
