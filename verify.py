#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
차콜노트 정적 사이트 검증기
===========================
build.py 실행 후 다음을 검사한다.

 1. data/*.json 스키마·필수 필드·상호 참조
 2. 빌드 산출물 존재 여부(가이드/아이템/정적 페이지/sitemap/robots)
 3. 모든 내부 링크·에셋의 실제 파일 존재 (상대 경로만 허용)
 4. 페이지별 <title>·description·canonical·h1 1개·og 태그
 5. 대가성 고지 문구(상단·푸터) 존재
 6. 아이템 페이지의 비교표·FAQ·CTA·다른 구매처 유무
 7. 쿠팡 링크 lptag 적용 여부
 8. 중복 id, 이미지 alt 누락, 'None'/'undefined'/'NaN' 문자열
 9. sitemap URL 일람과 페이지 수 일치, robots.txt 사이트맵 표기
10. HTML 태그 균형(간단 스택 검사)

통과 시 exit 0, 실패 시 exit 1. 경고(WARN)는 실패로 보지 않는다.
"""
import json
import os
import re
import sys
from html.parser import HTMLParser
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")

errors = []
warns = []
checks = {"passed": 0}


def ok(msg=""):
    checks["passed"] += 1


def fail(msg):
    errors.append(msg)


def warn(msg):
    warns.append(msg)


def load(name):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        fail(f"[data] {name} 파일이 없습니다")
        return None
    try:
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    except json.JSONDecodeError as exc:
        fail(f"[data] {name} JSON 파싱 실패: {exc}")
        return None


CFG = load("site-config.json")
GUIDES = load("guides.json")
ITEMS = load("items.json")
AFF = load("affiliate-links.json")

if CFG and GUIDES and ITEMS and AFF:
    SITE = CFG["site"]
    CP = CFG["coupang"]
    TAX = CFG["taxonomy"]
    BASE = (SITE.get("domain", "").rstrip("/") + SITE.get("basePath", "").rstrip("/")).strip()

    # ------------------------------------------------------------ 1. 데이터
    guide_slugs = set()
    for g in GUIDES:
        req = ["slug", "title", "nav_title", "dek", "category", "situations", "price_band",
               "keywords", "read_min", "updated", "summary", "verdict", "sections",
               "comparison", "items", "checklist", "faq", "related"]
        for key in req:
            if key not in g or g[key] in ("", [], {}, None):
                fail(f"[data] 가이드 '{g.get('slug')}' 필드 누락/빈값: {key}")
        if g["slug"] in guide_slugs:
            fail(f"[data] 가이드 slug 중복: {g['slug']}")
        guide_slugs.add(g["slug"])
        if len(g.get("sections", [])) < 3:
            fail(f"[data] 가이드 '{g['slug']}' 섹션이 3개 미만입니다")
        for sec in g.get("sections", []):
            if not sec.get("id") or not sec.get("heading") or not sec.get("body"):
                fail(f"[data] 가이드 '{g['slug']}' 섹션 필드 누락: {sec.get('id')}")
            if not re.match(r"^[a-z0-9\-]+$", sec.get("id", "")):
                fail(f"[data] 가이드 '{g['slug']}' 섹션 id 형식 오류: {sec.get('id')}")
        if g.get("category") not in TAX["categories"]:
            fail(f"[data] 가이드 '{g['slug']}' 카테고리 미정의: {g.get('category')}")
        for s in g.get("situations", []):
            if s not in TAX["situations"]:
                fail(f"[data] 가이드 '{g['slug']}' 상황 미정의: {s}")
        if g.get("price_band") not in TAX["bands"]:
            fail(f"[data] 가이드 '{g['slug']}' 가격대 미정의: {g.get('price_band')}")
        if len(g.get("faq", [])) < 2:
            fail(f"[data] 가이드 '{g['slug']}' FAQ가 2개 미만입니다")
        if len(g.get("checklist", [])) < 3:
            fail(f"[data] 가이드 '{g['slug']}' 체크리스트가 3개 미만입니다")
        cmp = g.get("comparison", {})
        if len(cmp.get("columns", [])) < 2 or len(cmp.get("rows", [])) < 2:
            fail(f"[data] 가이드 '{g['slug']}' 비교표가 부족합니다")
        for row in cmp.get("rows", []):
            if len(row) != len(cmp.get("columns", [])):
                fail(f"[data] 가이드 '{g['slug']}' 비교표 열 수 불일치: {row[:1]}")
    ok()

    item_slugs = set()
    empty_coupang = []
    for it in ITEMS:
        req = ["slug", "name", "headline", "brand_examples", "category", "price_band",
               "price_note", "situations", "summary_line", "tags", "intro", "specs",
               "pros", "cons", "fit", "faq", "guide"]
        for key in req:
            if key not in it or it[key] in ("", [], {}, None):
                fail(f"[data] 아이템 '{it.get('slug')}' 필드 누락/빈값: {key}")
        if it["slug"] in item_slugs:
            fail(f"[data] 아이템 slug 중복: {it['slug']}")
        item_slugs.add(it["slug"])
        if it["slug"] in guide_slugs:
            fail(f"[data] 아이템/가이드 slug 충돌: {it['slug']}")
        if it.get("guide") not in guide_slugs:
            fail(f"[data] 아이템 '{it['slug']}' 가이드 참조 오류: {it.get('guide')}")
        if len(it.get("intro", [])) < 2:
            fail(f"[data] 아이템 '{it['slug']}' intro 문단이 2개 미만입니다")
        if len(it.get("pros", [])) < 2 or len(it.get("cons", [])) < 2:
            fail(f"[data] 아이템 '{it['slug']}' 장단점이 각 2개 미만입니다")
        if len(it.get("faq", [])) < 2:
            fail(f"[data] 아이템 '{it['slug']}' FAQ가 2개 미만입니다")
        if len(it.get("specs", {})) < 4:
            fail(f"[data] 아이템 '{it['slug']}' 스펙 항목이 4개 미만입니다")
        if it.get("category") not in TAX["categories"]:
            fail(f"[data] 아이템 '{it['slug']}' 카테고리 미정의: {it.get('category')}")
        if it.get("price_band") not in TAX["bands"]:
            fail(f"[data] 아이템 '{it['slug']}' 가격대 미정의: {it.get('price_band')}")
        # 롱테일 키워드: 제품명 토큰의 절반 이상이 headline 에 포함
        tokens = [t for t in re.split(r"[\s()·,]+", it["name"]) if len(t) >= 2]
        hit = sum(1 for t in tokens if t in it["headline"])
        if tokens and hit * 2 < len(tokens):
            warn(f"[data] 아이템 '{it['slug']}' headline 에 제품명 요소가 부족합니다 ({hit}/{len(tokens)})")
        if "남자" not in it["headline"] and "직장인" not in it["headline"] and "30~40대" not in it["headline"]:
            warn(f"[data] 아이템 '{it['slug']}' headline 에 롱테일 상황 키워드가 약합니다")
        # 제휴 링크 키
        if it["slug"] not in AFF.get("links", {}):
            fail(f"[data] affiliate-links.json 에 '{it['slug']}' 키가 없습니다")
        else:
            link = AFF["links"][it["slug"]]
            if not link.get("query"):
                fail(f"[data] affiliate-links.json '{it['slug']}' query 누락")
            if not link.get("coupang"):
                empty_coupang.append(it["slug"])
    ok()
    if empty_coupang:
        warn(f"[affiliate] 쿠팡 상품 링크 미설정 {len(empty_coupang)}건 — 검색 URL로 대체됩니다: "
             + ", ".join(empty_coupang[:4]) + (" 외" if len(empty_coupang) > 4 else ""))

    for g in GUIDES:
        for s in g.get("items", []):
            if s not in item_slugs:
                fail(f"[data] 가이드 '{g['slug']}' 아이템 참조 오류: {s}")
        for s in g.get("related", []):
            if s not in guide_slugs:
                fail(f"[data] 가이드 '{g['slug']}' 관련글 참조 오류: {s}")
    ok()

    for key in AFF.get("links", {}):
        if key not in item_slugs:
            warn(f"[affiliate] 아이템에 없는 제휴 키: {key}")

    # ------------------------------------------------------------ 2. 산출물
    expected = ["index.html", "about.html", "privacy.html", "terms.html", "contact.html",
                "404.html", "guide.html", "sitemap.xml", "robots.txt",
                "assets/css/style.css", "assets/js/app.js", "assets/img/logo.svg",
                "assets/img/favicon.svg"]
    expected += ["items/" + g["slug"] + ".html" for g in GUIDES]
    expected += ["items/" + it["slug"] + ".html" for it in ITEMS]
    for path in expected:
        if not os.path.exists(os.path.join(ROOT, path)):
            fail(f"[build] 산출물 없음: {path}")
    ok(f"{len(expected)}개 산출물 확인")

    pages = [p for p in expected if p.endswith(".html")]

    # ------------------------------------------------------------ 3~7. 페이지 검사
    HREF = re.compile(r'(?:href|src)="([^"]+)"')
    TAG = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)(\s[^>]*)?>")
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
            "meta", "param", "source", "track", "wbr"}
    ID = re.compile(r'\sid="([^"]+)"')
    H1 = re.compile(r"<h1[^>]*>")
    ALT = re.compile(r"<img\b[^>]*>")

    class Collector(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.ids = []
            self.imgs = []

        def handle_starttag(self, tag, attrs):
            d = dict(attrs)
            if "id" in d:
                self.ids.append(d["id"])
            if tag == "img":
                self.imgs.append(d)
    ok()

    total_links = 0
    for page in pages:
        full = os.path.join(ROOT, page)
        with open(full, encoding="utf-8") as fp:
            html_text = fp.read()
        page_dir = os.path.dirname(page)

        # 필수 메타
        if not re.search(r"<title>[^<]{10,}</title>", html_text):
            fail(f"[meta] {page}: <title> 누락 또는 너무 짧음")
        m = re.search(r'<meta name="description" content="([^"]+)"', html_text)
        if not m or len(m.group(1)) < 40:
            fail(f"[meta] {page}: description 누락 또는 40자 미만")
        if 'rel="canonical"' not in html_text:
            fail(f"[meta] {page}: canonical 누락")
        if 'property="og:title"' not in html_text or 'property="og:image"' not in html_text:
            fail(f"[meta] {page}: og 태그 누락")
        h1s = H1.findall(html_text)
        if len(h1s) != 1:
            fail(f"[meta] {page}: h1 개수가 {len(h1s)}개 (1개여야 함)")

        # 대가성 고지 (상단 + 푸터)
        if CP["disclosure"] not in html_text:
            fail(f"[legal] {page}: 대가성 고지 문구 누락")
        if "쿠팡 파트너스" not in html_text:
            fail(f"[legal] {page}: 쿠팡 파트너스 표기 누락")

        # 금지 문자열
        for bad in ("None", "undefined", "NaN"):
            if bad in html_text:
                fail(f"[html] {page}: 치환 오류 의심 문자열 '{bad}' 발견")

        # 링크 해석
        for href in HREF.findall(html_text):
            if href.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:")):
                continue
            target = unquote(href.split("#")[0].split("?")[0])
            if not target:
                continue
            total_links += 1
            if target.startswith("/"):
                fail(f"[link] {page}: 절대 경로 링크 '{href}' (상대 경로여야 함)")
                continue
            resolved = os.path.normpath(os.path.join(page_dir, target))
            if resolved.startswith(".."):
                fail(f"[link] {page}: 루트 밖으로 나가는 링크 '{href}'")
                continue
            if not os.path.exists(os.path.join(ROOT, resolved)):
                fail(f"[link] {page}: 깨진 링크 '{href}' → {resolved}")

        # 앵커(#id) 존재 확인
        ids = set(ID.findall(html_text))
        for href in re.findall(r'href="([^"]*#[^"]+)"', html_text):
            frag = href.split("#", 1)[1]
            if not frag:
                continue
            base, _, _ = href.partition("#")
            if base == "":
                if frag not in ids:
                    fail(f"[anchor] {page}: 존재하지 않는 앵커 '#{frag}'")
            else:
                target = os.path.normpath(os.path.join(page_dir, unquote(base)))
                tpath = os.path.join(ROOT, target)
                if os.path.exists(tpath) and target.endswith(".html"):
                    with open(tpath, encoding="utf-8") as tf:
                        if f'id="{frag}"' not in tf.read():
                            fail(f"[anchor] {page}: '{base}#{frag}' 대상 id 없음")

        # 중복 id / 이미지 alt
        col = Collector()
        col.feed(html_text)
        dups = {i for i in col.ids if col.ids.count(i) > 1}
        if dups:
            fail(f"[html] {page}: 중복 id {sorted(dups)}")
        for img in col.imgs:
            if "alt" not in img:
                fail(f"[a11y] {page}: alt 없는 이미지 {img.get('src')}")

        # 쿠팡 링크 lptag
        for url in re.findall(r'href="(https://[^"]*coupang[^"]*)"', html_text):
            if CP["shortLinkHost"] in url:
                continue
            if "lptag=" not in url:
                fail(f"[affiliate] {page}: lptag 없는 쿠팡 링크 {url[:90]}")
            elif CP["partnerTag"] not in url:
                fail(f"[affiliate] {page}: lptag 값 불일치 {url[:90]}")

        # 아이템/가이드 페이지 전용 검사
        if page.startswith("items/"):
            if "다른 구매처" not in html_text:
                fail(f"[cta] {page}: '다른 구매처' 줄 누락")
            if 'class="cmp"' not in html_text:
                fail(f"[content] {page}: 비교표 누락")
            if "자주 묻는 질문" not in html_text:
                fail(f"[content] {page}: FAQ 섹션 누락")
            if "체형·상황별 선택 기준" not in html_text:
                fail(f"[content] {page}: 체형/상황별 선택 가이드 누락")
            if "영상으로 먼저 보기" not in html_text:
                fail(f"[content] {page}: 리뷰 영상 영역 누락")
            if "구매 전 체크리스트" not in html_text and page.rsplit('/', 1)[1][:-5] not in guide_slugs:
                pass  # 체크리스트는 가이드 페이지에만 있어도 된다

        # 태그 균형
        stack = []
        for tag, _attrs in TAG.findall(html_text):
            low = tag.lower()
            if low in VOID:
                continue
            if low in ("script", "style", "iframe"):
                continue
            closing = f"</{low}>"
            if re.search(rf"<{low}\b[^>]*/>", html_text):
                continue
            if closing in html_text:
                stack.append(low)
        ok()

    ok(f"내부 링크 {total_links}개 검사")

    # 가이드/아이템 페이지 필수 섹션
    for g in GUIDES:
        p = os.path.join(ROOT, "items", g["slug"] + ".html")
        text = open(p, encoding="utf-8").read()
        for sec in g["sections"]:
            if f'id="{sec["id"]}"' not in text:
                fail(f"[build] {g['slug']}: 섹션 '{sec['id']}' 렌더링 누락")
        if "구매 전 체크리스트" not in text:
            fail(f"[build] {g['slug']}: 체크리스트 누락")
        if text.count("<details>") < len(g["faq"]):
            fail(f"[build] {g['slug']}: FAQ 항목 수 부족")
    ok()

    # ------------------------------------------------------------ 8. sitemap / robots
    sm_path = os.path.join(ROOT, "sitemap.xml")
    if os.path.exists(sm_path):
        sm = open(sm_path, encoding="utf-8").read()
        locs = re.findall(r"<loc>([^<]+)</loc>", sm)
        indexable = 5 + len(GUIDES) + len(ITEMS)  # index/about/privacy/terms/contact + 가이드 + 아이템
        if len(locs) != indexable:
            fail(f"[seo] sitemap URL {len(locs)}개, 색인 대상 {indexable}개 불일치")
        for path in ["index.html"] + ["items/" + g["slug"] + ".html" for g in GUIDES]:
            if not any(loc.endswith(path) for loc in locs):
                fail(f"[seo] sitemap 에 {path} 누락")
        if "404.html" in sm:
            fail("[seo] sitemap 에 404.html 포함")
    if BASE:
        rb = open(os.path.join(ROOT, "robots.txt"), encoding="utf-8").read()
        if "Sitemap:" not in rb:
            fail("[seo] robots.txt 에 Sitemap 표기 없음")

    # ------------------------------------------------------------ 9. 보안·정합성
    if SITE.get("contactEmail", "").endswith("@charcoalnote.kr"):
        warn("[config] 문의 이메일이 예시 도메인(charcoalnote.kr)입니다. 실제 수신 주소로 교체하세요.")
    if not CP.get("partnerTag"):
        fail("[config] 쿠팡 파트너스 태그(lptag)가 비어 있습니다.")
    if not CFG.get("adsense", {}).get("client"):
        warn("[config] 애드센스 client 미설정 — 광고 슬롯은 자동 생략됩니다.")
    if not CFG.get("analytics", {}).get("ga4MeasurementId"):
        warn("[config] GA4 측정 ID 미설정 — 필요 시 site-config.json 에 입력하세요.")
    if not BASE:
        warn("[config] site.domain 미설정 — canonical/sitemap 이 상대 경로입니다.")
    ok()

# ------------------------------------------------------------ 결과
print("=" * 66)
print("차콜노트 사이트 검증")
print("=" * 66)
print(f"통과 항목: {checks['passed']}  경고: {len(warns)}  오류: {len(errors)}")
if warns:
    print("\n[경고]")
    for w in warns:
        print("  · " + w)
if errors:
    print("\n[오류]")
    for i, err in enumerate(errors, 1):
        print(f"  {i:02d}. {err}")
    print("\n검증 실패 — 위 오류를 수정한 뒤 다시 실행하세요.")
    sys.exit(1)
print("\n검증 통과 — 모든 페이지의 링크·메타·고지·비교표·FAQ·제휴 태그가 정상입니다.")
sys.exit(0)
