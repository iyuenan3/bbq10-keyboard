from dataclasses import dataclass

REPORT_ID = 63
CMD_GET_INFORMATION = 0x20
CMD_GET_ALL_KEYS    = 0x23
CMD_GET_ALL_FNS     = 0x24
CMD_GET_ALL_MACRO   = 0x27

CMD_SET_ALL_KEYS    = 0x33
CMD_SET_ALL_FNS     = 0x34
CMD_SET_ALL_MACRO   = 0x37

CMD_READ_CONFIG     = 0x3D
CMD_WRITE_CONFIG    = 0x3E
CMD_RESET_CONFIG    = 0x3F


KEYS_PER_ROW   = 5
ROWS_PER_LAYER = 7
BYTES_PER_KEY  = 2


def _drain_input(dev, max_reports: int = 16) -> None:
    for _ in range(max_reports):
        pending = dev.read(64, 1)
        if not pending:
            return
    raise RuntimeError("HID input queue did not drain")


def request(dev, command: int, data: bytes = b"") -> bytes:
    if len(data) > 61:
        raise ValueError("payload too large")

    buf = bytearray(64)
    buf[0] = REPORT_ID
    buf[1] = command
    buf[2] = len(data)
    buf[3:3 + len(data)] = data

    _drain_input(dev)
    dev.write(bytes(buf))

    resp = bytes(dev.read(64, 3000))
    if not resp:
        raise TimeoutError("BBQ10 did not respond")

    if resp[0] != REPORT_ID:
        raise RuntimeError(f"unexpected report ID {resp[0]}")

    result = resp[1]
    length = resp[2]

    if result != 0:
        raise RuntimeError(f"device error {result}")

    return resp[3:3 + length]


@dataclass
class DeviceInfo:
    config_vid: int
    config_pid: int
    hw_version: int
    protocol: int
    firmware: str
    build_date: int
    func_table: int


def get_info(dev) -> DeviceInfo:
    p = request(dev, CMD_GET_INFORMATION)

    return DeviceInfo(
        config_vid=int.from_bytes(p[0:2], "little"),
        config_pid=int.from_bytes(p[2:4], "little"),
        hw_version=p[4],
        protocol=p[5],
        firmware=p[6:10][::-1].hex().upper(),
        build_date=int.from_bytes(p[10:14], "little"),
        func_table=int.from_bytes(p[14:18], "little"),
    )


def get_keymap(dev, packet_size=56) -> bytes:
    offset = 0
    out = bytearray()

    while True:
        chunk = request(
            dev,
            CMD_GET_ALL_KEYS,
            offset.to_bytes(2, "little"),
        )

        out.extend(chunk)
        offset += len(chunk)

        if len(chunk) < packet_size:
            break

    return bytes(out)


def get_fn(dev, packet_size=56) -> bytes:
    offset = 0
    out = bytearray()

    while True:
        chunk = request(
            dev,
            CMD_GET_ALL_FNS,
            bytes([offset]),
        )

        out.extend(chunk)
        offset += len(chunk)

        if len(chunk) < packet_size:
            break

        if offset > 0xFF:
            raise RuntimeError("FN table offset exceeded protocol-v4 range")

    return bytes(out)


def get_macro(dev, packet_size=56) -> bytes:
    offset = 0
    out = bytearray()

    while True:
        chunk = request(
            dev,
            CMD_GET_ALL_MACRO,
            offset.to_bytes(2, "little"),
        )

        out.extend(chunk)
        offset += len(chunk)

        if len(chunk) < packet_size:
            break

    return bytes(out)


def get_config(dev, config_id: int) -> bytes:
    return request(dev, CMD_GET_SINGLE_CONFIG, bytes([config_id]))


def discard(dev) -> None:
    request(dev, CMD_READ_CONFIG, b"\xFF")


def save(dev) -> None:
    request(dev, CMD_WRITE_CONFIG, b"\xFF")


def reset(dev) -> None:
    request(dev, CMD_RESET_CONFIG, b"\xFF")


def _write_chunks(dev, command: int, data: bytes, packet_size: int) -> None:
    for packet_id, offset in enumerate(range(0, len(data), packet_size)):
        chunk = data[offset:offset + packet_size]
        payload = bytes([packet_id]) + chunk
        request(dev, command, payload)


def set_keymap(dev, data: bytes, packet_size: int = 56) -> None:
    _write_chunks(dev, CMD_SET_ALL_KEYS, data, packet_size)


def set_fn(dev, data: bytes, packet_size: int = 56) -> None:
    _write_chunks(dev, CMD_SET_ALL_FNS, data, packet_size)


def set_macro(dev, data: bytes, packet_size: int = 56) -> None:
    _write_chunks(dev, CMD_SET_ALL_MACRO, data, packet_size)


def key_offset(layer: int, row: int, col: int) -> int:
    return (layer * 7 + row) * 5 + col

