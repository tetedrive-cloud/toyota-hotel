"""今日から DAYS 日分（1泊・大人1名・禁煙）の料金をまとめて調べ、docs/data/prices.json に保存する。
GitHub Actions から毎日実行する。PC で試すとき:  set DAYS=1 のうえ  uv run --no-project --with playwright python -I -X utf8 collect.py
"""
import asyncio
import datetime
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I でも scraper.py を読めるように
import scraper  # noqa: E402

DAYS = int(os.environ.get("DAYS", "35"))
CONCURRENCY = int(os.environ.get("CONCURRENCY", "4"))
OUT = os.path.join(HERE, "docs", "data", "prices.json")
JST = datetime.timezone(datetime.timedelta(hours=9))


def slim(o):
    """画面で使う項目だけ残す（ファイルを小さくするため）。"""
    if not o:
        return None
    return {k: o[k] for k in ("price", "provider", "meal", "bookingUrl", "googleUrl", "error") if o.get(k) is not None}


def load_old():
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f).get("days", {})
    except Exception:
        return {}


async def main():
    now = datetime.datetime.now(JST)
    dates = [now.date() + datetime.timedelta(days=i) for i in range(DAYS)]
    total = len(dates) * len(scraper.HOTELS)
    print(f"{now:%Y-%m-%d %H:%M} 開始: {len(dates)}日 × {len(scraper.HOTELS)}軒 = {total}件（同時 {CONCURRENCY}）", flush=True)

    s = scraper.Scraper(concurrency=CONCURRENCY)
    await s.start()
    done = 0
    t0 = time.time()

    async def one(d, h):
        nonlocal done
        r = await s.hotel(h["id"], d, 1)
        done += 1
        if done % 10 == 0 or done == total:
            print(f"  {done}/{total}  {time.time() - t0:5.0f}秒", flush=True)
        return d, h, r

    try:
        results = await asyncio.gather(*(one(d, h) for d in dates for h in scraper.HOTELS))
    finally:
        await s.close()

    old = load_old()
    stamp = datetime.datetime.now(JST).strftime("%m/%d %H:%M")
    days, ok, kept = {}, 0, 0
    for d, h, r in results:
        key = d.isoformat()
        entry = {"googleUrl": r.get("googleUrl"), "fetchedAt": stamp}
        for k in ("noBf", "withBf"):
            if k in r:
                entry[k] = slim(r[k])
        if r.get("error"):
            prev = old.get(key, {}).get(h["id"])
            if prev:  # 取得に失敗したら前回のデータを残す（取得時刻つき）
                entry = prev
                kept += 1
        else:
            ok += 1
        days.setdefault(key, {})[h["id"]] = entry

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    data = {"generatedAt": datetime.datetime.now(JST).isoformat(timespec="minutes"),
            "hotels": scraper.HOTELS, "days": days}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))

    print(f"完了: 成功 {ok}/{total}件、失敗して前回分を使用 {kept}件、{time.time() - t0:.0f}秒", flush=True)
    if ok < total * 0.3:
        # ほとんど取れない＝Google にブロックされた等。GitHub に失敗として通知させる
        print("取得できた件数が少なすぎます。Google の画面が変わったか、アクセスが制限された可能性があります。")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
