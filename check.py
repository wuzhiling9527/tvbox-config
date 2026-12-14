#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TVBox 接口巡检脚本
逐个检测 config.json 里的点播站点和直播源，把失效的剔除后写回。
仅用标准库，无需 pip 安装任何依赖。

用法:
    python check.py            # 检测并就地更新 config.json
    python check.py --dry-run  # 只报告，不改文件
"""

import argparse
import concurrent.futures
import gzip
import io
import json
import ssl
import sys
import time
import urllib.parse
import urllib.request

TIMEOUT = 10
UA = "Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36"

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def fetch(url, timeout=TIMEOUT, retries=1):
    """返回 (状态码, 正文bytes)；异常返回 (None, 错误信息)。"""
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as resp:
                raw = resp.read(2 * 1024 * 1024)
                if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return resp.status, raw
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < retries:
                time.sleep(1.5)
    return None, str(last)


def count_vod_items(raw):
    """点播接口返回 XML 或 JSON，尽量数出条目数。"""
    try:
        text = raw.decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return 0
    head = text.lstrip()[:200]
    if head.startswith("{"):
        try:
            data = json.loads(text)
        except Exception:  # noqa: BLE001
            return 0
        items = data.get("list") or data.get("data") or []
        return len(items) if isinstance(items, list) else 0
    # XML 兜底：数 <vod> 或 <video> 标签
    low = text.lower()
    return min(low.count("<vod>"), low.count("<video>")) or low.count("<video>")


def check_site(site):
    """点播站点：type=1 走苹果CMS接口探测。返回 (是否保留, 说明)。"""
    api = (site.get("api") or "").strip()
    if not api:
        return False, "无 api 字段"
    if "example.com" in api:
        return True, "占位站点，跳过检测"

    stype = site.get("type", 1)
    if stype != 1:
        # type 0/3 是直链或爬虫，无法用统一方式探测，默认保留
        return True, f"type={stype} 不做接口探测"

    sep = "&" if "?" in api else "?"
    probe = f"{api}{sep}ac=videolist&pg=1"
    code, raw = fetch(probe)
    if code is None:
        return False, f"请求失败: {raw[:80]}"
    if code != 200:
        return False, f"HTTP {code}"
    n = count_vod_items(raw)
    if n <= 0:
        return False, "接口可访问但无数据（可能已失效）"
    return True, f"正常，首页 {n} 条"


def check_live(item):
    """直播源：能拿到 m3u/txt 且含有频道行即视为可用。"""
    url = (item.get("url") or "").strip()
    if not url:
        return False, "无 url"
    code, raw = fetch(url)
    if code is None:
        return False, f"请求失败: {raw[:80]}"
    if code != 200:
        return False, f"HTTP {code}"
    text = raw.decode("utf-8", "ignore")
    channels = text.count("#EXTINF")
    if channels < 3 and "#EXTM3U" not in text:
        return False, f"内容异常（频道 {channels} 个）"
    return True, f"正常，约 {channels} 个频道"


def report(title, results):
    print(f"\n== {title} ==")
    for name, ok, msg in results:
        print(f"[{'OK ' if ok else 'DEL'}] {name}  {msg}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只报告，不写回文件")
    parser.add_argument("--file", default="config.json")
    args = parser.parse_args()

    with open(args.file, encoding="utf-8") as fp:
        cfg = json.load(fp)

    sites = cfg.get("sites") or []
    lives = cfg.get("lives") or []

    site_results, live_results = [], []
    keep_sites, keep_lives = [], []

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(check_site, s): s for s in sites}
        for fut in concurrent.futures.as_completed(futures):
            site = futures[fut]
            try:
                ok, msg = fut.result()
            except Exception as exc:  # noqa: BLE001
                ok, msg = False, f"检测异常: {exc}"
            site_results.append((site.get("name", "?"), ok, msg))
            if ok:
                keep_sites.append(site)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(check_live, l): l for l in lives}
        for fut in concurrent.futures.as_completed(futures):
            item = futures[fut]
            try:
                ok, msg = fut.result()
            except Exception as exc:  # noqa: BLE001
                ok, msg = False, f"检测异常: {exc}"
            live_results.append((item.get("name", "?"), ok, msg))
            if ok:
                keep_lives.append(item)

    report("点播站点", site_results)
    report("直播源", live_results)

    removed = len(sites) - len(keep_sites)
    print(f"\n合计: 站点 {len(keep_sites)}/{len(sites)} 存活，直播 {len(keep_lives)}/{len(lives)} 可用，剔除 {removed} 个站点")

    if args.dry_run:
        print("dry-run: 未修改文件")
        return 0

    if not keep_sites and sites:
        print("警告: 所有站点都失效，保留原文件不动，请手动补充新站点")
        return 1

    cfg["sites"] = keep_sites
    cfg["lives"] = keep_lives
    with open(args.file, "w", encoding="utf-8") as fp:
        json.dump(cfg, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    print(f"已写回 {args.file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
