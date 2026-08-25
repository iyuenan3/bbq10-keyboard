from dataclasses import dataclass

try:
    import hid
except ImportError as exc:
    raise RuntimeError(
        "Direct USB access requires the 'hidapi' Python package"
    ) from exc

from .api import (
    request,
    get_info,
    get_keymap,
    get_fn,
    get_macro,
    set_keymap,
    set_fn,
    set_macro,
    discard,
    save,
    reset
)

VID = 0x6666
PID = 0x8888


# Prefer the vendor-defined HID interface when the backend exposes
# usage_page. Some hidapi backends report usage_page as 0, so fall
# back to USB interface 2 for this device.
#
# The official configurator identifies the configuration interface
# more robustly by looking for an output report with report ID 0x3F.
def find_device():
    devices = hid.enumerate(VID, PID)
    # Some HIDAPI backends expose usage_page.
    for dev in devices:
        if dev.get("usage_page") == 0xFF00:
            return dev

    # Linux/libusb builds may not report usage_page,
    # but the BBQ10 configurator is USB interface 2.
    for dev in devices:
        if dev.get("interface_number") == 2:
            return dev
    raise RuntimeError("BBQ10 configurator interface not found")


class BBQ10Device:
    def __init__(self, path: bytes | None = None):
        self.path = path
        self.dev = None
        self.device_id = None
        self.packet_size = 56

    def open(self):
        if self.dev is not None:
            return self

        if self.path is None:
            target = find_device()
            self.path = target["path"]
            self.device_id = target.get("serial_number")

        self.dev = hid.device()
        self.dev.open_path(self.path)

        info = self.get_info()

        # Protocol v4 uses the default 56-byte payload size.
        # Later we can add the protocol >= 5 extended-info query here.
        if info.protocol < 5:
            self.packet_size = 56

        return self

    def close(self):
        if self.dev is not None:
            self.dev.close()
            self.dev = None

    def __enter__(self):
        return self.open()

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def _require_open(self):
        if self.dev is None:
            raise RuntimeError("BBQ10Device is not open")

    def request(self, command: int, data: bytes = b"") -> bytes:
        self._require_open()
        return request(self.dev, command, data)

    def get_info(self):
        self._require_open()
        return get_info(self.dev)

    def get_keymap(self):
        self._require_open()
        return get_keymap(self.dev, self.packet_size)

    def get_fn(self):
        self._require_open()
        return get_fn(self.dev, self.packet_size)

    def get_macro(self):
        self._require_open()
        return get_macro(self.dev, self.packet_size)

    def set_keymap(self, data: bytes) -> None:
        self._require_open()
        set_keymap(self.dev, data, self.packet_size)

    def set_fn(self, data: bytes) -> None:
        self._require_open()
        set_fn(self.dev, data, self.packet_size)

    def set_macro(self, data: bytes) -> None:
        self._require_open()
        set_macro(self.dev, data, self.packet_size)
    
    def discard(self) -> None:
        self._require_open()
        discard(self.dev)


    def save(self) -> None:
        self._require_open()
        save(self.dev)


    def reset(self) -> None:
        self._require_open()
        reset(self.dev)
