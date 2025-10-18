# main.py  (verbose-capable)
import asyncio, yaml, re, time, os, argparse
from typing import Dict, Any, List
from sources.rss import RSSClient, fingerprint
from storage import Storage
from notify_mac import notify
from filters.keywords import any_match

# --------- Ticker 提取 ---------
TICKER_RE = re.compile(
    r"(?<![A-Z0-9])\$?([A-Z]{1,5}(?:\.[A-Z])?)(?:\s*[/\-][A-Z]{1,3})?(?![A-Z0-9])"
)
COMMON_WORDS = {"THE","AND","NEW","FOR","WITH","FROM","THIS","WALL","STREET","USA","FDA"}

def extract_symbols(text: str) -> List[str]:
    symbols = set()
    for m in TICKER_RE.finditer(text or ""):
        t = m.group(1).upper()
        if t in COMMON_WORDS or len(t) <= 1:
            continue
        symbols.add(t)
    return sorted(symbols)

# --------- 配置 ---------
def load_config(path: str) -> Dict[str, Any]:
    with open(path, "r") as f:
        return yaml.safe_load(f)

# --------- 单源轮询 ---------
async def poll_once(name: str, url: str, cfg: Dict[str, Any], store: Storage, verbose: bool=False):
    async with RSSClient() as client:
        entries = await client.fetch(url)

    if verbose:
        print(f"[{time.strftime('%H:%M:%S')}] [{name}] fetched {len(entries)} entries")

    for e in entries:
        title = e["title"]
        summary = e["summary"]
        link = e["link"]
        published_at = e["published_at"]
        text = f"{title} {summary}"

        symbols = list(set(extract_symbols(text)))
        fp = fingerprint(name, title, link)
        if store.seen(fp):
            continue

        # 关键词过滤
        pos = any_match(cfg.get("positive_keywords", []), text)
        neg_risk = any_match(cfg.get("risk_negative_keywords", []), text)
        neg_noise = any_match(cfg.get("negative_keywords", []), text)

        wl = set(cfg.get("symbols_watchlist", []) or [])
        on_watch = bool(wl & set(symbols))

        should_notify = (pos or neg_risk or on_watch)
        if neg_noise and not (pos or neg_risk or on_watch):
            should_notify = False

        # 入库（去重）
        store.add(
            fp, name, title, link, published_at,
            ",".join(symbols),
            "pos" if pos else "neg_risk" if neg_risk else "neutral"
        )

        if should_notify:
            if verbose:
                tag = "POS" if pos else "RISK" if neg_risk else "WATCH"
                print(f"[{time.strftime('%H:%M:%S')}] [notify:{tag}] {name} :: {title[:100]}")
            subtitle = f"{name} • {' '.join(symbols) if symbols else 'No ticker detected'}"
            notify(title=title[:80], subtitle=subtitle[:80], message=summary[:180], url=link)

# --------- 调度器 ---------
async def scheduler(cfg_path: str, verbose: bool=False):
    cfg = load_config(cfg_path)
    store = Storage(cfg["storage"]["path"])
    keep_secs = int(cfg["storage"].get("keep_days", 14)) * 86400

    feeds = cfg["rss_feeds"]
    interval_default = int(cfg.get("poll_interval_default", 10))
    interval_by_source = cfg.get("poll_interval_by_source", {})
    last_run = {name: 0 for name in feeds}

    if verbose:
        print("[runner] started; press Ctrl+C to exit")
        for n, meta in feeds.items():
            u = (meta or {}).get("url","")
            if u:
                print(f"[runner] watching: {n} -> {u}")

    while True:
        now = time.time()
        tasks = []
        for name, meta in feeds.items():
            url = (meta or {}).get("url", "")
            if not url:
                continue
            interval = int(interval_by_source.get(name, interval_default))
            if now - last_run[name] >= interval:
                tasks.append(poll_once(name, url, cfg, store, verbose=verbose))
                last_run[name] = now
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        store.purge_old(keep_secs)
        await asyncio.sleep(1)

# --------- 入口 ---------
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.environ.get("USNEWS_CONFIG","config.yaml"))
    ap.add_argument("--verbose", action="store_true", help="print fetch/notify logs")
    args = ap.parse_args()
    try:
        asyncio.run(scheduler(args.config, verbose=args.verbose))
    except KeyboardInterrupt:
        print("\n[runner] exiting...")
