#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
차콜노트 IndexNow 즉시 색인 전송
================================
sitemap.xml의 URL을 모아 IndexNow(네이버·빙·얀덱스 등 공동 API)로 한 번에 알린다.

준비물
  - data/site-config.json 의 indexnowKey (32자리 hex) — build.py가 루트에 {key}.txt를 함께 만든다.
  - 사이트가 실제로 배포되어 있어야 한다(핑 대상 URL이 200으로 열려야 함).

사용법
  python3 tools/ping_indexnow.py                 # sitemap.xml 전체 URL 전송
  python3 tools/ping_indexnow.py --dry-run       # 전송 없이 확인만
  python3 tools/ping_indexnow.py --url https://.../items/foo.html   # 특정 URL만
  python3 tools/ping_indexnow.py --endpoint https://searchadvisor.naver.com/indexnow

주의
  - 키 파일({key}.txt)이 배포 도메인 루트에 있어야 검증된다.
  - 같은 URL을 하루에 여러 번 보내면 429가 날 수 있으니 배포 직후 1회만 실행한다.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ENDPOINTS = [
    "https://api.indexnow.org/indexnow",
]


def load_config():
    with open(os.path.join(DATA, "site-config.json"), encoding="utf-8") as fp:
        return json.load(fp)


def base_url(cfg):
    site = cfg.get("site", {})
    return (site.get("domain", "").rstrip("/") + site.get("basePath", "").rstrip("/")).strip()


def sitemap_urls():
    path = os.path.join(ROOT, "sitemap.xml")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fp:
        xml = fp.read()
    return re.findall(r"<loc>([^<]+)</loc>", xml)


def ping(endpoint, host, key, key_location, urls, dry_run=False):
    payload = {
        "host": host,
        "key": key,
        "keyLocation": key_location,
        "urlList": urls,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "charcoal-note-indexnow/1.0",
        },
    )
    if dry_run:
        print(f"[dry-run] POST {endpoint} ({len(urls)} URLs)")
        print(json.dumps(payload, ensure_ascii=False, indent=1)[:1200])
        return 0
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            print(f"OK {res.status} {endpoint} — {len(urls)}개 URL 전송")
            return 0
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        print(f"FAIL {exc.code} {endpoint} — {detail}")
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL {endpoint} — {exc}")
        return 1


def main():
    ap = argparse.ArgumentParser(description="차콜노트 IndexNow 핑")
    ap.add_argument("--url", action="append", default=[], help="특정 URL만 전송(여러 번 사용 가능)")
    ap.add_argument("--endpoint", action="append", default=[], help="IndexNow 엔드포인트 지정")
    ap.add_argument("--dry-run", action="store_true", help="전송 없이 페이로드만 확인")
    ap.add_argument("--limit", type=int, default=10000, help="한 번에 보낼 최대 URL 수")
    args = ap.parse_args()

    cfg = load_config()
    key = (cfg.get("indexnowKey") or "").strip()
    base = base_url(cfg)
    if not key:
        print("data/site-config.json 에 indexnowKey 가 없습니다. build.py를 먼저 실행하세요.")
        return 2
    if not base:
        print("site.domain / site.basePath 가 비어 있어 절대 URL을 만들 수 없습니다.")
        return 2
    host = re.sub(r"^https?://", "", base).split("/")[0]
    key_location = f"{base}/{key}.txt"

    urls = args.url or sitemap_urls()
    urls = [u for u in urls if u.startswith("http")]
    urls = list(dict.fromkeys(urls))[: args.limit]
    if not urls:
        print("전송할 URL이 없습니다. build.py로 sitemap.xml을 먼저 생성하세요.")
        return 2

    print(f"host={host} · keyLocation={key_location} · URL {len(urls)}개")
    endpoints = args.endpoint or ENDPOINTS
    failed = 0
    for endpoint in endpoints:
        failed += ping(endpoint, host, key, key_location, urls, args.dry_run)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
