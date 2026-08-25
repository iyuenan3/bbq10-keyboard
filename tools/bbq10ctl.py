#!/usr/bin/env python3
"""
bbq10ctl — BBQ10 (bredhat / lotlab firmware) 键盘配置命令行工具

经厂商本地 server REST API(http://127.0.0.1:5000,纯 http,无需证书/代理/DNS)
读写键盘。编解码见同目录 bbq10codec.py(设备 keymap+fn <-> 16位码,已字节级验证)。

前置:bredhat 本地 server 在跑(USB 桥)。Apple Silicon 装 Rosetta 后:
  cd ~/bbq10-bredhat-tool && ./bredhat
路线图 v0.2:直接走 USB HID,去掉对该 server 的依赖。

命令:
  list                          列出已连接键盘
  info [ID]                     设备详情
  dump [ID]                     打印当前 keymap(复杂键已解码)
  backup <file> [ID]            备份 keymap+fn+macro 到 JSON
  restore <file> [ID]           从备份还原
  getkey L R C [ID]             读单键
  setkey L R C <KEY> [ID]       写单键(支持复杂键;自动先备份+回读校验)
  serve [PORT]                  起本地图形编辑器(默认 8770),浏览器打开改键

KEY:键名 A 9 F9 ENTER SPACE -;修饰键 LSHIFT;修饰+键 LShift+3;
     层操作 MO(2) TG(3) TO(1) DF(0);宏 MACRO0;媒体键 VOLUP MUTE NEXT;
     或原始 16 位码 0xA2F1(高级动作的兜底)。
坐标 L=层(0-7) R=行(0-6) C=列(0-4)。复杂键全键盘上限 32 种。
"""
import sys, json, base64, os, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bbq10codec as cdc

from bbq10hid import BBQ10Device

HOST, PORT = "127.0.0.1", 5000


def get_keymap(dev):       return bytearray(dev.get_keymap())
def get_fn(dev):           return bytearray(dev.get_fn())
def get_macro(dev):        return bytearray(dev.get_macro())
def set_keymap(dev, data): dev.set_keymap(bytes(data))
def set_fn(dev, data):     dev.set_fn(bytes(data))
def set_macro(dev, data):  dev.set_macro(bytes(data))


def set_one(dev, L, R, C, code):
    """写单格(自动去重建 fn,keymap+fn 两段同步,回读校验)。返回 ok。"""
    grid = cdc.expand(get_keymap(dev), get_fn(dev))
    grid[L][R][C] = code
    km2, fn2 = cdc.build(grid)                    # 可能因 >32 复杂键 raise ValueError
    set_keymap(dev, km2); set_fn(dev, fn2)
    return cdc.expand(get_keymap(dev), get_fn(dev))[L][R][C] == code


def device_info_dict(dev):
    info = dev.get_info()
    return {
        "id": dev.device_id,
        "vid": info.config_vid,
        "pid": info.config_pid,
        "hwVer": info.hw_version,
        "protocol": info.protocol,
        "firmwareVer": info.firmware,
        "buildDate": info.build_date,
        "funcTable": info.func_table,
    }


def grid_payload(dev):
    grid = cdc.expand(get_keymap(dev), get_fn(dev))
    def cell(L, R, C):
        c = grid[L][R][C]
        return {"code": c, "label": cdc.decode_code(c), "cplx": c > 0xFF}
    layers = [[[cell(L, R, C) for C in range(cdc.NCOLS)] for R in range(cdc.NROWS)] for L in range(cdc.NLAYERS)]
    base = [[cdc.decode_code(grid[0][R][C]) for C in range(cdc.NCOLS)] for R in range(cdc.NROWS)]
    fnused = len({grid[L][R][C] for L in range(cdc.NLAYERS) for R in range(cdc.NROWS)
                  for C in range(cdc.NCOLS) if grid[L][R][C] > 0xFF})
    return {"device": device_info_dict(dev), "layers": layers, "base": base,
            "fnUsed": fnused, "fnCap": cdc.FN_CAP, "nlayers": cdc.NLAYERS,
            "nrows": cdc.NROWS, "ncols": cdc.NCOLS}


def catalog():
    keys = [n for c, n in sorted(cdc.HID.items()) if c not in (0,)]
    return {"keys": keys, "mods": ["LCTRL", "LSHIFT", "LALT", "LGUI"],
            "media": list(cdc.CONSUMER_NAME.values()), "layerOps": ["MO", "TG", "TO", "DF"],
            "nlayers": cdc.NLAYERS}


def cmd_list(dev, _):
    if not dev: print("(无设备)"); return
    info = dev.get_info()
    bd = time.strftime("%Y-%m-%d", time.localtime(info.build_date))
    print(f'VID=0x{info.config_vid} PID=0x{info.config_pid} '
            f'hwVer={info.hw_version} fw={info.firmware} 固件日期={bd}')


def cmd_info(dev, a):
    print(json.dumps(device_info_dict(dev), ensure_ascii=False, indent=2,))


def cmd_dump(dev, a):
    grid = cdc.expand(get_keymap(dev), get_fn(dev))
    for L in range(cdc.NLAYERS):
        cells = [grid[L][R][C] for R in range(cdc.NROWS) for C in range(cdc.NCOLS)]
        if set(cells) <= {0, 1}: continue
        print(f"-- 层{L} --")
        for R in range(cdc.NROWS):
            print("  " + " | ".join(f"{cdc.decode_code(grid[L][R][C]):>11}" for C in range(cdc.NCOLS)))


def _backup_obj(dev):
    info = dev.get_info()
    return {
        "device": device_info_dict(dev),
        "keymap_b64": base64.b64encode(bytes(get_keymap(dev))).decode(),
        "fn_b64": base64.b64encode(bytes(get_fn(dev))).decode(),
        "macro_b64": base64.b64encode(bytes(get_macro(dev))).decode(),
    }


def cmd_backup(dev, a):
    if len(a) != 1: die("用法: backup <file>")
    obj = _backup_obj(dev)
    with open(a[0], "w") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    print(f"已备份 keymap+fn+macro 到 {a[0]}")


def cmd_restore(dev, a):
    if len(a) != 1: die("用法: restore <file>")
    obj = json.load(open(a[0]));
    set_keymap(dev, base64.b64decode(obj["keymap_b64"]))
    if obj.get("fn_b64"): set_fn(dev, base64.b64decode(obj["fn_b64"]))
    if obj.get("macro_b64"): set_macro(dev, base64.b64decode(obj["macro_b64"]))
    info = dev.get_info()
    print(f"已从 {a[0]} 还原 keymap+fn+macro 到设备 {info.config_vid}-{info.config_pid}")


def cmd_getkey(dev, a):
    if len(a) < 3: sys.exit("用法: getkey L R C")
    L, R, C = int(a[0]), int(a[1]), int(a[2]);
    code = cdc.expand(get_keymap(dev), get_fn(dev))[L][R][C]
    print(f"层{L} 行{R} 列{C} = 0x{code:04X} ({cdc.decode_code(code)})")


def cmd_setkey(dev, a):
    if len(a) < 4: sys.exit("用法: setkey L R C <KEY>")
    L, R, C = int(a[0]), int(a[1]), int(a[2]); code = cdc.parse(a[3]);
    # 自动安全备份
    bdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backups")
    os.makedirs(bdir, exist_ok=True)
    info = dev.get_info()
    bf = os.path.join(bdir, f"auto-{info.config_vid}-{info.config_pid}-{int(time.time())}.json")
    cmd_backup(dev, [bf])
    old = cdc.expand(get_keymap(dev), get_fn(dev))[L][R][C]
    if not set_one(dev, L, R, C, code):
        sys.exit("写入校验失败!请用 restore 还原备份")
    print(f"层{L} 行{R} 列{C}: {cdc.decode_code(old)} -> {cdc.decode_code(code)}  ✓ (备份 {bf})")


def cmd_serve(dev, a):
    port = int(a[0]) if a and a[0].isdigit() else 8770
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse, parse_qs
    here = os.path.dirname(os.path.abspath(__file__))
    editor_path = os.path.join(here, "editor.html")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, body, ctype="application/json", code=200):
            if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False)
            if isinstance(body, str): body = body.encode("utf-8")
            self.send_response(code); self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)
        def _body(self):
            n = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(n) or b"{}")
        def do_GET(self):
            p = urlparse(self.path); q = parse_qs(p.query)
            try:
                if p.path == "/":
                    self._send(open(editor_path, encoding="utf-8").read(), "text/html; charset=utf-8")
                elif p.path == "/api/devices": self._send([device_info_dict(dev)])
                elif p.path == "/api/catalog": self._send(catalog())
                elif p.path == "/api/grid": self._send(grid_payload(dev))
                elif p.path == "/api/backup": self._send(_backup_obj(dev))
                else: self._send({"error": "not found"}, code=404)
            except Exception as e:
                self._send({"error": str(e)}, code=500)
        def do_POST(self):
            p = urlparse(self.path)
            try:
                d = self._body()
                if p.path == "/api/setkey":
                    code = cdc.parse(d["key"])
                    ok = set_one(dev, int(d["L"]), int(d["R"]), int(d["C"]), code)
                    self._send({"ok": ok, "code": code, "label": cdc.decode_code(code)})
                elif p.path == "/api/restore":
                    o = d["data"]
                    set_keymap(dev, base64.b64decode(o["keymap_b64"]))
                    if o.get("fn_b64"): set_fn(dev, base64.b64decode(o["fn_b64"]))
                    if o.get("macro_b64"): set_macro(dev, o["macro_b64"])
                    self._send({"ok": True})
                else: self._send({"error": "not found"}, code=404)
            except Exception as e:
                self._send({"error": str(e)}, code=500)

    srv = ThreadingHTTPServer((HOST, port), H)
    print(f"BBQ10 编辑器: http://127.0.0.1:{port}   (Ctrl-C 退出)")
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\n已退出")


CMDS = {"list": cmd_list, "info": cmd_info, "dump": cmd_dump, "backup": cmd_backup,
        "restore": cmd_restore, "getkey": cmd_getkey, "setkey": cmd_setkey, "serve": cmd_serve}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS:
        print(__doc__); print("命令:", " ".join(CMDS)); sys.exit(0 if len(sys.argv) < 2 else 1)
    cmd = sys.argv[1]
    args = sys.argv[2:]
    with BBQ10Device() as dev:
        CMDS[cmd](dev, args)


if __name__ == "__main__":
    main()
