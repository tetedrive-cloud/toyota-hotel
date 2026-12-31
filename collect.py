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


def keep_awake():
    """Windows で、収集中だけ PC がスリープしないようにする（画面が消える・ロックされるのは構わない）。"""
    if os.name == "nt":
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)


async def main():
    keep_awake()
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
        priced = sum(1 for _, _, r in results for k in ("noBf", "withBf") if (r.get(k) or {}).get("price"))
        conds = sum(1 for _, _, r in results for k in ("noBf", "withBf") if k in r)
        healthy = priced >= conds * 0.1   # 1割も取れない＝Google の表示が想定と違う
        if not healthy or os.environ.get("SNAPSHOT") == "1":
            await snapshot(s, dates[min(7, len(dates) - 1)])
    finally:
        await s.close()

    print(f"料金が取れた条件: {priced}/{conds}件、{time.time() - t0:.0f}秒", flush=True)
    if not healthy:
        # 前回のデータは上書きしない。GitHub に「失敗」として通知させる
        print("料金がほとんど取れませんでした。docs/debug/ に Google の画面を保存しました。")
        sys.exit(1)

    if os.environ.get("NO_SAVE") == "1":
        print("テスト実行のため料金データは保存しません。", flush=True)
        return

    old = load_old()
    stamp = datetime.datetime.now(JST).strftime("%m/%d %H:%M")
    days, kept = {}, 0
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
        days.setdefault(key, {})[h["id"]] = entry

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    data = {"generatedAt": datetime.datetime.now(JST).isoformat(timespec="minutes"),
            "hotels": scraper.HOTELS, "days": days}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"保存しました（エラーで前回分を使用 {kept}件）", flush=True)


async def snapshot(s, d):
    """原因調査用に、Google の画面（写真と文字）を docs/debug/ に保存する。"""
    out = os.path.join(HERE, "docs", "debug")
    os.makedirs(out, exist_ok=True)
    h = scraper.HOTEL_BY_ID["atinn"]
    page = await s._ctx.new_page()

    async def save(name):
        await page.screenshot(path=os.path.join(out, name + ".png"), full_page=True)
        labels = await page.locator("button[aria-label]").evaluate_all(
            "els => els.filter(e => e.offsetParent).map(e => e.getAttribute('aria-label'))")
        with open(os.path.join(out, name + ".txt"), "w", encoding="utf-8") as f:
            f.write("URL: " + page.url + "\n\n== offers ==\n")
            f.write(json.dumps(await page.evaluate(scraper.OFFERS_JS), ensure_ascii=False, indent=1))
            f.write("\n\n== buttons ==\n" + "\n".join(labels[:150]))
            f.write("\n\n== text ==\n" + (await page.inner_text("body"))[:8000])

    try:
        await page.goto(scraper.search_url(h["query"], d, 1), wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(5000)
        await save("1_open")
        await s._open_prices_tab(page, h)
        await save("2_prices")
        await s._toggle(page, "禁煙")
        await save("3_nonsmoking")
    except Exception as e:
        with open(os.path.join(out, "error.txt"), "w", encoding="utf-8") as f:
            f.write(f"{type(e).__name__}: {e}")
    finally:
        await page.close()

if __name__ == "__main__":
    asyncio.run(main())
