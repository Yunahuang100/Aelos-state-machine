# -*- coding: utf-8 -*-
"""Aelos 月面物资转运 · PC 上位机网页版。

在电脑上运行本程序，浏览器打开 http://127.0.0.1:8000 即可：
    python host/web_dashboard.py --source mock
    python host/web_dashboard.py --source replay --replay-file host/sample_after_a.jsonl
    python host/web_dashboard.py --source live --robot 10.85.117.93

浏览器只负责显示；真正的上位机程序、数据缓存和 TCP 客户端都在 PC 上。
"""
import argparse
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST_DIR = Path(__file__).resolve().parent
ROOT = HOST_DIR.parent
sys.path.insert(0, str(ROOT))

from host.mock_data import mock_sequence  # noqa: E402

INDEX_PATH = HOST_DIR / "index.html"
MAP_PATH = ROOT / "docs" / "field_map_20261221.png"


class BaseSource:
    name = "base"
    control_ok = False

    def __init__(self):
        self.latest = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.finished = False

    def get_latest(self):
        with self._lock:
            return self.latest

    def get_host(self):
        return {
            "source": self.name,
            "connected": True,
            "control_ok": self.control_ok,
            "finished": self.finished,
        }

    def send_command(self, cmd):
        return False, "当前数据源不支持控制"

    def close(self):
        self._stop.set()


class MockSource(BaseSource):
    name = "mock"

    def __init__(self):
        super().__init__()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        seq = 0
        while not self._stop.is_set():
            for snap in mock_sequence(time.time()):
                if self._stop.is_set():
                    return
                seq += 1
                snap["seq"] = seq
                with self._lock:
                    self.latest = snap
                self._stop.wait(0.5)
            self._stop.wait(0.5)


class ReplaySource(BaseSource):
    name = "replay"

    def __init__(self, path, speed=1.0, loop=False):
        super().__init__()
        self.path = Path(path)
        self.speed = max(0.1, float(speed))
        self.loop = bool(loop)
        self._records = []
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    self._records.append(json.loads(line))
                except ValueError:
                    continue
        if not self._records:
            raise ValueError("回放文件里没有有效 JSON 记录：%s" % self.path)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            first_ts = self._records[0].get("ts")
            loop_start = time.monotonic()
            base = float(first_ts) if isinstance(first_ts, (int, float)) else 0.0
            for rec in self._records:
                if self._stop.is_set():
                    return
                ts = rec.get("ts")
                if isinstance(ts, (int, float)) and first_ts is not None:
                    target = loop_start + (float(ts) - base) / self.speed
                    while not self._stop.is_set():
                        remaining = target - time.monotonic()
                        if remaining <= 0:
                            break
                        self._stop.wait(min(remaining, 0.1))
                with self._lock:
                    self.latest = rec
            self.finished = True
            if not self.loop:
                return
            with self._lock:
                self.latest = None
            self._stop.wait(0.5)

    def get_host(self):
        info = super().get_host()
        info["finished"] = self.finished
        info["file"] = str(self.path)
        return info


class LiveSource(BaseSource):
    name = "live"
    control_ok = True

    def __init__(self, robot, port=8765):
        super().__init__()
        self.robot = robot
        self.port = int(port)
        self.connected = False
        self._sock = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def get_host(self):
        with self._lock:
            connected = self.connected
        return {
            "source": self.name,
            "connected": connected,
            "control_ok": bool(self.control_ok and connected),
            "finished": False,
            "robot": "%s:%d" % (self.robot, self.port),
        }

    def _run(self):
        while not self._stop.is_set():
            try:
                sock = socket.create_connection((self.robot, self.port), timeout=2.0)
            except OSError:
                with self._lock:
                    self.connected = False
                    self._sock = None
                self._stop.wait(1.0)
                continue
            with self._lock:
                self._sock = sock
                self.connected = True
            try:
                sock.settimeout(None)
                fh = sock.makefile("r", encoding="utf-8", errors="ignore")
                for line in fh:
                    if self._stop.is_set():
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(data, dict):
                        with self._lock:
                            self.latest = data
            except OSError:
                pass
            finally:
                with self._lock:
                    self.connected = False
                    if self._sock is sock:
                        self._sock = None
                try:
                    sock.close()
                except OSError:
                    pass
            if not self._stop.is_set():
                self._stop.wait(0.5)

    def send_command(self, cmd):
        payload = (json.dumps({"cmd": cmd}, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            sock = self._sock
        if sock is None:
            return False, "机器人未连接"
        try:
            sock.sendall(payload)
        except OSError as exc:
            return False, "发送失败：%s" % exc
        return True, "已发送 %s" % cmd

    def close(self):
        super().close()
        with self._lock:
            sock = self._sock
            self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


class Dashboard:
    def __init__(self, source):
        self.source = source

    def status(self):
        return {
            "host": self.source.get_host(),
            "data": self.source.get_latest(),
            "server_ts": time.time(),
        }

    def command(self, cmd):
        if cmd not in ("pause", "resume", "estop"):
            return {"ok": False, "message": "不支持的命令：%s" % cmd}
        info = self.source.get_host()
        if not info.get("control_ok"):
            return {"ok": False, "message": "当前是 %s 模式，控制仅 LIVE 有效" % info.get("source")}
        ok, msg = self.source.send_command(cmd)
        return {"ok": bool(ok), "message": msg}


def _make_handler(dashboard):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send(self, code, body, content_type):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                if not INDEX_PATH.exists():
                    self._send(404, b"index.html not found", "text/plain")
                    return
                self._send(200, INDEX_PATH.read_bytes(), "text/html; charset=utf-8")
            elif path == "/field_map.png":
                if not MAP_PATH.exists():
                    self._send(404, b"field map not found", "text/plain")
                    return
                self._send(200, MAP_PATH.read_bytes(), "image/png")
            elif path == "/api/status":
                body = json.dumps(dashboard.status(), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            elif path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path != "/api/control":
                self._send(404, b"not found", "text/plain")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8")
                item = json.loads(raw)
                cmd = item.get("cmd", "")
            except (ValueError, TypeError):
                self._send(400, b"bad json", "application/json")
                return
            reply = dashboard.command(cmd)
            body = json.dumps(reply, ensure_ascii=False).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description="Aelos 上位机网页看板")
    parser.add_argument("--source", choices=["mock", "replay", "live"], default="mock")
    parser.add_argument("--robot", default="127.0.0.1", help="live 模式机器人 IP")
    parser.add_argument("--robot-port", type=int, default=8765,
                        help="机器人 bridge/host_link.py 端口")
    parser.add_argument("--replay-file", default=None, help="replay 模式 JSONL 文件")
    parser.add_argument("--replay-speed", type=float, default=1.0)
    parser.add_argument("--replay-loop", action="store_true")
    parser.add_argument("--http-host", default="127.0.0.1")
    parser.add_argument("--http-port", type=int, default=8000)
    args = parser.parse_args(argv)

    if args.source == "replay" and not args.replay_file:
        parser.error("--source replay 需要 --replay-file")
    if args.source == "mock":
        source = MockSource()
    elif args.source == "replay":
        source = ReplaySource(args.replay_file, speed=args.replay_speed,
                              loop=args.replay_loop)
    else:
        source = LiveSource(args.robot, args.robot_port)

    dashboard = Dashboard(source)
    Handler = _make_handler(dashboard)
    server = ThreadingHTTPServer((args.http_host, args.http_port), Handler)
    url = "http://%s:%d" % (args.http_host, args.http_port)
    print("上位机网页看板：%s" % url)
    print("数据源：%s" % args.source)
    if args.source == "live":
        print("机器人：%s:%d" % (args.robot, args.robot_port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止上位机。")
    finally:
        server.server_close()
        source.close()


if __name__ == "__main__":
    main()
