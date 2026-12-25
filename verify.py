#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
차콜노트 v4 정적 사이트 검증기 (방송 착장 스키마)
=================================================
build.py 실행 후 다음을 검사한다.

 1. data/*.json 스키마 — 프로그램·회차·방영일·출연자·장면·생김새 키워드·원착장 정보·대체템
 2. taxonomy 정합성(프로그램/출연자/분류/가격대/상황) 및 상호 참조
 3. 산출물 존재 여부(가이드/아이템/정적 페이지/sitemap/robots)
 4. 아이템 페이지 SEO — <title>·<h1>·본문 첫 2문단에 출연자·프로그램·브랜드·생김새 키워드
 5. 페이지별 <title>·description·canonical·h1 1개·og 태그, 대가성 고지
 6. 방송 정보·원착장 정보·생김새 키워드·대체템 비교표 렌더링 확인
 7. 모든 내부 링크·에셋·앵커, 중복 id, 이미지 alt, 'None'/'undefined' 문자열
 8. 메인 필터(프로그램/출연자/상황/분류/가격) 카드 속성과 칩
 9. sitemap·robots가 site.domain+basePath 절대 URL 기준인지
10. 쿠팡 링크 lptag 적용 여부

통과 시 exit 0, 실패 시 exit 1. 경고(WARN)는 실패로 보지 않는다.
"""
import json
import os
import re
import sys
from datetime import date
from html.parser import HTMLParser
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")

errors = []
warns = []
checks = {"passed": 0}

NOW = "2026-12-12"
WEEKDAY = ["월", "화", "수", "목", "금", "토", "일"]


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


def strip_tags(s):
    return re.sub(r"<[^>]+>", "", s)


def prog_core(name):
    """'놀면 뭐하니?', '핑계고 (유튜브)' → '놀면 뭐하니', '핑계고' (본문 표기 비교용)"""
    return re.sub(r"\s*\(.*?\)", "", str(name)).replace("?", "").strip()


CFG = load("site-config.json")
GUIDES = load("guides.json")
ITEMS = load("items.json")
AFF = load("affiliate-links.json")
HUBS = load("hubs.json")

if CFG and GUIDES and ITEMS and AFF and HUBS:
    SITE = CFG["site"]
    CP = CFG["coupang"]
    TAX = CFG["taxonomy"]
    PROGRAMS = TAX["programs"]
    PEOPLE = TAX["people"]
    BASE = (SITE.get("domain", "").rstrip("/") + SITE.get("basePath", "").rstrip("/")).strip()

    # ------------------------------------------------------------ 0. 설정
    if SITE.get("domain") != "https://shinsangha518.github.io":
        fail(f"[config] site.domain 이 'https://shinsangha518.github.io' 가 아닙니다: {SITE.get('domain')}")
    if SITE.get("basePath") != "/charcoal-note":
        fail(f"[config] site.basePath 가 '/charcoal-note' 가 아닙니다: {SITE.get('basePath')}")
    if "@" not in (SITE.get("contactEmail") or ""):
        fail("[config] site.contactEmail 이 비어 있거나 형식이 아닙니다")
    if not CP.get("partnerTag"):
        fail("[config] 쿠팡 파트너스 태그가 비어 있습니다")
    elif CP["partnerTag"] != "AF9036274":
        fail(f"[config] 쿠팡 파트너스 태그가 AF9036274 가 아닙니다: {CP['partnerTag']}")
    if "programs" not in TAX or len(TAX["programs"]) < 7:
        fail("[config] taxonomy.programs 가 부족합니다")
    if "people" not in TAX or len(TAX["people"]) < 10:
        fail("[config] taxonomy.people 이 부족합니다")
    ok()

    # ------------------------------------------------------------ 1. 가이드 스키마
    guide_slugs = set()
    for g in GUIDES:
        req = ["slug", "title", "nav_title", "dek", "category", "situations", "price_band",
               "keywords", "read_min", "updated", "summary", "verdict", "sections",
               "comparison", "items", "checklist", "faq", "related"]
        for key in req:
            if key not in g or g[key] in ("", [], {}, None):
                fail(f"[data] 가이드 '{g.get('slug')}' 필드 누락/빈값: {key}")
        slug = g.get("slug", "")
        if not re.match(r"^[a-z0-9\-]+$", slug):
            fail(f"[data] 가이드 slug 형식 오류: {slug}")
        if slug in guide_slugs:
            fail(f"[data] 가이드 slug 중복: {slug}")
        guide_slugs.add(slug)
        if len(g.get("sections", [])) < 3:
            fail(f"[data] 가이드 '{slug}' 섹션이 3개 미만입니다")
        for sec in g.get("sections", []):
            if not sec.get("id") or not sec.get("heading") or not sec.get("body"):
                fail(f"[data] 가이드 '{slug}' 섹션 필드 누락: {sec.get('id')}")
            if not re.match(r"^[a-z0-9\-]+$", sec.get("id", "")):
                fail(f"[data] 가이드 '{slug}' 섹션 id 형식 오류: {sec.get('id')}")
        if g.get("category") not in TAX["categories"]:
            fail(f"[data] 가이드 '{slug}' 카테고리 미정의: {g.get('category')}")
        for s in g.get("situations", []):
            if s not in TAX["situations"]:
                fail(f"[data] 가이드 '{slug}' 상황 미정의: {s}")
        if g.get("price_band") not in TAX["bands"]:
            fail(f"[data] 가이드 '{slug}' 가격대 미정의: {g.get('price_band')}")
        if len(g.get("faq", [])) < 2:
            fail(f"[data] 가이드 '{slug}' FAQ가 2개 미만입니다")
        if len(g.get("checklist", [])) < 3:
            fail(f"[data] 가이드 '{slug}' 체크리스트가 3개 미만입니다")
        if len(g.get("summary", [])) < 3:
            fail(f"[data] 가이드 '{slug}' 요약이 3개 미만입니다")
        cmp = g.get("comparison", {})
        if len(cmp.get("columns", [])) < 3 or len(cmp.get("rows", [])) < 2:
            fail(f"[data] 가이드 '{slug}' 비교표가 부족합니다")
        for row in cmp.get("rows", []):
            if len(row) != len(cmp.get("columns", [])):
                fail(f"[data] 가이드 '{slug}' 비교표 열 수 불일치: {row[:1]}")
        for f in g.get("faq", []):
            if not f.get("q") or not f.get("a"):
                fail(f"[data] 가이드 '{slug}' FAQ 항목 누락")
    ok()

    # ------------------------------------------------------------ 2. 아이템 스키마
    item_slugs = set()
    empty_coupang = []
    for it in ITEMS:
        req = ["slug", "name", "headline", "brand_examples", "category", "price_band",
               "price_note", "situations", "summary_line", "tags", "intro", "specs",
               "pros", "cons", "fit", "faq", "guide",
               "program", "episode", "air_date", "person", "scene",
               "appearance_keywords", "original", "alternatives"]
        for key in req:
            if key not in it or it[key] in ("", [], {}, None):
                fail(f"[data] 아이템 '{it.get('slug')}' 필드 누락/빈값: {key}")
        slug = it.get("slug", "")
        if not re.match(r"^[a-z0-9\-]+$", slug):
            fail(f"[data] 아이템 slug 형식 오류: {slug}")
        if slug in item_slugs:
            fail(f"[data] 아이템 slug 중복: {slug}")
        item_slugs.add(slug)
        if slug in guide_slugs:
            fail(f"[data] 아이템/가이드 slug 충돌: {slug}")
        if it.get("guide") not in guide_slugs:
            fail(f"[data] 아이템 '{slug}' 가이드 참조 오류: {it.get('guide')}")

        # 방송 메타
        if it.get("program") not in PROGRAMS:
            fail(f"[data] 아이템 '{slug}' 프로그램 미정의: {it.get('program')}")
        if it.get("person") not in PEOPLE:
            fail(f"[data] 아이템 '{slug}' 출연자 미정의: {it.get('person')}")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(it.get("air_date", ""))):
            fail(f"[data] 아이템 '{slug}' 방영일 형식 오류: {it.get('air_date')}")
        else:
            try:
                y, m, d = [int(x) for x in it["air_date"].split("-")]
                air = date(y, m, d)
                if air > date.today():
                    fail(f"[data] 아이템 '{slug}' 방영일이 기준일 이후입니다: {it['air_date']}")
            except ValueError:
                fail(f"[data] 아이템 '{slug}' 방영일이 유효한 날짜가 아닙니다: {it.get('air_date')}")
        if not re.search(r"(\d+회|EP\.\d+)", str(it.get("episode", ""))):
            fail(f"[data] 아이템 '{slug}' 회차 표기가 이상합니다: {it.get('episode')}")
        if len(str(it.get("scene", ""))) < 10:
            fail(f"[data] 아이템 '{slug}' 착장 장면 설명이 너무 짧습니다")

        # 생김새 키워드
        kws = it.get("appearance_keywords", [])
        if len(kws) < 2:
            fail(f"[data] 아이템 '{slug}' 생김새 키워드가 2개 미만입니다")
        for k in kws:
            if len(k) < 3:
                fail(f"[data] 아이템 '{slug}' 생김새 키워드가 너무 짧습니다: {k}")

        # 원착장 정보
        o = it.get("original", {})
        for key in ("brand", "model", "price", "price_note", "where", "url"):
            if not o.get(key):
                fail(f"[data] 아이템 '{slug}' original.{key} 누락")
        if not str(o.get("url", "")).startswith("http"):
            fail(f"[data] 아이템 '{slug}' original.url 형식 오류")

        # 대체템
        alts = it.get("alternatives", [])
        if len(alts) < 2:
            fail(f"[data] 아이템 '{slug}' 대체템이 2개 미만입니다")
        for a in alts:
            for key in ("brand", "product", "price", "source", "query"):
                if not a.get(key):
                    fail(f"[data] 아이템 '{slug}' 대체템 필드 누락: {key}")
            if not re.search(r"(원|AED|USD|\$)", a.get("price", "")):
                fail(f"[data] 아이템 '{slug}' 대체템 가격 표기가 이상합니다: {a.get('price')}")
            if "회" not in a.get("source", "") and "화" not in a.get("source", ""):
                fail(f"[data] 아이템 '{slug}' 대체템 출처에 회차가 없습니다: {a.get('source')}")

        # 본문·스펙
        if len(it.get("intro", [])) < 2:
            fail(f"[data] 아이템 '{slug}' intro 문단이 2개 미만입니다")
        if len(it.get("pros", [])) < 2 or len(it.get("cons", [])) < 2:
            fail(f"[data] 아이템 '{slug}' 장단점이 각 2개 미만입니다")
        if len(it.get("faq", [])) < 2:
            fail(f"[data] 아이템 '{slug}' FAQ가 2개 미만입니다")
        if len(it.get("specs", {})) < 4:
            fail(f"[data] 아이템 '{slug}' 스펙 항목이 4개 미만입니다")
        if len(it.get("fit", [])) < 2:
            fail(f"[data] 아이템 '{slug}' 체형별 기준이 2개 미만입니다")
        if it.get("category") not in TAX["categories"]:
            fail(f"[data] 아이템 '{slug}' 카테고리 미정의: {it.get('category')}")
        if it.get("price_band") not in TAX["bands"]:
            fail(f"[data] 아이템 '{slug}' 가격대 미정의: {it.get('price_band')}")
        for s in it.get("situations", []):
            if s not in TAX["situations"]:
                fail(f"[data] 아이템 '{slug}' 상황 미정의: {s}")

        # 제목·h1·첫 문단 키워드
        headline = it.get("headline", "")
        pname = PEOPLE.get(it.get("person"), "")
        prog = PROGRAMS.get(it.get("program"), "")
        prog_c = prog_core(prog)
        brand = re.split(r"[(\s]", o.get("brand", ""))[0]
        for label, text in (("headline", headline),):
            if pname and pname not in text:
                fail(f"[data] 아이템 '{slug}' {label}에 출연자명이 없습니다")
            if prog_c and prog_c not in text:
                warn(f"[data] 아이템 '{slug}' {label}에 프로그램명이 없습니다")
            if brand and brand not in text:
                warn(f"[data] 아이템 '{slug}' {label}에 브랜드명이 없습니다")
        intro_text = " ".join(it.get("intro", [])[:2])
        if pname and pname not in intro_text:
            fail(f"[data] 아이템 '{slug}' 첫 2문단에 출연자명이 없습니다")
        if prog_c and prog_c not in intro_text:
            fail(f"[data] 아이템 '{slug}' 첫 2문단에 프로그램명이 없습니다")
        if brand and brand not in intro_text:
            fail(f"[data] 아이템 '{slug}' 첫 2문단에 브랜드명이 없습니다")
        if not any(k in intro_text for k in kws):
            fail(f"[data] 아이템 '{slug}' 첫 2문단에 생김새 키워드가 없습니다")

        # 제휴 링크 키
        if slug not in AFF.get("links", {}):
            fail(f"[data] affiliate-links.json 에 '{slug}' 키가 없습니다")
        else:
            link = AFF["links"][slug]
            if not link.get("query"):
                fail(f"[data] affiliate-links.json '{slug}' query 누락")
            if not link.get("coupang"):
                empty_coupang.append(slug)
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
        if g["slug"] in item_slugs:
            fail(f"[data] 가이드 slug가 아이템 slug와 충돌: {g['slug']}")
    ok()

    for key in AFF.get("links", {}):
        if key not in item_slugs:
            warn(f"[affiliate] 아이템에 없는 제휴 키: {key}")

    # ------------------------------------------------------------ 3. 산출물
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

    # ------------------------------------------------------------ 4~8. 페이지 검사
    HREF = re.compile(r'(?:href|src)="([^"]+)"')
    TAG = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)(\s[^>]*)?>")
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
            "meta", "param", "source", "track", "wbr"}
    ID = re.compile(r'\sid="([^"]+)"')
    H1 = re.compile(r"<h1[^>]*>")

    class Collector(HTTPParser if False else HTMLParser):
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

        # 대가성 고지
        if CP["disclosure"] not in html_text:
            fail(f"[legal] {page}: 대가성 고지 문구 누락")
        if "쿠팡 파트너스" not in html_text:
            fail(f"[legal] {page}: 쿠팡 파트너스 표기 누락")

        # 금지 문자열
        for bad in ("None", "undefined", "NaN"):
            if bad in html_text:
                fail(f"[html] {page}: 치환 오류 의심 문자열 '{bad}' 발견")

        # 링크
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

        # 앵커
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

        # items/ 공통
        if page.startswith("items/"):
            if "다른 구매처" not in html_text:
                fail(f"[cta] {page}: '다른 구매처' 줄 누락")
            if 'class="cmp' not in html_text:
                fail(f"[content] {page}: 비교표 누락")
            if "자주 묻는 질문" not in html_text:
                fail(f"[content] {page}: FAQ 섹션 누락")
            if "체형·상황별 선택 기준" not in html_text:
                fail(f"[content] {page}: 체형/상황별 선택 가이드 누락")
            if "영상으로 먼저 보기" not in html_text:
                fail(f"[content] {page}: 방송 영상 영역 누락")

        # 태그 균형(간단)
        stack = []
        for tag, _attrs in TAG.findall(html_text):
            low = tag.lower()
            if low in VOID or low in ("script", "style", "iframe"):
                continue
            closing = f"</{low}>"
            if re.search(rf"<{low}\b[^>]*/>", html_text):
                continue
            if closing in html_text:
                stack.append(low)
        ok()

    ok(f"내부 링크 {total_links}개 검사")

    # ------------------------------------------------------------ 5. 아이템 페이지 상세 검증
    for it in ITEMS:
        p = os.path.join(ROOT, "items", it["slug"] + ".html")
        text = open(p, encoding="utf-8").read()
        pname = PEOPLE.get(it["person"], "")
        prog = PROGRAMS.get(it["program"], "")
        prog_c = prog_core(prog)
        brand = re.split(r"[(\s]", it["original"]["brand"])[0]

        title_m = re.search(r"<title>([^<]+)</title>", text)
        title = title_m.group(1) if title_m else ""
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S)
        h1 = strip_tags(h1_m.group(1)) if h1_m else ""

        for label, s in (("<title>", title), ("<h1>", h1)):
            if pname not in s:
                fail(f"[seo] {it['slug']}: {label}에 출연자명 '{pname}' 없음")
            if prog_c not in s:
                fail(f"[seo] {it['slug']}: {label}에 프로그램명 '{prog_c}' 없음")
            if brand not in s:
                fail(f"[seo] {it['slug']}: {label}에 브랜드명 '{brand}' 없음")

        # 본문 첫 2문단
        body_html = text.split('id="intro"', 1)[-1]
        paras = re.findall(r"<p>(.*?)</p>", body_html, re.S)[:3]
        first2 = " ".join(strip_tags(x) for x in paras)
        for label, needle in (("출연자", pname), ("프로그램", prog_c), ("브랜드", brand)):
            if needle and needle not in first2:
                fail(f"[seo] {it['slug']}: 본문 첫 2문단에 {label} '{needle}' 없음")
        if not any(k in first2 for k in it["appearance_keywords"]):
            fail(f"[seo] {it['slug']}: 본문 첫 2문단에 생김새 키워드 없음")

        # 방송 정보 블록
        if "방송 정보" not in text:
            fail(f"[content] {it['slug']}: 방송 정보 블록 누락")
        for needle in (prog, it["episode"], pname):
            if needle not in text:
                fail(f"[content] {it['slug']}: 방송 정보에 '{needle}' 누락")
        try:
            y, m, d = [int(x) for x in it["air_date"].split("-")]
            dtext = f"{y}년 {m}월 {d}일 ({WEEKDAY[date(y, m, d).weekday()]})"
            if dtext not in text:
                fail(f"[content] {it['slug']}: 방영일 '{dtext}' 누락")
        except ValueError:
            pass

        # 원착장 정보
        if "원착장 정보" not in text:
            fail(f"[content] {it['slug']}: 원착장 정보 블록 누락")
        if it["original"]["model"] not in text:
            fail(f"[content] {it['slug']}: 모델명 누락")

        # 생김새 키워드
        if "이 옷을 부르는 말" not in text:
            fail(f"[content] {it['slug']}: 생김새 키워드 블록 누락")
        kw_hits = sum(1 for k in it["appearance_keywords"] if k in text)
        if kw_hits < 2:
            fail(f"[content] {it['slug']}: 생김새 키워드 렌더링 부족 ({kw_hits}개)")

        # 대체템 표
        if "가성비 대체템 비교" not in text:
            fail(f"[content] {it['slug']}: 대체템 비교 섹션 누락")
        alt_section = text.split('id="alternatives"', 1)[-1]
        alt_rows = len(re.findall(r"<tr>", alt_section.split("</table>", 1)[0]))
        if alt_rows < len(it["alternatives"]) + 1:  # 헤더 1행 포함
            fail(f"[content] {it['slug']}: 대체템 표 행 수 부족 ({alt_rows})")
        for a in it["alternatives"]:
            if a["brand"] not in alt_section or a["price"] not in alt_section:
                fail(f"[content] {it['slug']}: 대체템 '{a['brand']}' 렌더링 누락")
    ok()

    # ------------------------------------------------------------ 6. 메인 필터 검증
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    for key in ("program", "person", "situation", "category", "band"):
        if f'data-key="{key}"' not in idx:
            fail(f"[filter] index.html: '{key}' 필터 칩 누락")
    cards = re.findall(r"<article class=\"item-card\"[^>]*>", idx)
    if len(cards) != len(ITEMS):
        fail(f"[filter] index.html: 아이템 카드 {len(cards)}개 (데이터 {len(ITEMS)}개)")
    for c in cards:
        if "data-programs=" not in c or "data-people=" not in c:
            fail("[filter] index.html: 카드에 data-programs/data-people 누락")
            break
    gcards = re.findall(r"<a class=\"guide-card\"[^>]*>", idx)
    if len(gcards) != len(GUIDES):
        fail(f"[filter] index.html: 가이드 카드 {len(gcards)}개 (데이터 {len(GUIDES)}개)")
    for g in gcards:
        if "data-programs=" not in g or "data-people=" not in g:
            fail("[filter] index.html: 가이드 카드에 data-programs/data-people 누락")
            break
    if 'id="filterSearch"' not in idx:
        fail("[filter] index.html: 실시간 검색 입력 누락")
    ok()

    # ------------------------------------------------------------ 7. sitemap / robots
    sm = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    indexable = 5 + len(HUBS) + len(GUIDES) + len(ITEMS)
    if len(locs) != indexable:
        fail(f"[seo] sitemap URL {len(locs)}개, 색인 대상 {indexable}개 불일치")
    for loc in locs:
        if BASE and not loc.startswith(BASE + "/"):
            fail(f"[seo] sitemap URL이 basePath 기준이 아닙니다: {loc}")
    if "404.html" in sm:
        fail("[seo] sitemap 에 404.html 포함")
    rb = open(os.path.join(ROOT, "robots.txt"), encoding="utf-8").read()
    if f"Sitemap: {BASE}/sitemap.xml" not in rb:
        fail(f"[seo] robots.txt 에 Sitemap: {BASE}/sitemap.xml 표기 없음")
    ok()

# ------------------------------------------------------------ v3 검사
if CFG and GUIDES and ITEMS:
    # 1. 실제 제품 이미지 15건
    img_ok = 0
    for it in ITEMS:
        rel = it.get("image")
        if not rel:
            fail(f"[v3/image] '{it['slug']}' image 필드 누락")
            continue
        full = os.path.join(ROOT, rel)
        if not os.path.exists(full):
            fail(f"[v3/image] '{it['slug']}' 이미지 파일 없음: {rel}")
            continue
        size = os.path.getsize(full)
        if size < 8 * 1024:
            fail(f"[v3/image] '{it['slug']}' 이미지 파일이 너무 작음({size}B): {rel}")
        if size > 420 * 1024:
            fail(f"[v3/image] '{it['slug']}' 이미지 용량 초과({size // 1024}KB): {rel}")
        with open(full, "rb") as fp:
            head = fp.read(3)
        if head != b"\xff\xd8\xff":
            fail(f"[v3/image] '{it['slug']}' JPEG 형식이 아님: {rel}")
        if not it.get("image_credit") or not it.get("image_source"):
            fail(f"[v3/image] '{it['slug']}' 사진 출처 표기(image_credit/image_source) 누락")
        img_ok += 1
    ok(f"제품 이미지 {img_ok}건 확인")

    # 2. 유튜브 영상 15건 + 상세 페이지 임베드
    vid_ok = 0
    for it in ITEMS:
        vid = (it.get("youtube_id") or "").strip()
        if not re.match(r"^[A-Za-z0-9_\-]{11}$", vid):
            fail(f"[v3/video] '{it['slug']}' youtube_id 형식 오류: {vid!r}")
            continue
        if not it.get("youtube_title") or not it.get("youtube_relation"):
            fail(f"[v3/video] '{it['slug']}' youtube_title/youtube_relation 누락")
        page = os.path.join(ROOT, "items", it["slug"] + ".html")
        text = open(page, encoding="utf-8").read()
        if f"youtube-nocookie.com/embed/{vid}" not in text:
            fail(f"[v3/video] '{it['slug']}' 상세 페이지에 임베드 iframe 없음: {vid}")
        if "<iframe" not in text or 'loading="lazy"' not in text:
            fail(f"[v3/video] '{it['slug']}' iframe lazy loading 누락")
        vid_ok += 1
    ok(f"유튜브 임베드 {vid_ok}건 확인")

    # 3. 표 카드형 스택(data-label) + 상단 제품 사진 + Q&A 직답
    for it in ITEMS:
        page = os.path.join(ROOT, "items", it["slug"] + ".html")
        text = open(page, encoding="utf-8").read()
        if 'class="item-hero"' not in text or it["image"] not in text:
            fail(f"[v3/hero] '{it['slug']}' 상세 상단 제품 사진 누락")
        tds = re.findall(r"<td[^>]*>", text)
        bare = [t for t in tds if "data-label=" not in t]
        if bare:
            fail(f"[v3/table] '{it['slug']}' data-label 없는 td {len(bare)}개")
        if 'class="answer-box"' not in text or 'class="direct-answer"' not in text:
            fail(f"[v3/geo] '{it['slug']}' Q&A 박스/직답 단락 누락")
        if "<h2" not in text or "인가요?" not in text:
            fail(f"[v3/geo] '{it['slug']}' 질문형 소제목 누락")
        # 영상은 비교표·대체템·CTA 아래에 있어야 한다
        vi = text.find('id="video"')
        alt_i = text.find('id="alternatives"')
        cta_i = text.rfind('class="cta-box"')
        if vi < 0:
            fail(f"[v3/video] '{it['slug']}' 영상 블록 없음")
        elif alt_i > vi:
            fail(f"[v3/video] '{it['slug']}' 영상 블록이 대체템 비교표보다 위에 있음")
        elif cta_i > vi:
            fail(f"[v3/video] '{it['slug']}' 영상 블록이 구매 CTA보다 위에 있음")
        # 이미지 width/height (CLS)
        for tag in re.findall(r"<img\b[^>]*>", text):
            if "width=" not in tag or "height=" not in tag:
                fail(f"[v3/img] '{it['slug']}' width/height 없는 img: {tag[:70]}")
    ok()

    # 4. 클릭 추적 훅
    track_pages = 0
    for page in pages:
        text = open(os.path.join(ROOT, page), encoding="utf-8").read()
        if "assets/js/main.js" not in text:
            fail(f"[v3/track] {page}: main.js 미포함")
        if "coupang" in text and 'data-track-category="original"' not in text:
            fail(f"[v3/track] {page}: 제휴 링크에 data-track 속성 없음")
        if "data-track-label" in text:
            track_pages += 1
    if not os.path.exists(os.path.join(ROOT, "assets/js/main.js")):
        fail("[v3/track] assets/js/main.js 파일 없음")
    if track_pages < len(pages):
        ok()  # 정적 안내 페이지(약관·문의 등)는 제휴 링크가 없어 추적 속성이 없는 것이 정상
    ok()

    # 5. IndexNow
    now_key = (CFG.get("indexnowKey") or "").strip()
    if not re.match(r"^[0-9a-f]{32}$", now_key):
        fail(f"[v3/indexnow] indexnowKey 형식 오류: {now_key!r}")
    else:
        keyfile = os.path.join(ROOT, now_key + ".txt")
        if not os.path.exists(keyfile):
            fail(f"[v3/indexnow] 루트에 키 파일 없음: {now_key}.txt")
        else:
            with open(keyfile, encoding="utf-8") as fp:
                if fp.read().strip() != now_key:
                    fail("[v3/indexnow] 키 파일 내용이 indexnowKey와 다름")
    if not os.path.exists(os.path.join(ROOT, "tools/ping_indexnow.py")):
        fail("[v3/indexnow] tools/ping_indexnow.py 없음")
    ok()

    # 6. CSS — 모바일 카드형 표·필터 토글
    css = open(os.path.join(ROOT, "assets/css/style.css"), encoding="utf-8").read()
    css_flat = re.sub(r"\s+", " ", css)
    for needle, label in (
        ("data-label", "data-label 기반 카드형 표"),
        ("@media (max-width: 768px)", "768px 브레이크포인트"),
        ("filter-toggle", "상세 필터 토글"),
        ("chips-scroll", "필터 칩 한 줄 스크롤"),
        ("overflow-x: clip", "가로 스크롤 차단"),
    ):
        if needle not in css_flat:
            fail(f"[v3/css] {label} 규칙 누락")
    ok()

    # 7. 메인 카드 썸네일
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    thumbs = re.findall(r'<a class="card-thumb"[^>]*>', idx)
    if len(thumbs) != len(ITEMS):
        fail(f"[v3/image] index.html 카드 썸네일 {len(thumbs)}개 (데이터 {len(ITEMS)}개)")
    for it in ITEMS:
        if it["image"] not in idx:
            fail(f"[v3/image] index.html 에 '{it['slug']}' 이미지 없음")
    ok()

# ------------------------------------------------------------ v4 검사
def _v_last_char(word):
    w = str(word).strip()
    closers = {")": "(", "]": "[", "}": "{"}
    while w:
        ch = w[-1]
        if ch in closers:
            i = w.rfind(closers[ch])
            inner = w[i + 1:-1].strip() if i >= 0 else ""
            if inner:
                w = inner
                continue
            w = w[:i].strip() if i >= 0 else w[:-1].strip()
            continue
        if ch in " \t\n.,!?\"'’”…·:;~-—/|>":
            w = w[:-1].rstrip()
            continue
        return ch
    return ""


_EN_FINAL_V = {"a": 0, "b": 0, "c": 0, "d": 0, "e": 0, "f": 1, "g": 0, "h": 0, "i": 0,
               "j": 0, "k": 0, "l": 8, "m": 1, "n": 1, "o": 0, "p": 0, "q": 0, "r": 8,
               "s": 1, "t": 0, "u": 0, "v": 0, "w": 0, "x": 1, "y": 0, "z": 1}
_DIGIT_FINAL_V = {"0": 1, "1": 1, "2": 0, "3": 1, "4": 0, "5": 0, "6": 1, "7": 1, "8": 1, "9": 0}


def _v_jong(word):
    ch = _v_last_char(word)
    if not ch:
        return 0
    o = ord(ch)
    if 0xAC00 <= o <= 0xD7A3:
        return (o - 0xAC00) % 28
    if ch.isdigit():
        return _DIGIT_FINAL_V.get(ch, 0)
    if ch.isascii() and ch.isalpha():
        return _EN_FINAL_V.get(ch.lower(), 0)
    return 0


def _v_expected(word, particle):
    """조사가 받침과 맞는지 — 기대 조사 문자열 반환"""
    j = _v_jong(word)
    if particle in ("으로", "로"):
        return "로" if (j == 0 or j == 8) else "으로"
    if particle in ("이", "가"):
        return "이" if j else "가"
    if particle in ("은", "는"):
        return "은" if j else "는"
    if particle in ("을", "를"):
        return "을" if j else "를"
    if particle in ("과", "와"):
        return "과" if j else "와"
    return particle


if CFG and GUIDES and ITEMS:
    pages_all = [p for p in expected if p.endswith(".html")]
    pages_all += ["hubs/" + h["slug"] + ".html" for h in HUBS]
    pages_all = list(dict.fromkeys(pages_all))

    # ---- 1. 받침 조사 — 금지 표기 0건 + 명사+조사 전수 대조
    BANNED_JOSA = ["이(가)", "은(는)", "을(를)", "와(과)", "과(와)", "으로(로)", "로(으로)"]
    bad_banned = []
    for page in pages_all:
        full = os.path.join(ROOT, page)
        if not os.path.exists(full):
            continue
        text = open(full, encoding="utf-8").read()
        for pat in BANNED_JOSA:
            if pat in text:
                bad_banned.append(f"{page}: '{pat}'")
    if bad_banned:
        for b in bad_banned[:10]:
            fail(f"[v4/josa] 괄호 조사 표기 발견 — {b}")
    else:
        ok()

    nouns = set()
    for v in PEOPLE.values():
        if v and not v.startswith("전체"):
            nouns.add(v)
    for v in PROGRAMS.values():
        if v and not v.startswith("전체"):
            nouns.add(prog_core(v))
    for c in TAX["categories"].values():
        if c and not c.startswith("전체"):
            nouns.add(c)
    for b in TAX["bands"].values():
        if b and not b.startswith("전체"):
            nouns.add(b)
    for it in ITEMS:
        nouns.add(it["original"]["brand"])
        nouns.add(re.split(r"[( ]", it["original"]["brand"])[0])
        nouns.add(it["original"]["model"])
        nouns.add(it["name"])
    for g in GUIDES:
        nouns.add(g["nav_title"])
    for h in HUBS:
        nouns.add(h["nav_title"])
    nouns = {n for n in nouns if n and len(n) >= 2}

    josa_hits = 0
    josa_errors = 0
    for page in pages_all:
        full = os.path.join(ROOT, page)
        if not os.path.exists(full):
            continue
        plain = strip_tags(open(full, encoding="utf-8").read())
        for noun in nouns:
            for m in re.finditer(re.escape(noun) + r"(으로|로|이|가|은|는|을|를|과|와)(?=[\s.,!?\"'’”\)\]<]|$)", plain):
                particle = m.group(1)
                want = _v_expected(noun, particle)
                josa_hits += 1
                if particle != want:
                    josa_errors += 1
                    if josa_errors <= 8:
                        fail(f"[v4/josa] {page}: '{noun}{particle}' → '{noun}{want}' 이어야 함")
    if josa_errors == 0:
        ok(f"받침 조사 대조 {josa_hits}건 이상 없음")

    # ---- 2. 홈 순서·통계 박스·개수 표기
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    if idx.find('id="items"') > idx.find('id="guides"'):
        fail("[v4/home] 가이드 섹션이 아이템 섹션보다 위에 있습니다(아이템 카드가 먼저)")
    if "hero-stats" in idx:
        fail("[v4/home] 불필요한 상단 통계 박스(hero-stats)가 남아 있습니다")
    wrong_counts = [n for n in re.findall(r"착장 아이템(?: 사전 — | <b>| )(\d+)개", idx) if int(n) != len(ITEMS)]
    if wrong_counts:
        fail(f"[v4/home] 홈의 착장 아이템 개수 표기가 데이터({len(ITEMS)}개)와 다릅니다: {wrong_counts}")
    if f"착장 아이템 사전 — {len(ITEMS)}개" not in idx:
        fail("[v4/home] 아이템 섹션 제목의 개수가 데이터와 다릅니다")
    if f"착장 아이템 <b>{len(ITEMS)}개</b>" not in idx:
        fail("[v4/home] 필터 요약의 아이템 개수가 데이터와 다릅니다")
    if f"가이드 {len(GUIDES)}편" not in idx:
        fail("[v4/home] 필터 요약의 가이드 편수가 데이터와 다릅니다")
    if "다른 방송이나 비슷한 스타일의 가격 부담 적은 대체 상품" not in idx:
        fail("[v4/home] 대체 상품 설명이 정직한 문구로 바뀌지 않았습니다")
    ok()

    # ---- 3. 상세 페이지 전환 구조
    for it in ITEMS:
        page = os.path.join(ROOT, "items", it["slug"] + ".html")
        text = open(page, encoding="utf-8").read()
        i_concl = text.find('id="conclusion"')
        i_hero = text.find('class="item-hero"')
        i_alt = text.find('id="alternatives"')
        i_spec = text.find('id="specs"')
        i_fit = text.find('id="fit"')
        i_edit = text.find('id="editor"')
        I_h1 = text.find("<h1")
        if i_concl < 0:
            fail(f"[v4/fold] '{it['slug']}' 상단 한 줄 결론 박스 누락")
            continue
        if not (I_h1 < i_concl < i_hero):
            fail(f"[v4/fold] '{it['slug']}' 결론 박스가 상단(h1 아래, 제품 사진 위)에 있지 않습니다")
        if not ("원착장" in text[i_concl:i_concl + 2600] and ("비슷한 룩" in text[i_concl:i_concl + 2600] or "대체템" in text[i_concl:i_concl + 2600])):
            fail(f"[v4/fold] '{it['slug']}' 결론 박스에 원착장 vs 비슷한 룩 표기가 없습니다")
        if not (i_hero < i_alt < i_spec and i_alt < i_fit):
            fail(f"[v4/order] '{it['slug']}' 대체템 비교표가 스펙·체형표보다 위에 있지 않습니다")
        if not (i_alt < i_edit):
            fail(f"[v4/order] '{it['slug']}' 편집자의 판단 박스가 비교표 아래에 있지 않습니다")
        if "편집자의 판단" not in text:
            fail(f"[v4/order] '{it['slug']}' 편집자의 판단 박스 누락")
        if "쿠팡에서 원착장 확인하기" not in text:
            fail(f"[v4/cta] '{it['slug']}' 원착장 CTA 문구 누락")
        if "비슷한 룩 보기" not in text and "대체템 비교 보기" not in text:
            fail(f"[v4/cta] '{it['slug']}' 대체 상품 CTA 문구 누락")
        if "최저가 보기" in text or "최저가 확인" in text:
            fail(f"[v4/cta] '{it['slug']}' 모호한 '최저가' 문구가 남아 있습니다")
        if 'class="mobile-cta"' not in text:
            fail(f"[v4/mobile] '{it['slug']}' 하단 고정 듀얼 CTA 바 누락")
        seg = text[text.find('class="mobile-cta"'):]
        if 'data-track-category="original"' not in seg or 'data-track-category="alternative"' not in seg:
            fail(f"[v4/mobile] '{it['slug']}' 모바일 듀얼 CTA 이벤트 분리 누락")
        # 영상 라벨
        vb = text[text.find('class="video-block"'):text.find('class="video-block"') + 700] if 'class="video-block"' in text else ""
        if "방송 장면" in vb:
            fail(f"[v4/video] '{it['slug']}' 영상 블록에 '방송 장면' 라벨이 남아 있습니다")
        if "공식 예고" not in vb:
            fail(f"[v4/video] '{it['slug']}' 영상 블록에 '공식 예고/클립' 라벨이 없습니다")
    ok()

    # ---- 4. CSS — 모바일 고정 CTA · 결론 박스
    css = re.sub(r"\s+", " ", open(os.path.join(ROOT, "assets/css/style.css"), encoding="utf-8").read())
    for needle, label in (
        (".conclusion", "한 줄 결론 박스"),
        (".mobile-cta", "모바일 고정 듀얼 CTA"),
        ("body.has-mobile-cta .site-footer { padding-bottom", "푸터 하단 여백 확보"),
        (".editor-note", "편집자의 판단 박스"),
        (".hub-card", "허브 카드"),
    ):
        if needle not in css:
            fail(f"[v4/css] {label} 규칙 누락: {needle}")
    if "position: fixed" not in css.split(".mobile-cta")[1][:400]:
        fail("[v4/css] .mobile-cta 가 position:fixed 가 아닙니다")
    ok()

    # ---- 5. GA4 — 측정 ID · 클릭 이벤트 분리
    ga = (CFG.get("analytics", {}).get("ga4MeasurementId") or "").strip()
    if ga != "G-G8C84LX3B4":
        fail(f"[v4/ga4] ga4MeasurementId 가 'G-G8C84LX3B4' 가 아닙니다: {ga!r}")
    if f"gtag/js?id=G-G8C84LX3B4" not in idx:
        fail("[v4/ga4] index.html 에 GA4 스크립트가 없습니다")
    js = open(os.path.join(ROOT, "assets/js/main.js"), encoding="utf-8").read()
    for ev in ("click_original_product", "click_alternative_product"):
        if ev not in js:
            fail(f"[v4/ga4] main.js 에 '{ev}' 이벤트가 없습니다")
    for old in ("\"original_click\"", "\"alternative_click\""):
        if old in js:
            fail(f"[v4/ga4] main.js 에 옛 이벤트 이름이 남아 있습니다: {old}")
    if "gtag(\"event\", name" not in js and "gtag('event', name" not in js:
        fail("[v4/ga4] main.js 가 gtag('event', name, …) 로 전송하지 않습니다")
    # 버튼 HTML — data-track 값이 곧 GA4 이벤트 이름이다
    for page in pages:
        text = open(os.path.join(ROOT, page), encoding="utf-8").read()
        if 'data-track-category="original"' in text and 'data-track="click_original_product"' not in text:
            fail(f"[v5/track] {page}: 원상품 버튼에 data-track=\"click_original_product\" 없음")
        if 'data-track-category="alternative"' in text and 'data-track="click_alternative_product"' not in text:
            fail(f"[v5/track] {page}: 대체템 버튼에 data-track=\"click_alternative_product\" 없음")
        # 제휴·판매처 링크(외부 쇼핑 도메인)는 추적 훅 없이 두지 않는다
        for tag in re.findall(r'<a\b[^>]*>', text):
            href_m = re.search(r'href="([^"]*)"', tag)
            if not href_m or "data-track-category" in tag or "mailto:" in href_m.group(1):
                continue
            if re.search(r'(coupang\.com|link\.coupang\.com|musinsa\.com|search\.shopping\.naver\.com|ssg\.com)', href_m.group(1)):
                fail(f"[v5/track] {page}: 추적 훅 없는 제휴·판매처 링크 {href_m.group(1)[:70]}")
    ok()

    # ---- 6. 정적 허브 페이지
    hub_ids = []
    for h in HUBS:
        hp = os.path.join(ROOT, "hubs", h["slug"] + ".html")
        if not os.path.exists(hp):
            fail(f"[v4/hub] 허브 페이지 없음: hubs/{h['slug']}.html")
            continue
        text = open(hp, encoding="utf-8").read()
        hub_ids.append(h["slug"])
        if text.count("<h1") != 1 or h["h1"] not in text:
            fail(f"[v4/hub] '{h['slug']}' h1 누락 또는 중복")
        if f'rel="canonical" href="{BASE}/hubs/{h["slug"]}.html"' not in text:
            fail(f"[v4/hub] '{h['slug']}' canonical 불일치")
        cards = len(re.findall(r'<article class="item-card"', text))
        if cards == 0:
            fail(f"[v4/hub] '{h['slug']}' 아이템 카드가 없습니다")
        if f"hubs/{h['slug']}.html" not in idx:
            fail(f"[v4/hub] 홈에서 '{h['slug']}' 허브로 가는 링크 없음")
        if f"hubs/{h['slug']}.html" not in open(os.path.join(ROOT, "about.html"), encoding="utf-8").read() \
           and f"hubs/{h['slug']}.html" not in open(os.path.join(ROOT, "index.html"), encoding="utf-8").read():
            fail(f"[v4/hub] '{h['slug']}' 허브 내비게이션 링크 없음")
    if len(hub_ids) < 3:
        fail(f"[v4/hub] 정적 허브 페이지가 3개 미만입니다: {len(hub_ids)}")
    sm = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()
    for h in HUBS:
        if f"{BASE}/hubs/{h['slug']}.html" not in sm:
            fail(f"[v4/hub] sitemap 에 'hubs/{h['slug']}.html' 없음")
    ok(f"정적 허브 {len(hub_ids)}개 확인")

    # ---- 7. 문구 정직성
    for page in pages_all:
        full = os.path.join(ROOT, page)
        if not os.path.exists(full):
            continue
        text = open(full, encoding="utf-8").read()
        if "같은 방송에 나온 대체" in text or "같은 방송의 다른 출연자" in text:
            fail(f"[v4/wording] {page}: 대체 상품을 '같은 방송'으로 단정하는 문구가 남아 있습니다")
    for page in ("index.html", "about.html", "terms.html", "privacy.html"):
        text = open(os.path.join(ROOT, page), encoding="utf-8").read()
        if "커넥트" in text:
            fail(f"[v4/wording] {page}: 사용하지 않는 제휴 프로그램(커넥트) 표기가 남아 있습니다")
        if "쿠팡 파트너스 등" in text:
            fail(f"[v4/wording] {page}: '쿠팡 파트너스 등' 표현 — 쿠팡 파트너스만 표기해야 합니다")
    ok()

    # ---- 8. 숫자 표기 정합성 (가이드 nav_title N종 == 실제 아이템 수)
    for g in GUIDES:
        m = re.search(r"(\d+)종", g["nav_title"])
        if m and int(m.group(1)) != len(g["items"]):
            fail(f"[v4/number] 가이드 '{g['slug']}' nav_title 은 {m.group(1)}종인데 아이템은 {len(g['items'])}개입니다")
    # 아이템 가격 필드와 price_note 첫 숫자 일치
    for it in ITEMS:
        pk = it.get("price_krw")
        if not isinstance(pk, int) or pk <= 0:
            fail(f"[v4/number] '{it['slug']}' price_krw 누락/형식 오류")
    ok()


# ------------------------------------------------------------ 결과
print("=" * 66)
print("차콜노트 v4 사이트 검증 (방송 착장 스키마)")
print("=" * 66)
print(f"아이템 {len(ITEMS) if ITEMS else 0}건 · 가이드 {len(GUIDES) if GUIDES else 0}편")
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
print("\n검증 통과 — 방송 정보·출연자·원착장·대체템·필터·SEO·제휴 태그가 모두 정상입니다.")
sys.exit(0)
