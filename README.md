# BBQ10 Keyboard (bredhat / lotlab firmware) 逆向 + 开源工具

把一把市面常见、却几乎没有公开技术资料的 **bredhat BBQ10**(黑莓 Q10 原装 QWERTY 键盘 + BB9900 触摸板改装件,USB-C + 蓝牙双模)彻底玩明白:辨识硬件、摸清本地配置协议、用一个不依赖官方工具的命令行工具 **`bbq10ctl`** 备份 / 还原 / 改键。

> 官方「bredhat 配置工具」2022 年已停更:仅 Intel、SSL 证书过期、在线/更新服务器全死。
> 本项目最初逆向出它的本地 REST API 与 keymap 二进制格式,让这把键盘**脱离官方工具也能完全掌控**。
> 现已进一步实现**直接 USB HID 通信**，无需运行官方 .NET server，也无需 Rosetta。

## 这是什么设备

- 厂商串 `bredhat`,VID `0x6666` / PID `0x8888`,USB Full-Speed。
- **lotlab 的 TMK 风格固件**(8 层),非 ZitaoTech/ZMK。
- USB 同时暴露标准键盘 / Consumer / System Control / Mouse 等 HID 功能，
  以及用于配置的 vendor-defined HID 接口。
- 配置协议使用 HID Report ID `0x3F`，支持读取/写入 keymap、fn、macro 及配置保存/恢复。

完整逆向(USB 身份、官方工具架构、REST API、USB HID 配置协议、keymap 二进制格式与编码、宏格式)见 **[`docs/reverse-engineering.md`](docs/reverse-engineering.md)**。

## 快速上手

需要：

- Python 3
- [`hidapi`](https://pypi.org/project/hidapi/)

安装依赖：

```bash
python3 -m pip install hidapi
```

Linux 下还需要当前用户具有对应 hidraw 设备的访问权限。
测试时可临时使用 sudo；长期使用建议配置 udev 规则。

然后用本项目工具。

### 图形界面(推荐)

```bash
python3 tools/bbq10ctl.py serve          # 起本地编辑器
# 浏览器打开 http://127.0.0.1:8770
```

可视化 7×5 键盘 × 8 层,点一个键 → 选行为(普通键 / 修饰+键 / 层操作 / 媒体键 / 宏 / 原始码)→ 应用,即时通过 USB HID 写入键盘。顶部「备份 / 还原」按钮。纯本地 http,无证书/代理/DNS 坑。

### 命令行

```bash
python3 tools/bbq10ctl.py list                  # 显示键盘
python3 tools/bbq10ctl.py info                  # 设备详情
python3 tools/bbq10ctl.py dump                  # 打印当前 keymap(复杂键已解码)

python3 tools/bbq10ctl.py backup my.json        # 备份 keymap+fn+macro
python3 tools/bbq10ctl.py restore my.json       # 还原

python3 tools/bbq10ctl.py getkey 0 3 1          # 读取单键
python3 tools/bbq10ctl.py setkey 0 3 1 F9       # 普通键
python3 tools/bbq10ctl.py setkey 1 0 0 LShift+3 # 符号(复杂键,自动入 fn 表)
python3 tools/bbq10ctl.py setkey 0 4 0 MO(2)    # 层操作
python3 tools/bbq10ctl.py setkey 0 6 0 VOLUP    # 媒体键
```

坐标 `L 层(0-7) R 行(0-6) C 列(0-4)`。**复杂键(符号/层切换/宏/媒体键)全支持**,自动管理 fn 索引表(全键盘上限 32 种);高级动作可用原始码 `0xA2F1` 兜底。

每次写入自动先备份 + 回读校验。编解码见 `tools/bbq10codec.py`(设备↔16位码,已字节级验证)。设备通信见：`tools/bbq10hid/`

## USB HID 配置接口

本项目现在可以直接访问键盘的 vendor-defined USB HID 配置接口，
不再需要官方 .NET server 作为 USB 桥。

协议基本格式：

```text
Request:
  byte 0   report ID = 0x3F
  byte 1   command
  byte 2   payload length
  byte 3+  payload

Response:
  byte 0   report ID = 0x3F
  byte 1   result
  byte 2   payload length
  byte 3+  payload
```

已验证：

- 读取设备信息
- 读取 / 写入 keymap
- 读取 / 写入 fn table
- 读取 / 写入 macro
- 配置 reload / save / reset
- 写入后回读校验

当前已在 bredhat BBQ10 Rev.A、protocol v4、firmware `E9FA8E68` 上实机验证。

更多细节见 [`docs/reverse-engineering.md`](docs/reverse-engineering.md)。

## Linux hidraw 权限

若运行时出现 `OSError: open failed` 但设备可以被枚举，通常是 `hidraw` 权限问题。

可先临时验证：

```bash
sudo -E python3 tools/bbq10ctl.py dump
```

长期使用建议添加 udev 规则，例如：

```udev
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="6666", ATTRS{idProduct}=="8888", MODE="0660", TAG+="uaccess"
```

然后重新加载规则并重新插拔键盘。

## 仓库结构

```text
bbq10-keyboard/
├── README.md                       公开说明(本文件)
├── tools/
│   ├── bbq10ctl.py                 CLI + 编辑器 server(list/dump/backup/restore/setkey/serve)
│   ├── bbq10codec.py               编解码库(设备 keymap+fn ↔ 16位码,字节级验证)
│   ├── bbq10hid/
│   │   ├── __init__.py
│   │   ├── api.py
│   │   └── device.py
│   └── editor.html                 可视化网页编辑器(serve 托管)
├── docs/
│   ├── reverse-engineering.md      逆向笔记(身份 / 协议 / 格式)
│   └── runbook.md                  操作手册(启动 / 改键 / 备份还原 / 排错)
├── CLAUDE.md / PRD.md              开发上下文(可忽略)
└── backups/                        个人备份(gitignore,含设备序列号不入库)
```

## 路线图

- ✅ 复杂键(符号/层切换/宏/媒体键)编解码 + 图形编辑器(已完成)。
- ✅ 直接访问键盘 USB HID 配置接口，去掉官方 .NET server / Rosetta 依赖。
- 高级动作(tap-mod / layer-modify / BT 槽 / RGB)的助记符:位域已知,待用官方 UI 当真值机逐类对验实机行为(当前可用原始码设置)。
- 改进多设备发现与选择。
- 完善跨平台 USB HID 支持与错误处理。
- (可选)开背盖确认主控;若 nRF52840 则评估刷开源 ZMK。

## 安全

- keymap 写入不会刷砖(最坏键位错,重写即可);本工具不触碰固件本身。
- 改键前务必 `backup`(`setkey` 会自动先备份)。

## 致谢 / 声明

硬件与官方固件 © bredhat;固件框架 lotlab(TMK 风格)。本项目仅为互操作目的逆向其**本地配置接口**,不含任何官方固件或工具的代码/二进制,纯属个人折腾与学习。

---

### English (short)

`bbq10ctl` is an open Python tool for backing up, restoring and remapping
a **bredhat BBQ10** keyboard
(BlackBerry Q10 keys + BB9900 trackpad, lotlab/TMK-style firmware).

The original vendor configurator is effectively abandoned.
This project reverse-engineered its local configuration API, keymap binary format,
and USB HID configuration protocol.

`bbq10ctl` now communicates **directly with the keyboard over USB HID**,
so the vendor .NET server and Rosetta are no longer required.

Features include:

- direct USB HID device access
- keymap / fn / macro backup and restore
- decoded 8-layer keymap dump
- single-key remapping with read-back verification
- local browser-based keymap editor

Requires Python 3 and `hidapi`.

Full reverse-engineering notes:
[`docs/reverse-engineering.md`](docs/reverse-engineering.md).
