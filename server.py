"""豊田ホテル比較ツールのローカルサーバー。start.bat から起動する。

http://127.0.0.1:8765/            … 画面（index.html）
http://127.0.0.1:8765/api/hotels  … ホテル一覧
http://127.0.0.1:8765/api/hotel?id=atinn&checkin=2027-01-13&nights=1 … 1軒分の料金
"""
import asyncio
import datetime
import json
import os
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I でも scraper.py を読めるように
import scraper  # noqa: E402

PORT = 8765
CACHE_SEC = 20 * 60  # 同じ条件は20分間キャッシュ

loop = asyncio.new_event_loop()
engine = scraper.Scraper()
cache = {}
cache_lock = threading.Lock()


def _run_loop():
    asyncio.set_event_loop(loop)
    loop.run_forever()


def get_hotel(hid, checkin, nights, refresh=False):
    key = (hid, checkin.isoformat(), nights)
    with cache_lock:
        hit = cache.get(key)
    if hit and not refresh and time.time() - hit[0] < CACHE_SEC:
        return hit[1]
    fut = asyncio.run_coroutine_threadsafe(engine.hotel(hid, checkin, nights), loop)
    res = fut.result(timeout=240)
    res["fetchedAt"] = datetime.datetime.now().strftime("%H:%M")
    if not res.get("error"):
        with cache_lock:
            cache[key] = (time.time(), res)
    return res


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # コンソールを静かに

    def _send(self, code, body, ctype):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/hotels":
            return self._json(scraper.HOTELS)
        if u.path == "/api/hotel":
            try:
                hid = q["id"]
                if hid not in scraper.HOTEL_BY_ID:
                    raise ValueError("unknown hotel")
                checkin = datetime.date.fromisoformat(q["checkin"])
                nights = max(1, min(int(q.get("nights", 1)), 7))
            except Exception as e:
                return self._json({"error": f"bad request: {e}"}, 400)
            t0 = time.time()
            res = get_hotel(hid, checkin, nights, refresh=q.get("refresh") == "1")
            print(f"  {datetime.datetime.now():%H:%M:%S}  {scraper.HOTEL_BY_ID[hid]['name']:<8} "
                  f"{checkin} {nights}泊  {time.time() - t0:4.1f}秒" + ("  ※エラー" if res.get("error") else ""))
            return self._json(res)
        self._send(404, "not found", "text/plain; charset=utf-8")


def main():
    url = f"http://127.0.0.1:{PORT}/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print("すでに起動しています。ブラウザで開きます。")
        webbrowser.open(url)
        return

    threading.Thread(target=_run_loop, daemon=True).start()
    print("ブラウザ（Edge）を準備しています…")
    asyncio.run_coroutine_threadsafe(engine.start(), loop).result(timeout=120)

    print(f"起動しました: {url}")
    print("この黒い画面を閉じるとツールは終了します。")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        asyncio.run_coroutine_threadsafe(engine.close(), loop).result(timeout=30)


if __name__ == "__main__":
    main()
