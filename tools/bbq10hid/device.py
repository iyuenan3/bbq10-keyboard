from dataclasses import dataclass

import hid

from .api import (
    find_device,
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


@dataclass
class Backup:
    info: object
    keymap: bytes
    fn: bytes
    macro: bytes


class BBQ10Device:
    def __init__(self, path: bytes | None = None):
        self.path = path
        self.dev = None
        self.packet_size = 56

    def open(self):
        if self.dev is not None:
            return self

        if self.path is None:
            target = find_device()
            self.path = target["path"]

        self.dev = hid.Device(path=self.path)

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
    
    def backup(self) -> Backup:
        return Backup(
            info=self.get_info(),
            keymap=self.get_keymap(),
            fn=self.get_fn(),
            macro=self.get_macro(),
        )
    
    def discard(self) -> None:
        self._require_open()
        discard(self.dev)


    def save(self) -> None:
        self._require_open()
        save(self.dev)


    def reset(self) -> None:
        self._require_open()
        reset(self.dev)
