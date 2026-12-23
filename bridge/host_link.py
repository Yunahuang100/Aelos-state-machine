# -*- coding: utf-8 -*-
"""机器人端上位机连接：TCP JSON Lines + 可选 JSONL 运行日志。

PC 连接后每秒收到 5~10 条状态快照；PC 也可发
    {"cmd": "pause"} / {"cmd": "resume"} / {"cmd": "estop"}
由 main.py 主循环轮询处理。PC 连不连都不影响状态机运行。
"""

import json
import socket
import threading
import time
from pathlib import Path


class HostLink:
    def __init__(self, host="0.0.0.0", port=8765, rate_hz=10,
                 serve=True, log_path=None):
        self.host = host
        self.port = int(port)
        self.interval = 1.0 / max(1.0, float(rate_hz))
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._payload = None
        self._commands = []
        self._client = None
        self._server = None
        self._thread = None
        self._log_fp = None

        if log_path:
            path = Path(log_path)
            if path.parent and str(path.parent) not in ("", "."):
                path.parent.mkdir(parents=True, exist_ok=True)
            self._log_fp = path.open("a", encoding="utf-8")

        if serve:
            self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server.bind((self.host, self.port))
            self._server.listen(1)
            self._server.settimeout(0.5)
            if self.port == 0:
                self.port = self._server.getsockname()[1]
            self._thread = threading.Thread(target=self._accept_loop,
                                            name="host-link", daemon=True)
            self._thread.start()
            print("[上位机] 状态服务监听 %s:%d" % (self.host, self.port))

    # ------------------------------------------------------------ 主循环接口
    def publish(self, snapshot):
        """发布最新状态快照；可同时在写 JSONL 日志。"""
        payload = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self._payload = payload
            if self._log_fp is not None:
                self._log_fp.write(payload + "\n")
                self._log_fp.flush()

    def poll_commands(self):
        """取走自上轮以来收到的控制命令（保持顺序）。"""
        with self._lock:
            commands, self._commands = self._commands, []
        return commands

    def close(self):
        self._stop.set()
        try:
            if self._server is not None:
                self._server.close()
        except OSError:
            pass
        with self._lock:
            client = self._client
            self._client = None
            fp = self._log_fp
            self._log_fp = None
        for obj in (client,):
            if obj is not None:
                try:
                    obj.close()
                except OSError:
                    pass
        if fp is not None:
            try:
                fp.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    # ------------------------------------------------------------ 网络线程
    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, addr = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            print("[上位机] PC 已连接：%s:%s" % (addr[0], addr[1]))
            with self._lock:
                self._client = conn
            self._serve_client(conn)
            with self._lock:
                if self._client is conn:
                    self._client = None
            try:
                conn.close()
            except OSError:
                pass
            print("[上位机] PC 连接结束")

    def _serve_client(self, conn):
        conn.settimeout(0.05)
        buf = b""
        last_send = 0.0
        while not self._stop.is_set():
            now = time.monotonic()
            if now - last_send >= self.interval:
                with self._lock:
                    payload = self._payload
                if payload is not None:
                    try:
                        conn.sendall(payload.encode("utf-8") + b"\n")
                    except OSError:
                        break
                    last_send = now
            try:
                data = conn.recv(4096)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    self._handle_line(line)
            except socket.timeout:
                continue
            except OSError:
                break

    def _handle_line(self, line):
        try:
            item = json.loads(line.decode("utf-8", errors="ignore").strip())
        except (ValueError, TypeError):
            return
        if isinstance(item, dict) and item.get("cmd"):
            with self._lock:
                self._commands.append(item)
