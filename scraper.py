"""Google ホテル検索から、豊田の定宿7軒の料金（禁煙・1名）を読み取る。"""
import asyncio
import base64
import datetime
import re
import urllib.parse

from playwright.async_api import async_playwright

# breakfast: none=朝食提供なし / free=朝食無料 / extra=朝食別料金（有無両方）
HOTELS = [
    {"id": "livemax",   "name": "リブマックス",   "query": "リブマックス愛知豊田駅前",  "breakfast": "none"},
    {"id": "matsukaze", "name": "松風",           "query": "ホテル松風 豊田市",         "breakfast": "extra"},
    {"id": "atinn",     "name": "アットイン",     "query": "アットインホテル豊田市駅",  "breakfast": "extra"},
    {"id": "sanco",     "name": "三交イン",       "query": "三交イン豊田 四季乃湯",     "breakfast": "free"},
    {"id": "plaza",     "name": "プラザホテル",   "query": "プラザホテル豊田",          "breakfast": "extra", "single_only": True},
    {"id": "center",    "name": "センターホテル", "query": "センターホテルトヨタ",      "breakfast": "free"},
    {"id": "uohachi",   "name": "うお八",         "query": "ロイヤルホテルうお八",      "breakfast": "free"},
]
HOTEL_BY_ID = {h["id"]: h for h in HOTELS}


# ---------- Google の ts パラメータ（日付・人数）を組み立てる ----------
def _ld(tag, b):
    return bytes([tag, len(b)]) + b


def _date(d):
    return bytes([0x08, d.year & 0x7F | 0x80, d.year >> 7, 0x10, d.month, 0x18, d.day])


def make_ts(checkin, nights=1, adults=1):
    checkout = checkin + datetime.timedelta(days=nights)
    guests = b"".join(_ld(0x0A, bytes([8, 3])) for _ in range(adults)) + bytes([0x10, 1])
    dates = _ld(0x12, _ld(0x0A, _date(checkin)) + _ld(0x12, _date(checkout)) + bytes([0x18, nights]))
    f3 = _ld(0x12, dates + bytes([0x32, 2, 8, 1])) + _ld(0x2A, _ld(0x0A, _ld(0x3A, b"JPY")) + bytes([0x1A, 0]))
    raw = bytes([8, 1]) + _ld(0x12, guests) + _ld(0x1A, f3)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def search_url(query, checkin, nights):
    return ("https://www.google.com/travel/search?hl=ja&gl=jp&curr=JPY&q=" + urllib.parse.quote(query)
            + "&ts=" + make_ts(checkin, nights))


# ---------- ページから料金行を取り出す JS ----------
# 「○○ のサイトにアクセス」ボタンごとに、その行（料金・部屋名・食事）を返す
OFFERS_JS = r"""
() => {
  const out = [];
  const SEL = 'button[aria-label$="のサイトにアクセス"]';
  const btns = [...document.querySelectorAll(SEL)].filter(b => b.offsetParent);
  btns.forEach((b, i) => {
    // このボタンだけを含む一番外側の要素 = 1行（部屋名・食事・禁煙などのラベルを含む）
    let row = b;
    while (row.parentElement && row.parentElement.querySelectorAll(SEL).length === 1) row = row.parentElement;
    const t = row.innerText;
    const m = t.match(/泊\s*1\s*名で\s*￥\s*([\d,]+)/);   // 1名の料金だけ
    if (!m) return;
    b.setAttribute('data-offer-idx', String(i));
    out.push({
      idx: i,
      provider: b.getAttribute('aria-label').replace(/\s*のサイトにアクセス$/, ''),
      price: Number(m[1].replace(/,/g, '')),
      text: t.replace(/\s+/g, ' ').slice(0, 160),
    });
  });
  return out;
}
"""


class Scraper:
    def __init__(self, headless=True, concurrency=4):
        self.headless = headless
        self.sem = asyncio.Semaphore(concurrency)
        self._pw = self._browser = self._ctx = None

    async def start(self):
        self._pw = await async_playwright().start()
        # PC では Edge → Chrome、クラウド（Linux）では Playwright 付属の Chromium を使う
        for channel in ("msedge", "chrome", None):
            try:
                kw = {"channel": channel} if channel else {}
                self._browser = await self._pw.chromium.launch(headless=self.headless, **kw)
                break
            except Exception:
                if channel is None:
                    raise
        self._ctx = await self._browser.new_context(locale="ja-JP", timezone_id="Asia/Tokyo",
                                                    viewport={"width": 1280, "height": 900})

    async def close(self):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    # ---- 1軒分 ----
    async def hotel(self, hid, checkin, nights=1):
        """朝食別料金のホテルは「素泊まり」「朝食のみ」をそれぞれ別ページで調べる
        （片方で絞り込むともう片方のボタンが消えるため）。"""
        h = HOTEL_BY_ID[hid]
        result = {"id": hid}
        if h["breakfast"] == "extra":
            jobs = {"noBf": "素泊まり", "withBf": "朝食のみ"}
        elif h["breakfast"] == "free":
            jobs = {"withBf": None}
        else:
            jobs = {"noBf": None}
        outs = await asyncio.gather(*(self._condition(h, checkin, nights, meal) for meal in jobs.values()))
        for key, out in zip(jobs, outs):
            result[key] = out
        errors = [o["error"] for o in outs if o and o.get("error")]
        if errors and len(errors) == len(outs):
            result["error"] = errors[0]
        result["googleUrl"] = next((o["googleUrl"] for o in outs if o and o.get("googleUrl")),
                                   search_url(h["query"], checkin, nights))
        return result

    async def _condition(self, h, checkin, nights, meal):
        async with self.sem:
            page = await self._ctx.new_page()
            try:
                # 1件あたり最長2分半（固まったページで全体が止まらないように）
                return await asyncio.wait_for(self._condition_body(page, h, checkin, nights, meal), 150)
            except Exception as e:  # 1件の失敗で全体を止めない
                return {"price": None, "error": f"{type(e).__name__}: {e}"[:200]}
            finally:
                await page.close()

    async def _condition_body(self, page, h, checkin, nights, meal):
        await page.goto(search_url(h["query"], checkin, nights), wait_until="domcontentloaded", timeout=45000)
        await self._open_prices_tab(page, h)
        smoke_ok = await self._toggle(page, "禁煙")
        if meal and not await self._toggle(page, meal):
            return {"price": None, "googleUrl": page.url, "nonSmokingFilter": smoke_ok}
        best = await self._best(page, h, meal) or {"price": None}
        best["nonSmokingFilter"] = smoke_ok
        best["googleUrl"] = page.url
        return best

    async def _open_prices_tab(self, page, h):
        tab = page.get_by_role("tab", name="料金")
        try:
            await tab.first.wait_for(state="visible", timeout=8000)
        except Exception:
            # 一覧表示になった場合は、名前が一致する候補をクリックして詳細を開く
            key = re.sub(r"\s.*$", "", h["query"])
            await page.locator(f"text={key} >> visible=true").first.click(timeout=8000)
            await tab.first.wait_for(state="visible", timeout=8000)
        await tab.first.click()
        await self._settle(page)

    async def _toggle(self, page, label):
        chip = page.locator(f'button[aria-label^="{label},"]:visible').first
        try:
            await chip.click(timeout=5000)
            # ボタンが「選択中」になるまで待つ
            await page.locator(f'button[aria-label^="{label},"][aria-label$="選択中"]:visible').first.wait_for(timeout=8000)
        except Exception:
            return False
        await self._settle(page)
        return True

    async def _settle(self, page):
        # 料金リストの再描画を待つ（通信が落ち着いてからさらに少し待つ）
        await page.wait_for_timeout(1000)
        try:
            await page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        await page.wait_for_timeout(1500)

    async def _read_offers(self, page):
        """料金一覧は予約サイトごとに遅れて表示されるため、内容が変わらなくなるまで読み直す。
        （3秒間変化なし、最大20秒）"""
        last, stable, offers = None, 0, []
        for _ in range(20):
            offers = await page.evaluate(OFFERS_JS)
            sig = sorted((o["provider"], o["price"]) for o in offers)
            stable = stable + 1 if sig == last and offers else 0
            if stable >= 3:
                break
            last = sig
            await page.wait_for_timeout(1000)
        return offers

    async def _best(self, page, h, meal=None):
        offers = await self._read_offers(page)
        # 食事ラベルの二重チェック（反対の条件が書かれた行は除外）
        if meal == "素泊まり":
            offers = [o for o in offers if "朝食" not in o["text"]]
        elif meal == "朝食のみ":
            offers = [o for o in offers if "素泊まり" not in o["text"]]
        if h.get("single_only"):
            offers = [o for o in offers if "カプセル" not in o["text"]]
            singles = [o for o in offers if "シングル" in o["text"]]
            if singles:
                offers = singles
        if not offers:
            return None
        best = min(offers, key=lambda o: o["price"])
        best["bookingUrl"] = await self._capture_link(page, best)
        best["meal"] = "朝食付き" if "朝食" in best["text"] else ("素泊まり" if "素泊まり" in best["text"] else "")
        return {k: best[k] for k in ("provider", "price", "text", "meal", "bookingUrl")}

    async def _capture_link(self, page, offer):
        """料金ボタンを押して開いたタブのURL（予約サイト）を取得してすぐ閉じる。"""
        # 画面が再描画されていることがあるので、押す直前に同じ行（同じ予約サイト・料金・内容）を探し直す
        now = await page.evaluate(OFFERS_JS)
        same = [o for o in now if (o["provider"], o["price"], o["text"]) == (offer["provider"], offer["price"], offer["text"])]
        if not same:
            return None
        btn = page.locator(f'button[data-offer-idx="{same[0]["idx"]}"]')
        try:
            async with page.expect_popup(timeout=8000) as pinfo:
                await btn.click()
            popup = await pinfo.value
            dest = popup.url
            for _ in range(40):  # Google のリダイレクトを抜けるまで待つ
                if popup.url and "google." not in popup.url and popup.url != "about:blank":
                    dest = popup.url
                    break
                if popup.url != "about:blank":
                    dest = popup.url
                await asyncio.sleep(0.25)
            await popup.close()
            # 広告経由のURLは、実際の予約サイトURL（adurl）だけを取り出す
            q = urllib.parse.parse_qs(urllib.parse.urlparse(dest).query)
            if "adurl" in q:
                return q["adurl"][0]
            return dest
        except Exception:
            return None


# ---- 単体テスト用:  python scraper.py 2027-01-13 ----
async def _main(argv):
    ci = datetime.date.fromisoformat(argv[1]) if len(argv) > 1 else datetime.date.today() + datetime.timedelta(days=7)
    ids = argv[2].split(",") if len(argv) > 2 else [h["id"] for h in HOTELS]
    s = Scraper()
    await s.start()
    try:
        res = await asyncio.gather(*(s.hotel(i, ci) for i in ids))
        import json
        print(json.dumps(res, ensure_ascii=False, indent=1))
    finally:
        await s.close()


if __name__ == "__main__":
    import sys
    asyncio.run(_main(sys.argv))
