#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
차콜노트(CHARCOAL NOTE) v4 — 방송·유튜브 3040 남자 착장템 정적 사이트 빌더
=====================================================================
data/site-config.json · data/guides.json · data/items.json · data/affiliate-links.json · data/hubs.json
  → index.html, items/*.html, hubs/*.html, about/privacy/terms/contact.html, 404.html,
    sitemap.xml, robots.txt, guide.html(레거시 리다이렉트)

v4(2026-12-12)
- 받침 조사 판별 함수(josa)로 '이(가)'·'아우터으로' 같은 오타를 빌드 단계에서 제거
- 상세 페이지: 상단 한 줄 결론(원착장 vs 비슷한 룩) → 대체템 비교표 → 편집자의 판단 → 원착장 CTA
- 모바일(@media 768px) 하단 고정 듀얼 CTA, 푸터 하단 여백 확보
- 홈: 착장 아이템 카드 먼저 → 주제별 착장 모음(정적 허브) → 프로그램별 가이드, 상단 통계 박스 제거
- GA4 클릭 이벤트: 제휴 버튼 전용 `click_original_product` / `click_alternative_product` (v5, data-track 훅 + assets/js/main.js)

원칙
- 모든 내부 링크·에셋은 상대 경로. GitHub Pages 프로젝트 경로(/charcoal-note/)에서 동작하고,
  canonical·og:url·sitemap.xml·robots.txt는 site.domain + site.basePath 기준 절대 URL로 만든다.
- 제휴 링크·고지 문구·필터 taxonomy는 data/*.json 한 곳에서만 관리한다.
- 방송 정보(프로그램·회차·방영일·출연자·원착장·대체템)는 items.json 값만 렌더링한다.
  확인되지 않은 값을 빌더가 만들어 넣지 않는다.

사용법
  python3 build.py        # 기존 생성 HTML 정리 후 빌드
  python3 verify.py       # 검증
"""
import html
import json
import os
import re
import shutil
import sys
from datetime import date
from urllib.parse import quote

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
ITEMS_DIR = os.path.join(ROOT, "items")
HUBS_DIR = os.path.join(ROOT, "hubs")

NOW = "2026-12-12"


# ---------------------------------------------------------------- helpers
def load(name):
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as fp:
        return json.load(fp)


CFG = load("site-config.json")
GUIDES = load("guides.json")
ITEMS = load("items.json")
AFF = load("affiliate-links.json")
HUBS = load("hubs.json") if os.path.exists(os.path.join(DATA_DIR, "hubs.json")) else []

SITE = CFG["site"]
TAX = CFG["taxonomy"]
CP = CFG["coupang"]
SHOPS = CFG.get("shops", {})
PROGRAMS = TAX["programs"]
PEOPLE = TAX["people"]
BASE = (SITE.get("domain", "").rstrip("/") + SITE.get("basePath", "").rstrip("/")).strip()

GUIDE_BY_SLUG = {g["slug"]: g for g in GUIDES}
ITEM_BY_SLUG = {i["slug"]: i for i in ITEMS}

WEEKDAY = ["월", "화", "수", "목", "금", "토", "일"]


def esc(text):
    return html.escape(str(text), quote=True)


def e(text):
    return esc(text)


# ---------------------------------------------------------------- v4: 한국어 조사(받침) 판별
# 영문 알파벳 이름의 끝소리 — 받침 종성 번호(0=없음, 8=ㄹ)
_EN_FINAL = {
    "a": 0, "b": 0, "c": 0, "d": 0, "e": 0, "f": 1, "g": 0, "h": 0, "i": 0,
    "j": 0, "k": 0, "l": 8, "m": 1, "n": 1, "o": 0, "p": 0, "q": 0, "r": 8,
    "s": 1, "t": 0, "u": 0, "v": 0, "w": 0, "x": 1, "y": 0, "z": 1,
}
# 숫자 읽기의 받침 — 0영·1일·3삼·6육·7칠·8팔은 받침 있음
_DIGIT_FINAL = {"0": 1, "1": 1, "2": 0, "3": 1, "4": 0,
                "5": 0, "6": 1, "7": 1, "8": 1, "9": 0}
_CLOSERS = {")": "(", "]": "[", "}": "{"}


def last_char(word):
    """조사 판별에 쓸 마지막 글자 — 괄호·따옴표·문장부호는 건너뛴다.
    '디오디(DOD)' → 'D', '카미야(1,920,000원)' → '원'"""
    w = str(word).strip()
    while w:
        ch = w[-1]
        if ch in _CLOSERS:
            i = w.rfind(_CLOSERS[ch])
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


def final_jong(word):
    """마지막 글자의 종성 번호. 한글 0~27, 받침 없으면 0, 판단 불가면 0."""
    ch = last_char(word)
    if not ch:
        return 0
    o = ord(ch)
    if 0xAC00 <= o <= 0xD7A3:
        return (o - 0xAC00) % 28
    if ch.isdigit():
        return _DIGIT_FINAL.get(ch, 0)
    if ch.isascii() and ch.isalpha():
        return _EN_FINAL.get(ch.lower(), 0)
    return 0


def has_batchim(word):
    return final_jong(word) != 0


def josa(word, pair):
    """받침에 맞는 조사를 고른다. josa('전현무','이/가')→'가', josa('아우터','으로/로')→'로'
    pair 는 '받침 있을 때/없을 때' 순서. '으로/로'는 ㄹ 받침도 '로'."""
    if "/" not in pair:
        return pair
    with_b, without_b = [p.strip() for p in pair.split("/", 1)]
    j = final_jong(word)
    if with_b.startswith("으로"):
        return "로" if (j == 0 or j == 8) else "으로"
    return with_b if j else without_b


def jp(word, pair):
    """escape 된 단어 + 조사"""
    return e(word) + josa(word, pair)


# ---------------------------------------------------------------- v4: 금액 표기
def _num(txt):
    """'109,000원' → 109000 (첫 숫자 묶음)"""
    m = re.search(r"[\d][\d,]*", str(txt))
    return int(m.group(0).replace(",", "")) if m else 0


def won_text(n):
    """319000 → '31만 9,000원', 1920000 → '192만 원', 58500 → '5만 8,500원'"""
    try:
        n = int(n)
    except Exception:
        return str(n)
    if n <= 0:
        return "가격 미확인"
    if n >= 10000:
        man, rest = divmod(n, 10000)
        return f"{man}만 원" if rest == 0 else f"{man}만 {rest:,}원"
    return f"{n:,}원"


def band_text(n):
    """109000 → '10만 원대', 67830 → '6만 원대', 9000 → '1만 원 미만'"""
    try:
        n = int(n)
    except Exception:
        return "가격 미확인"
    if n < 10000:
        return "1만 원 미만"
    return f"{n // 10000}만 원대"


def alt_stats(it):
    """대체템 최저가·최고가 (확인 판매가 기준)"""
    nums = [x for x in (_num(a.get("price", "")) for a in it.get("alternatives", [])) if x]
    if not nums:
        return None, None
    return min(nums), max(nums)


def td(label, content, cls=""):
    """ 모바일 카드형 스택용 data-label 이 붙은 표 셀 """
    c = f' class="{cls}"' if cls else ""
    return f'<td{c} data-label="{e(label)}">{content}</td>'


def keyword_slug(text):
    return re.sub(r"[^a-z0-9\-]", "", text.lower())


def absolute(path):
    """canonical·OG·sitemap용 절대 URL (도메인 미설정이면 상대 경로 유지)"""
    if not BASE:
        return path
    return BASE + "/" + path.lstrip("/")


def date_text(iso):
    """2026-12-11 → 2026년 12월 11일 (금)"""
    try:
        y, m, d = [int(x) for x in iso.split("-")]
        return f"{y}년 {m}월 {d}일 ({WEEKDAY[date(y, m, d).weekday()]})"
    except Exception:
        return iso


def date_short(iso):
    try:
        y, m, d = [int(x) for x in iso.split("-")]
        return f"{y}.{m:02d}.{d:02d}"
    except Exception:
        return iso


def program_label(key):
    return PROGRAMS.get(key, key)


def person_label(key):
    return PEOPLE.get(key, key)


def category_label(key):
    return TAX["categories"].get(key, key)


def band_label(key):
    return TAX["bands"].get(key, key)


def situations_text(item):
    labels = TAX["situations"]
    return ", ".join(labels.get(s, s) for s in item.get("situations", []))


def coupang_url(slug, fallback_query=None):
    link = AFF["links"].get(slug, {})
    url = (link.get("coupang") or "").strip()
    if not url:
        q = link.get("query") or fallback_query or ""
        url = AFF.get("fallback", {}).get("coupangSearch", CP["searchUrlTemplate"]).format(q=quote(q))
    if CP["shortLinkHost"] in url:
        return url
    if "lptag=" in url:
        return re.sub(r"lptag=[^&]*", "lptag=" + CP["partnerTag"], url)
    return url + ("&" if "?" in url else "?") + "lptag=" + CP["partnerTag"]


def search_urls(query, coupang_url_override=""):
    """대체템·검색용 링크 (쿠팡 / 네이버 / 무신사)"""
    q = quote(query)
    cp_url = (coupang_url_override or "").strip()
    if cp_url:
        out = [("쿠팡", cp_url)]
    else:
        out = [("쿠팡", coupang_url("__search__", query) if False else
                AFF.get("fallback", {}).get("coupangSearch", CP["searchUrlTemplate"]).format(q=q)
                + ("&" if "?" in AFF.get("fallback", {}).get("coupangSearch", CP["searchUrlTemplate"]).format(q=q) else "?")
                + "lptag=" + CP["partnerTag"])]
    for key in ("naver", "musinsa"):
        tpl = SHOPS.get(key, {}).get("searchTemplate")
        if tpl:
            out.append((SHOPS[key].get("label", key), tpl.format(q=q)))
    return out


def shop_links(slug, fallback_query=None):
    """'다른 구매처' 줄에 쓸 링크 목록 [(label, url)]"""
    link = AFF["links"].get(slug, {})
    q = link.get("query") or fallback_query or ""
    out = []
    for key in ("official", "naver", "musinsa"):
        meta = SHOPS.get(key, {})
        url = (link.get(key) or "").strip()
        if not url and meta.get("searchTemplate") and q:
            url = meta["searchTemplate"].format(q=quote(q))
        if url:
            label = "공식·판매처" if key == "official" else meta.get("label", key)
            out.append((label, url))
    return out


# ---------------------------------------------------------------- v3 helpers
def track_label(it=None, extra=""):
    """GA4 클릭 이벤트 라벨 — 원착장은 브랜드_모델명, 대체템은 브랜드_제품명"""
    if it:
        base = f"{it['original']['brand']}_{it['original']['model']}"
    else:
        base = extra
    return re.sub(r"[\"<>\n\r\t]+", " ", re.sub(r"\s+", " ", str(base))).strip()[:90]


# v5: 제휴 버튼 전용 GA4 이벤트 이름 (data-track 속성 값 = gtag 이벤트 이름)
TRACK_EVENT = {
    "original": "click_original_product",
    "alternative": "click_alternative_product",
}


def track_attr(label, destination, category="original", placement=""):
    """제휴 버튼 클릭 추적 훅 (assets/js/main.js → GA4 click_original_product / click_alternative_product)

    data-track            : gtag('event', …)로 보낼 GA4 이벤트 이름
    data-track-category    : original | alternative (이벤트 이름 계산용 원본 값)
    data-track-placement   : 버튼이 놓인 자리(카드·상단 결론·비교표·본문 하단·모바일 바 …)
    """
    event = TRACK_EVENT.get(category, TRACK_EVENT["original"])
    attrs = (f'data-track="{event}" data-track-category="{e(category)}" data-track-action="click" '
             f'data-track-label="{e(label)}" data-track-destination="{e(destination)}"')
    if placement:
        attrs += f' data-track-placement="{e(placement)}"'
    return attrs


def img_attrs(it):
    """상품 이미지의 원본 비율 — CLS 방지용 width/height"""
    return IMG_SIZES.get(it["slug"], (800, 1000))


IMG_SIZES = {
    "dod-paisley-patchwork-padding": (1000, 1200),
    "kamiya-bandana-down-vest": (867, 1300),
    "leathery-hairy-stripe-knit": (1000, 1200),
    "recto-pocket-crop-jacket": (975, 1300),
    "liberclassy-chenille-blue-shirt": (867, 1300),
    "willy-chavarria-bad-boy-jean": (1000, 1250),
    "wetheroad-vintage-volume-derby": (1000, 1200),
    "lmood-mtt-tweed-blouson-moss": (855, 1300),
    "not4nerd-dyed-stripe-denim-jacket": (1000, 1200),
    "woodman-dyeing-herringbone-blouson": (1000, 1200),
    "nalc-inverness-tweed-coat": (1000, 1000),
    "grds-tote-bag-01": (975, 1300),
    "gentle-monster-atomic-02": (1000, 1000),
    "jacquemus-nike-track-jacket": (975, 1300),
    "beyond-closet-fluid-red-check-shirt": (800, 800),
    "akryl-shaggy-knit-cardigan-blue": (700, 700),
    "superdry-padded-cotton-hunting-jacket-mustard": (480, 640),
}


def side_image(it, root, lazy=True):
    """카드·목록용 상품 썸네일 <img>"""
    w, h = img_attrs(it)
    loading = ' loading="lazy" decoding="async"' if lazy else ' fetchpriority="high" decoding="async"'
    return (f'<img src="{e(root + it["image"])}" alt="{e(it["image_alt"])}" width="{w}" height="{h}"'
            f'{loading}>')


def direct_answer(text):
    """GEO(생성형 검색) 인용용 직답 단락 — 소제목 바로 아래 한 문장"""
    return f'<p class="direct-answer">{text}</p>'


def qa_box(title, pairs):
    """핵심 질문·직답 박스 (dl 구조 — 생성형 검색 인용 최적화)"""
    rows = "".join(
        f'<div class="qa-row"><dt>{e(q)}</dt><dd>{e(a)}</dd></div>' for q, a in pairs
    )
    return (f'<div class="answer-box" aria-label="핵심 질문과 답">\n  <h2>{e(title)}</h2>\n'
            f'  <dl class="qa">{rows}</dl>\n</div>')


def alt_shops_html(slug, fallback_query=None, dark=False, placement="alt_shops"):
    links = shop_links(slug, fallback_query)
    if not links:
        return ""
    it = ITEM_BY_SLUG.get(slug)
    parts = [f'<a href="{e(url)}" target="_blank" rel="noopener sponsored nofollow" '
             f'{track_attr(track_label(it, slug), label, "original", placement)}>{e(label)}</a>'
             for label, url in links]
    return ('<p class="alt-shops"><span class="label">다른 구매처</span>'
            + '<span class="sep">·</span>'.join(parts) + "</p>")


def disclosure_html(dark=True):
    """v4 — 쿠팡 파트너스 단일 고지(네이버 쇼핑 커넥트 등 미사용 고지는 표기하지 않는다)"""
    return (
        '<div class="disclosure" role="note">'
        "<strong>대가성 고지</strong> · " + e(CP["disclosure"]) +
        " 쿠팡 파트너스 링크를 통해 구매가 이루어질 경우 일정액의 수수료를 받을 수 있으며, "
        "구매 가격에는 영향을 주지 않습니다."
        "</div>"
    )


def ad_slot(name, root, key):
    slot = CFG.get("adsense", {}).get("slots", {}).get(key) or ""
    client = CFG.get("adsense", {}).get("client") or ""
    if not slot or not client:
        return f"<!-- 애드센스 슬롯({key}): data/site-config.json의 adsense.client·slots 값을 채우면 이 위치에 자동 삽입됩니다. -->"
    return (
        f'<div class="ad-slot" data-client="{e(client)}" data-slot="{e(slot)}" aria-label="광고">'
        f'<div class="ad-label">ADVERTISEMENT</div><div class="ad-body"></div></div>'
    )


# ---------------------------------------------------------------- head / layout
NAV = [
    ("index.html", "홈", "home"),
    ("index.html#items", "착장 아이템", "items"),
    ("index.html#guides", "프로그램별 가이드", "guides"),
    ("index.html#hubs", "주제별 착장 모음", "hubs"),
    ("about.html", "사이트 소개", "about"),
    ("contact.html", "문의", "contact"),
]


def head(title, desc, path, root, current="", jsonld=None, keywords="", noindex=False, og_type="website",
         og_image=None):
    css = root + "assets/css/style.css"
    fav = root + "assets/img/favicon.svg"
    og = absolute(og_image or SITE["ogImage"])
    canonical = absolute(path)
    parts = [
        "<!DOCTYPE html>",
        '<html lang="ko">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(title)}</title>",
        f'<meta name="description" content="{e(desc)}">',
    ]
    kw = keywords or SITE.get("keywords", "")
    if kw:
        parts.append(f'<meta name="keywords" content="{e(kw)}">')
    parts += [
        f'<meta name="author" content="{e(SITE["author"])}">',
        f'<meta name="robots" content="{"noindex, follow" if noindex else "index, follow, max-image-preview:large"}">',
        f'<link rel="canonical" href="{e(canonical)}">',
        '<meta property="og:type" content="%s">' % og_type,
        f'<meta property="og:site_name" content="{e(SITE["name"])}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:url" content="{e(canonical)}">',
        f'<meta property="og:image" content="{e(og)}">',
        f'<meta property="og:locale" content="{e(SITE["locale"])}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc)}">',
        f'<meta name="twitter:image" content="{e(og)}">',
        '<meta name="theme-color" content="#101d33">',
        f'<link rel="icon" href="{e(fav)}" type="image/svg+xml">',
        f'<link rel="stylesheet" href="{e(css)}">',
    ]
    ver = CFG.get("verification", {})
    if ver.get("googleSiteVerification"):
        parts.append(f'<meta name="google-site-verification" content="{e(ver["googleSiteVerification"])}">')
    if ver.get("naverSiteVerification"):
        parts.append(f'<meta name="naver-site-verification" content="{e(ver["naverSiteVerification"])}">')
    client = CFG.get("adsense", {}).get("client") or ""
    if client:
        parts.append(
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={e(client)}" crossorigin="anonymous"></script>'
        )
    ga = CFG.get("analytics", {}).get("ga4MeasurementId") or ""
    if ga:
        parts.append(
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={e(ga)}"></script>'
            "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
            "window.charcoalNoteGA4='%s';"
            "gtag('js',new Date());gtag('config','%s');</script>" % (e(ga), e(ga))
        )
    if jsonld:
        for block in jsonld:
            parts.append('<script type="application/ld+json">' + json.dumps(block, ensure_ascii=False) + "</script>")
    parts += ["</head>", "<body>"]
    return "\n".join(parts)


def notice_bar(root=""):
    return (
        '<div class="notice-bar"><div class="wrap"><span class="dot" aria-hidden="true"></span>'
        "<p>이 사이트의 상품 링크는 쿠팡 파트너스 활동의 일환으로, 구매 시 일정액의 수수료를 제공받습니다. "
        f'<a href="{e(root)}about.html#policy">수익화·검수 원칙 보기</a></p></div></div>'
    )


def header(root, current=""):
    links = []
    for href, label, key in NAV:
        cur = ' aria-current="page"' if key == current else ""
        links.append(f'<a href="{e(root + href)}"{cur}>{e(label)}</a>')
    logo = root + "assets/img/logo.svg"
    return f"""<header class="site-header">
  <div class="wrap">
    <a class="brand" href="{e(root + 'index.html')}" aria-label="{e(SITE['name'])} 홈">
      <img class="brand-mark" src="{e(logo)}" alt="" width="30" height="30">
      <span class="brand-text"><span class="brand-name">{e(SITE['name'])}</span><span class="brand-en">{e(SITE['nameEn'])}</span></span>
    </a>
    <button class="nav-toggle" type="button" aria-label="메뉴 열기" aria-expanded="false"><span></span></button>
    <nav class="site-nav" aria-label="주요 메뉴">{''.join(links)}</nav>
  </div>
</header>"""


def footer(root):
    hub_links = "".join(
        f'<li><a href="{e(root + "hubs/" + h["slug"] + ".html")}">{e(h["nav_title"])}</a></li>'
        for h in HUBS
    )
    return f"""<footer class="site-footer">
  <div class="wrap">
    <div class="footer-top">
      <div>
        <a class="brand" href="{e(root + 'index.html')}">
          <img class="brand-mark" src="{e(root + 'assets/img/logo.svg')}" alt="" width="30" height="30">
          <span class="brand-text"><span class="brand-name">{e(SITE['name'])}</span><span class="brand-en">{e(SITE['nameEn'])}</span></span>
        </a>
        <p class="footer-about">{e(SITE['tagline'])}.<br>1인 큐레이터가 프로그램·회차·방영일·출연자·브랜드·모델명과 확인된 판매가를 공개된 정보로 직접 정리합니다. 방송 착용 크레딧은 브랜드·소속사 공식 확인 전까지 ‘방송 화면 대조’ 기준이며, 모든 가격은 시점에 따라 달라질 수 있습니다.</p>
      </div>
      <div class="footer-col">
        <h2>콘텐츠</h2>
        <ul>
          <li><a href="{e(root + 'index.html#items')}">착장 아이템 사전</a></li>
          <li><a href="{e(root + 'index.html#guides')}">프로그램별 가이드</a></li>
          <li><a href="{e(root + 'index.html#compare')}">방송 착장 비교표</a></li>
          <li><a href="{e(root + 'about.html')}">검증 기준</a></li>
        </ul>
      </div>
      <div class="footer-col">
        <h2>착장 모음</h2>
        <ul>{hub_links}</ul>
      </div>
      <div class="footer-col">
        <h2>안내</h2>
        <ul>
          <li><a href="{e(root + 'privacy.html')}">개인정보처리방침</a></li>
          <li><a href="{e(root + 'terms.html')}">이용약관</a></li>
          <li><a href="{e(root + 'contact.html')}">문의</a></li>
          <li><a href="{e(root + 'sitemap.xml')}">사이트맵</a></li>
        </ul>
      </div>
    </div>
    {disclosure_html()}
    <div class="footer-legal">
      <span>운영: {e(CFG['legal']['operator'])}</span>
      <span>문의: <a href="mailto:{e(SITE['contactEmail'])}">{e(SITE['contactEmail'])}</a></span>
      <span>{e(CFG['legal']['businessNote'])}</span>
    </div>
    <p class="copyright">© {SITE['startYear']}–2026 {e(SITE['name'])}. 본 사이트의 방송·착장·가격 정보는 공개 자료와 판매처 표기를 바탕으로 1인이 정리한 것으로, 실제 방송 내용·판매 조건과 다를 수 있습니다.</p>
  </div>
</footer>"""


def page_shell(title, desc, path, root, current, body, jsonld=None, keywords="", noindex=False, og_type="website",
               og_image=None, body_class=""):
    doc = "\n".join([
        head(title, desc, path, root, current, jsonld, keywords, noindex, og_type, og_image),
        notice_bar(root),
        header(root, current),
        "<main>",
        body,
        "</main>",
        footer(root),
        f'<script src="{e(root + "assets/js/app.js")}" defer></script>',
        f'<script src="{e(root + "assets/js/main.js")}" defer></script>',
        "</body>",
        "</html>",
        "",
    ])
    if body_class:
        doc = doc.replace("</head>\n<body>", '</head>\n<body class="%s">' % e(body_class), 1)
    return doc


# ---------------------------------------------------------------- cards
GUIDE_ICONS = {
    "outer": "icon-outer.svg", "shoes": "icon-shoes.svg", "bag": "icon-bag.svg",
    "accessory": "icon-wallet.svg", "top": "icon-top.svg", "styling": "icon-styling.svg",
    "bottom": "icon-top.svg", "eyewear": "icon-wallet.svg",
}


def guide_meta(g):
    progs, ppl = set(), set()
    for slug in g.get("items", []):
        it = ITEM_BY_SLUG.get(slug)
        if it:
            progs.add(it["program"])
            ppl.add(it["person"])
    return " ".join(sorted(progs)), " ".join(sorted(ppl))


def guide_card(g, root):
    icon = GUIDE_ICONS.get(g["category"], "icon-google.svg")
    first = ITEM_BY_SLUG.get(g["items"][0]) if g.get("items") else None
    if first and first.get("image"):
        aw, ah = img_attrs(first)
        thumb_img = ('<img class="guide-thumb" src="%s" alt="" width="%d" height="%d" loading="lazy" decoding="async">'
                     % (e(root + first["image"]), aw, ah))
    else:
        thumb_img = '<img src="%s" alt="" width="74" height="74" loading="lazy">' % e(root + "assets/img/" + icon)
    situations = " ".join(g.get("situations", []))
    progs, ppl = guide_meta(g)
    text = " ".join([g["title"], g["nav_title"], g["dek"]] + g.get("keywords", [])
                    + [program_label(p) for p in progs.split()] + [person_label(p) for p in ppl.split()])
    return f"""<a class="guide-card" href="{e(root + 'items/' + g['slug'] + '.html')}"
   data-programs="{e(progs)}" data-people="{e(ppl)}" data-situations="{e(situations)}"
   data-category="{e(g['category'])}" data-band="{e(g['price_band'])}" data-text="{e(text)}">
  <div class="thumb"><span class="cat">{e(category_label(g['category']))}</span>
    {thumb_img}</div>
  <div class="body">
    <h3>{e(g['title'])}</h3>
    <p>{e(g['dek'])}</p>
    <div class="meta"><span>{e(band_label(g['price_band']))}</span><span>{g['read_min']}분 읽기</span><span class="kw">{e(program_label(g['items'] and ITEM_BY_SLUG[g['items'][0]]['program'] or ''))}</span></div>
  </div>
</a>"""


def item_card(it, root, placement="card"):
    situations = " ".join(it.get("situations", []))
    kws = " ".join(it.get("appearance_keywords", []))
    text = " ".join([it["name"], it["headline"], it["summary_line"], program_label(it["program"]),
                     person_label(it["person"]), it["episode"], kws] + it.get("tags", []))
    tags = "".join(f'<span class="tag">{e(t)}</span>' for t in it.get("tags", [])[:3])
    aw, ah = img_attrs(it)
    thumb = ('<a class="card-thumb" href="%s" tabindex="-1" aria-hidden="true">'
             '<img src="%s" alt="" width="%d" height="%d" loading="lazy" decoding="async">'
             '<span class="badge">%s · %s</span></a>'
             % (e(root + "items/" + it["slug"] + ".html"), e(root + it["image"]), aw, ah,
                e(program_label(it["program"])), e(it["episode"])))
    alt_min, _alt_max = alt_stats(it)
    alt_link_label = (f"{band_text(alt_min)} 비슷한 룩 보기" if alt_min and alt_min < _num(it["original"]["price"]) * 0.95
                      else "대체템 비교 보기")
    return f"""<article class="item-card" data-card data-programs="{e(it['program'])}" data-people="{e(it['person'])}"
   data-situations="{e(situations)}" data-category="{e(it['category'])}" data-band="{e(it['price_band'])}" data-text="{e(text)}">
  {thumb}
  <div class="top"><span class="price">{e(it['price_note'])}</span></div>
  <h3><a href="{e(root + 'items/' + it['slug'] + '.html')}">{e(it['name'])}</a></h3>
  <p class="brandline">{e(person_label(it['person']))} · {e(date_short(it['air_date']))} 방송</p>
  <p class="desc">{e(it['summary_line'])}</p>
  <div class="tags">{tags}</div>
  <div class="foot">
    <a class="btn btn-outline" href="{e(root + 'items/' + it['slug'] + '.html')}">착장 정보</a>
    <a class="btn btn-primary" href="{e(coupang_url(it['slug'], it['name']))}" target="_blank" rel="noopener sponsored nofollow" {track_attr(track_label(it), 'coupang', 'original', placement + '_original')}>쿠팡에서 원착장 확인</a>
  </div>
  <a class="card-alt-link" href="{e(root + 'items/' + it['slug'] + '.html')}#alternatives" {track_attr(track_label(it), '내부_대체템', 'alternative', placement + '_alternative')}>{e(alt_link_label)} →</a>
</article>"""


def chips(key, options, total, root, with_label=True):
    out = []
    for value, label in options.items():
        pressed = "true" if value == "all" else "false"
        out.append(
            f'<button type="button" class="chip" data-key="{key}" data-value="{e(value)}" aria-pressed="{pressed}">'
            f'{e(label)}<span class="count" data-count-for="{key}" data-count-value="{e(value)}">{total if value == "all" else ""}</span></button>'
        )
    return "".join(out)


def filterbar():
    total = len(ITEMS)
    return f"""<div class="filterbar" id="filter">
  <div class="wrap">
    <div class="filter-row filter-row-main">
      <div class="search"><input type="search" id="filterSearch" placeholder="예: 페이즐리, 트위드, 셔닐, 전현무" aria-label="착장·아이템 검색"></div>
      <span class="filter-label">프로그램</span>
      <div class="chips chips-scroll">{chips('program', PROGRAMS, total, None)}</div>
      <button class="filter-toggle" type="button" aria-expanded="false" aria-controls="filterMore"><span class="ft-ico" aria-hidden="true">+</span><span class="ft-text">상세 필터 열기</span></button>
    </div>
    <div class="filter-more" id="filterMore">
      <div class="filter-row">
        <span class="filter-label">분류</span>
        <div class="chips chips-scroll">{chips('category', TAX['categories'], total, None)}</div>
      </div>
      <div class="filter-row">
        <span class="filter-label">출연자</span>
        <div class="chips chips-scroll">{chips('person', PEOPLE, total, None)}</div>
      </div>
      <div class="filter-row">
        <span class="filter-label">상황</span>
        <div class="chips chips-scroll">{chips('situation', TAX['situations'], total, None)}</div>
      </div>
      <div class="filter-row">
        <span class="filter-label">가격</span>
        <div class="chips chips-scroll">{chips('band', TAX['bands'], total, None)}</div>
      </div>
    </div>
    <p class="filter-summary" id="filterSummary">착장 아이템 <b>{total}개</b> · 프로그램별 가이드 {len(GUIDES)}편</p>
  </div>
</div>"""


def master_table(root):
    rows = []
    for it in sorted(ITEMS, key=lambda x: (x["air_date"], x["program"]), reverse=True):
        href = root + "items/" + it["slug"] + ".html"
        cp = coupang_url(it["slug"], it["name"])
        tr = track_attr(track_label(it), "coupang", "original", "compare_table")
        rows.append(
            "<tr>"
            + td("착장 아이템", '<a href="%s">%s</a>' % (e(href), e(it["name"])), "cell-name")
            + td("프로그램·회차", "%s %s" % (e(program_label(it["program"])), e(it["episode"])))
            + td("출연자", e(person_label(it["person"])))
            + td("방영일", e(date_short(it["air_date"])))
            + td("확인 판매가", e(it["price_note"]), "num")
            + td("구매처", '<a href="%s" target="_blank" rel="noopener sponsored nofollow" %s>가격 보기</a>' % (e(cp), tr), "num")
            + "</tr>"
        )
    return f"""<div class="table-wrap">
  <table class="cmp">
    <caption>방영일·확인 판매가는 2026년 12월 기준입니다. 프로그램·회차·출연자는 방송 화면과 회차 정보를 대조해 정리했습니다.</caption>
    <thead><tr><th scope="col">착장 아이템</th><th scope="col">프로그램·회차</th><th scope="col">출연자</th><th scope="col">방영일</th><th scope="col">확인 판매가</th><th scope="col">구매처</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
</div>
<p class="table-hint">같은 아이템이라도 원착장 가격과 현재 판매가가 다를 수 있습니다. 상세 페이지의 ‘원착장 정보’와 ‘대체템 비교’를 함께 보세요.</p>"""


# ---------------------------------------------------------------- index
def index_page():
    root = ""
    feat_item = ITEM_BY_SLUG["dod-paisley-patchwork-padding"]
    hero = f"""<section class="hero">
  <div class="wrap">
    <span class="eyebrow">BROADCAST OUTFIT · 3040 MEN</span>
    <h1>방송에 나온 그 옷,<br><em>출연자·브랜드·가격</em>으로 찾습니다</h1>
    <p class="lede">나 혼자 산다·전지적 참견 시점·놀면 뭐하니·런닝맨·미운 우리새끼·놀라운 토요일·핑계고에 나온 3040 남성 출연자의 착장을 프로그램·회차·방영일·브랜드·모델명·확인 판매가로 정리했습니다. 방송 원착장을 확인하고, 다른 방송이나 비슷한 스타일의 가격 부담 적은 대체 상품까지 비교합니다.</p>
    <div class="hero-actions">
      <a class="btn btn-primary" href="{e('items/' + feat_item['slug'] + '.html')}">이번 주 화제 착장: 전현무 파란 패딩 <span class="arrow">→</span></a>
      <a class="btn btn-ghost" href="#items">착장 아이템 {len(ITEMS)}개 보기</a>
    </div>
    <p class="hero-note">원착장 가격과 대체 상품 가격을 같은 표에 놓고 비교합니다. 공식몰·무신사 링크는 각 상세 페이지 아래에 있습니다.</p>
  </div>
</section>"""

    guide_cards = "".join(guide_card(g, root) for g in GUIDES)
    item_cards = "".join(item_card(it, root) for it in sorted(ITEMS, key=lambda x: x["air_date"], reverse=True))
    hub_cards = "".join(hub_card(h, root) for h in HUBS)

    body = f"""{hero}
{filterbar()}
<section class="section" id="items">
  <div class="wrap">
    <div class="section-head">
      <div class="head-row">
        <div>
          <span class="kicker">Items</span>
          <h2>착장 아이템 사전 — {len(ITEMS)}개</h2>
          <p>방송에 나온 순서대로 먼저 보여 드립니다. 프로그램·출연자·상황·분류·가격으로 걸러 보세요. 카드의 ‘쿠팡에서 원착장 확인’은 쿠팡 파트너스 검색 링크이고, 상세 페이지에서 방송 장면·원착장 스펙·대체템 비교표를 볼 수 있습니다.</p>
        </div>
        <a class="btn btn-outline" href="#compare">방송 착장 비교표</a>
      </div>
    </div>
    <div class="grid cols-3" data-empty-trigger>
      {item_cards}
      <div class="empty-state" hidden><b>조건에 맞는 아이템이 없습니다</b>검색어를 줄이거나 필터를 초기화해 보세요.</div>
    </div>
  </div>
</section>

{ad_slot('homeTop', root, 'homeTop')}

<section class="section" id="hubs">
  <div class="wrap">
    <div class="section-head">
      <span class="kicker">Collections</span>
      <h2>주제별 착장 모음</h2>
      <p>출연자·프로그램·예산·분류로 아이템을 다시 묶었습니다. 검색으로 바로 들어오는 분들은 아래 모음 페이지에서 시작하면 빠릅니다.</p>
    </div>
    <div class="grid cols-3">{hub_cards}</div>
  </div>
</section>

<section class="section" id="guides">
  <div class="wrap">
    <div class="section-head">
      <span class="kicker">Guides</span>
      <h2>프로그램별·상황별 가이드</h2>
      <p>한 회차에 여러 착장이 나오면 무엇을 먼저 봐야 할지 헷갈립니다. 프로그램·회차 단위로 묶어 원착장 가격과 대체템을 비교했습니다.</p>
    </div>
    <div class="grid cols-3">
      {guide_cards}
    </div>
  </div>
</section>

<section class="section tight" id="compare">
  <div class="wrap">
    <div class="section-head">
      <span class="kicker">Comparison</span>
      <h2>방송 착장 비교표</h2>
      <p>방영일·출연자·가격만 먼저 보고, 필요한 아이템만 상세 페이지로 이동하는 방식이 가장 빠릅니다.</p>
    </div>
    {master_table(root)}
  </div>
</section>

<section class="section" id="how">
  <div class="wrap">
    <div class="section-head">
      <span class="kicker">How to use</span>
      <h2>이 사이트를 쓰는 순서</h2>
    </div>
    <div class="value-grid">
      <div><h3>1. 프로그램과 회차를 확인합니다</h3><p>기억나는 방송을 고르면 그 회차의 착장만 남습니다. 방영일까지 함께 표기합니다.</p></div>
      <div><h3>2. 원착장 가격을 봅니다</h3><p>같은 회차에서도 5만 원대부터 190만 원대까지 벌어집니다. 먼저 예산을 정하세요.</p></div>
      <div><h3>3. 대체 상품과 비교합니다</h3><p>원착장이 품절이거나 예산을 넘으면, 다른 방송이나 비슷한 스타일의 가격 부담 적은 대체 상품을 확인합니다.</p></div>
    </div>
  </div>
</section>

{ad_slot('homeMid', root, 'homeMid')}

<section class="section tight" id="faq">
  <div class="wrap">
    <div class="section-head">
      <span class="kicker">FAQ</span>
      <h2>자주 묻는 질문</h2>
    </div>
    <div class="faq">
      <details><summary>방송에 나온 브랜드를 어떻게 확인하나요?</summary><div class="answer"><p>방송 화면·공식 클립과 회차 정보를 대조하고, 톺톺(toftof.kr) 같은 방송 착장 정리 DB와 브랜드 판매처의 제품명·색상·가격을 확인해 정리합니다. 브랜드·소속사의 공식 착용 크레딧이 확인되지 않은 경우 ‘방송 화면 대조’ 기준으로 표기합니다.</p></div></details>
      <details><summary>가격은 얼마나 정확한가요?</summary><div class="answer"><p>작성 시점에 판매처에서 확인한 가격을 적고, 확인 날짜를 함께 표시합니다. 시즌오프·프로모션에 따라 달라지므로 구매 전 판매처에서 다시 확인하세요.</p></div></details>
      <details><summary>대체템은 무엇을 기준으로 고르나요?</summary><div class="answer"><p>같은 용도로 쓸 수 있는 카테고리이면서 판매처에서 가격이 확인된 제품을 우선하고, 가능하면 실제 방송에 나온 아이템을 먼저 놓습니다. 원착장과 같은 방송이 아닌 경우도 있으므로, 표의 ‘어디서 확인했나’에 회차와 출연자를 함께 적었습니다. 원단·실루엣이 완전히 같지는 않으므로 ‘같은 용도’ 기준으로 비교하세요.</p></div></details>
      <details><summary>링크를 통해 구매하면 가격이 달라지나요?</summary><div class="answer"><p>아니요. 제휴 링크를 통한 구매 가격은 동일하며, 사이트 운영자는 구매처로부터 일정액의 수수료를 받습니다. 수수료는 순위나 평가에 영향을 주지 않습니다.</p></div></details>
      <details><summary>콘텐츠 오류를 발견하면 어떻게 하나요?</summary><div class="answer"><p>문의 페이지의 이메일로 알려 주시면 확인 후 수정합니다. 수정 이력은 글 하단의 업데이트 날짜에 반영됩니다.</p></div></details>
    </div>
  </div>
</section>"""

    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": SITE["name"],
            "alternateName": SITE["nameEn"],
            "url": absolute("index.html"),
            "description": SITE["description"],
            "inLanguage": "ko-KR",
            "publisher": {"@type": "Organization", "name": CFG["legal"]["operator"]},
        },
        {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": "방송·유튜브 3040 남자 착장 아이템",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": it["name"],
                 "url": absolute("items/" + it["slug"] + ".html")}
                for i, it in enumerate(ITEMS)
            ],
        },
    ]

    return page_shell(
        f"{SITE['name']} — 방송·유튜브에 나온 3040 남자 착장템",
        SITE["description"],
        "index.html", root, "home", body, jsonld,
        keywords=SITE["keywords"],
    )


# ---------------------------------------------------------------- guide page
def render_section(sec):
    out = [f'<h2 id="{e(sec["id"])}">{e(sec["heading"])}</h2>']
    for p in sec.get("body", []):
        out.append(f"<p>{e(p)}</p>")
    if sec.get("bullets"):
        out.append("<ul>" + "".join(f"<li>{e(b)}</li>" for b in sec["bullets"]) + "</ul>")
    if sec.get("table"):
        t = sec["table"]
        head_cells = "".join(f'<th scope="col">{e(c)}</th>' for c in t["columns"])
        rows = "".join(
            "<tr>" + "".join(
                (f'<th scope="row">{e(cell)}</th>' if idx == 0 else td(t["columns"][idx], e(cell)))
                for idx, cell in enumerate(r)
            ) + "</tr>"
            for r in t["rows"]
        )
        cap = f'<caption>{e(t["caption"])}</caption>' if t.get("caption") else ""
        out.append(
            '<div class="table-wrap"><table class="cmp">' + cap +
            f"<thead><tr>{head_cells}</tr></thead><tbody>{rows}</tbody></table></div>"
        )
    return "\n".join(out)


def comparison_table(cmp):
    head_cells = "".join(f'<th scope="col">{e(c)}</th>' for c in cmp["columns"])
    rows = "".join(
        "<tr>" + "".join(
            (f'<th scope="row">{e(cell)}</th>' if idx == 0 else td(cmp["columns"][idx], e(cell)))
            for idx, cell in enumerate(r)
        ) + "</tr>"
        for r in cmp["rows"]
    )
    return (
        '<div class="table-wrap"><table class="cmp">'
        f'<caption>{e(cmp.get("caption", ""))}</caption>'
        f"<thead><tr>{head_cells}</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def guide_fit_table(guide):
    rows = []
    for slug in guide.get("items", []):
        it = ITEM_BY_SLUG.get(slug)
        if not it:
            continue
        for f in it.get("fit", []):
            rows.append((it["name"], f["who"], f["advice"]))
    if not rows:
        return ""
    body = "".join(
        "<tr>" + f'<th scope="row">{e(n)}</th>' + td("체형·상황", e(w)) + td("권장 기준", e(a)) + "</tr>"
        for n, w, a in rows
    )
    first = rows[0]
    answer = direct_answer(
        "%s 착장은 %s 기준으로 고르면 실패가 적습니다. %s" % (e(first[0]), e(first[1]), e(first[2]))
    )
    return (
        '<h2 id="fit-compare">체형·상황별 선택 기준 — 내 체형에는 어떤 아이템이 맞나요?</h2>'
        + answer +
        '<div class="table-wrap"><table class="cmp">'
        '<caption>같은 가이드 안에서도 체형과 착용 상황에 따라 선택이 달라집니다.</caption>'
        '<thead><tr><th scope="col">아이템</th><th scope="col">체형·상황</th><th scope="col">권장 기준</th></tr></thead>'
        f'<tbody>{body}</tbody></table></div>'
    )


def video_block(title, search_query, video_id="", root="", relation="", channel=""):
    if video_id:
        embed = (f'https://www.youtube-nocookie.com/embed/{e(video_id)}?rel=0&modestbranding=1')
        watch = f'https://www.youtube.com/watch?v={e(video_id)}'
        rel_html = f'<span class="vbadge">{e(relation)}</span>' if relation else ""
        ch_html = f'<span class="vchannel">{e(channel)}</span>' if channel else ""
        inner = (
            '<div class="video-frame">'
            f'<iframe src="{embed}" title="{e(title)}" loading="lazy" width="560" height="315" '
            'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture web-share" '
            'allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>'
            '</div>'
            f'<div class="video-meta">{rel_html}<a href="{watch}" target="_blank" rel="noopener nofollow">YouTube에서 보기</a>{ch_html}</div>'
        )
        note = ("이 영상은 방송 본편 장면이 아니라 방송사·제작사가 공개한 공식 예고·클립입니다. "
                "실제 방송 장면과 편집이 다를 수 있고, 영상은 외부(YouTube)에서 재생 시점에만 로드됩니다. "
                "영상 내용은 제작자 의견으로 사이트의 평가와 다를 수 있습니다.")
    else:
        yt = "https://www.youtube.com/results?search_query=" + quote(search_query)
        inner = (
            '<div class="video-search"><p>이 착장이 나온 방송의 공식 예고·클립을 영상으로 먼저 확인해 보세요. '
            '방송사·제작사 클립은 저작권 정책에 따라 공식 영상만 검색 링크로 안내합니다.</p>'
            f'<a class="btn btn-outline" href="{e(yt)}" target="_blank" rel="noopener nofollow">유튜브에서 ‘{e(search_query)}’ 검색</a></div>'
        )
        note = "영상은 방송 본편이 아닌 방송사·제작사 공식 예고·클립만 임베드하며, 없을 때는 검색 링크로 안내합니다. 공식 클립 여부와 화질은 검색 결과에서 확인하세요."
    return f"""<div class="video-block" id="video">
  <h3>영상으로 먼저 보기 — {e(title)}</h3>
  <p class="vsub">사진으로 확인하기 어려운 실루엣·광택·조직은 영상이 빠릅니다.</p>
  {inner}
  <p class="table-hint">{e(note)}</p>
</div>"""


def checklist_block(slug, items):
    lis = "".join(
        f'<li><label><input type="checkbox" value="c{i+1}"><span>{e(text)}</span></label></li>'
        for i, text in enumerate(items)
    )
    return f"""<section class="checklist" data-slug="{e(slug)}" id="checklist" aria-labelledby="checklistTitle">
  <div class="checklist-head">
    <h3 id="checklistTitle">구매 전 체크리스트</h3>
    <span class="checklist-progress">0 / {len(items)} 완료</span>
  </div>
  <ul>{lis}</ul>
  <div class="bar"><i></i></div>
  <p class="table-hint">체크 상태는 이 브라우저에만 저장되며 서버로 전송되지 않습니다.</p>
</section>"""


def faq_block(faqs):
    items = "".join(
        f"<details><summary>{e(f['q'])}</summary><div class=\"answer\"><p>{e(f['a'])}</p></div></details>"
        for f in faqs
    )
    return f'<div class="faq">{items}</div>'


def related_block(guide, root):
    links = []
    for slug in guide.get("related", []):
        g = GUIDE_BY_SLUG.get(slug)
        if not g:
            continue
        links.append(
            f'<a href="{e(root + "items/" + g["slug"] + ".html")}"><span>{e(category_label(g["category"]))}</span>{e(g["nav_title"])}</a>'
        )
    return f'<div class="related">{"".join(links)}</div>'


def guide_page(g):
    root = "../"
    path = "items/" + g["slug"] + ".html"
    first_item = ITEM_BY_SLUG.get(g["items"][0]) if g.get("items") else None
    cta_url = coupang_url(first_item["slug"], first_item["name"]) if first_item else "#"

    toc = "".join(f'<li><a href="#{e(s["id"])}">{e(s["heading"])}</a></li>' for s in g["sections"])
    sections_html = "\n".join(render_section(s) for s in g["sections"])
    summary = "".join(f"<li>{e(s)}</li>" for s in g["summary"])
    item_cards = "".join(item_card(ITEM_BY_SLUG[s], root, "guide_card") for s in g["items"] if s in ITEM_BY_SLUG)
    related_items = "".join(
        f'<a href="{e(root + "items/" + s + ".html")}"><span>아이템</span>{e(ITEM_BY_SLUG[s]["name"])}</a>'
        for s in g["items"] if s in ITEM_BY_SLUG
    )
    progs, ppl = guide_meta(g)
    prog_text = " · ".join(program_label(p) for p in progs.split())
    people_text = " · ".join(person_label(p) for p in ppl.split())
    episodes = " · ".join(dict.fromkeys(
        "%s %s" % (program_label(ITEM_BY_SLUG[s]["program"]), ITEM_BY_SLUG[s]["episode"])
        for s in g["items"] if s in ITEM_BY_SLUG))
    first_alt = (first_item or {}).get("alternatives", [])
    guide_qa = qa_box("이 글의 핵심 답변", [
        ("%s에서 가장 먼저 볼 착장은?" % g["nav_title"],
         ("%s (%s)" % (first_item["name"], first_item["price_note"])) if first_item else "-"),
        ("어느 방송 회차인가요?", episodes or g["nav_title"]),
        ("예산을 낮추려면?",
         ("%s 가격대이며, %s %s(%s) 같은 대체템으로 낮출 수 있습니다."
          % (band_label(g["price_band"]), first_alt[0]["brand"], first_alt[0]["product"], first_alt[0]["price"]))
         if first_alt else "%s 가격대입니다. 아래 대체템 비교표를 참고하세요." % band_label(g["price_band"])),
    ])
    strip_btn = ('<a class="btn btn-primary" href="%s" target="_blank" rel="noopener sponsored nofollow" %s>'
                 '쿠팡에서 원착장 확인하기 <span class="arrow">→</span></a>'
                 % (e(cta_url), track_attr(track_label(first_item, g["slug"]), "coupang", "original", "guide_body_cta")))

    body = f"""<div class="wrap">
  <nav class="breadcrumb" aria-label="위치"><ol>
    <li><a href="{e(root + 'index.html')}">홈</a></li>
    <li><a href="{e(root + 'index.html#guides')}">프로그램별 가이드</a></li>
    <li aria-current="page">{e(g['nav_title'])}</li>
  </ol></nav>

  <header class="article-head">
    <span class="kicker">{e(category_label(g['category']))} · {e(band_label(g['price_band']))} · {e(prog_text)}</span>
    <h1>{e(g['title'])}</h1>
    <p class="dek">{e(g['dek'])}</p>
    <div class="article-meta">
      <span><b>업데이트</b> {e(g['updated'])}</span>
      <span><b>읽는 시간</b> {g['read_min']}분</span>
      <span><b>다룬 착장</b> {len(g['items'])}개</span>
      <span><b>출연자</b> {e(people_text)}</span>
    </div>
  </header>

  <div class="cta-strip">
    {strip_btn}
    <p class="strip-note">원착장 가격은 판매처에 따라 다릅니다. 공식몰·무신사 링크는 글 아래에 있습니다.</p>
  </div>

  <div class="layout-article">
    <article class="article">
      <div class="summary-box">
        <h2>이 글의 결론</h2>
        <ul>{summary}</ul>
        <p class="verdict">{e(g['verdict'])}</p>
      </div>

      {guide_qa}

      {sections_html}

      {guide_fit_table(g)}

      <h2 id="comparison">한눈에 보는 비교표 — 회차별 착장을 어떻게 비교해야 하나요?</h2>
      {direct_answer('%s 기준으로 원착장 가격과 대체템을 같이 놓고 비교하면 판단이 빠릅니다.' % e(g['nav_title']))}
      {comparison_table(g['comparison'])}

      <h2 id="picks">이 가이드의 착장 아이템</h2>
      <p>아래 카드의 가격은 작성 시점 판매처 확인가입니다. 상세 페이지에서 방송 장면과 대체템을 확인하세요.</p>
      <div class="grid cols-3">{item_cards}</div>

      {checklist_block(g['slug'], g['checklist'])}

      <h2 id="faq">자주 묻는 질문</h2>
      {faq_block(g['faq'])}

      <div class="cta-box">
        <h3>가격은 판매처에서 확인하세요</h3>
        <p>표의 가격은 작성 시점 확인가입니다. 오늘의 가격·재고·배송 조건은 연결된 판매처에서 확인하실 수 있습니다.</p>
        {strip_btn}
        {alt_shops_html(first_item['slug'] if first_item else '', first_item['name'] if first_item else '')}
      </div>

      {video_block(g['nav_title'] + ' 공식 예고·클립', g.get('review_search', g['nav_title']), g.get('review_video_id', ''), root, '공식 채널 클립', '')}

      <h2 id="related">함께 보면 좋은 글</h2>
      {related_block(g, root)}
    </article>

    <aside>
      <div class="toc">
        <h2>목차</h2>
        <ol>{toc}</ol>
        <div class="side-cta">
          <a class="btn btn-primary btn-block" href="{e(cta_url)}" target="_blank" rel="noopener sponsored nofollow" {track_attr(track_label(first_item, g['slug']), 'coupang', 'original', 'guide_side_original')}>쿠팡에서 원착장 확인하기</a>
          <a class="btn btn-alt btn-block" href="#comparison" {track_attr(track_label(first_item, g['slug']), '내부_대체템', 'alternative', 'guide_side_alternative')}>대체템 비교표 보기</a>
          <p class="side-note">쿠팡 파트너스 링크 · 구매 가격에는 영향이 없습니다.</p>
        </div>
      </div>
    </aside>
  </div>

  {ad_slot('articleBottom', root, 'articleBottom')}

  <section class="section tight">
    <h2>관련 아이템</h2>
    <div class="related">{related_items}</div>
  </section>
</div>"""

    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": g["title"],
            "description": g["dek"],
            "datePublished": g["updated"],
            "dateModified": g["updated"],
            "author": {"@type": "Organization", "name": SITE["author"]},
            "publisher": {"@type": "Organization", "name": SITE["name"]},
            "mainEntityOfPage": absolute(path),
            "image": absolute(SITE["ogImage"]),
            "articleSection": category_label(g["category"]),
            "keywords": ", ".join(g.get("keywords", [])),
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": absolute("index.html")},
                {"@type": "ListItem", "position": 2, "name": "프로그램별 가이드", "item": absolute("index.html#guides")},
                {"@type": "ListItem", "position": 3, "name": g["nav_title"], "item": absolute(path)},
            ],
        },
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": f["q"],
                 "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                for f in g["faq"]
            ],
        },
    ]

    return page_shell(
        f"{g['title']} | {SITE['name']}",
        g["dek"],
        path, root, "guides", body, jsonld,
        keywords=", ".join(g.get("keywords", [])),
        og_type="article",
        og_image=first_item["image"] if first_item else None,
    )


# ---------------------------------------------------------------- v4: 정적 허브 페이지
def hub_items(h):
    """허브 규칙(person/program/category/max_price/band)에 맞는 아이템 목록"""
    kind, value = h.get("type"), h.get("value")
    if kind == "person":
        items = [it for it in ITEMS if it["person"] == value]
    elif kind == "program":
        items = [it for it in ITEMS if it["program"] == value]
    elif kind == "category":
        items = [it for it in ITEMS if it["category"] == value]
    elif kind == "max_price":
        items = [it for it in ITEMS if it.get("price_krw") and it["price_krw"] <= value]
    elif kind == "band":
        items = [it for it in ITEMS if it["price_band"] == value]
    else:
        items = []
    return sorted(items, key=lambda x: x["air_date"], reverse=True)


def hub_price_range(items):
    prices = [it["price_krw"] for it in items if it.get("price_krw")]
    if not prices:
        return ""
    lo, hi = min(prices), max(prices)
    return won_text(lo) if lo == hi else f"{won_text(lo)}~{won_text(hi)}"


def hub_card(h, root):
    items = hub_items(h)
    return f"""<a class="hub-card" href="{e(root + 'hubs/' + h['slug'] + '.html')}">
  <span class="hub-kicker">{e(h['kicker'])}</span>
  <h3>{e(h['nav_title'])}</h3>
  <p>{e(h['dek'])}</p>
  <span class="hub-meta">{len(items)}벌 · {e(hub_price_range(items))} <span class="arrow">→</span></span>
</a>"""


def hub_page(h):
    root = "../"
    path = "hubs/" + h["slug"] + ".html"
    items = hub_items(h)
    intro = "".join(f"<p>{e(p)}</p>" for p in h.get("intro", []))
    cards = "".join(item_card(it, root, "hub_card") for it in items)

    rows = []
    for it in items:
        alt_min, _ = alt_stats(it)
        rows.append(
            "<tr>"
            + td("아이템", '<a href="%s">%s</a>' % (e(root + "items/" + it["slug"] + ".html"), e(it["name"])), "cell-name")
            + td("방송·회차", "%s %s" % (e(program_label(it["program"])), e(it["episode"])))
            + td("출연자", e(person_label(it["person"])))
            + td("원착장 확인가", e(it["price_note"]), "num")
            + td("대체 상품 최저", e(won_text(alt_min)) if alt_min else "확인 중", "num")
            + td("상세", '<a href="%s">비교표 보기</a>' % e(root + "items/" + it["slug"] + ".html"))
            + "</tr>"
        )
    table = (
        '<div class="table-wrap"><table class="cmp">'
        f'<caption>{e(h["nav_title"])} — 확인 판매가는 2026년 12월 기준입니다.</caption>'
        '<thead><tr><th scope="col">아이템</th><th scope="col">방송·회차</th><th scope="col">출연자</th>'
        '<th scope="col">원착장 확인가</th><th scope="col">대체 상품 최저</th><th scope="col">상세</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )

    faq = "".join(
        f'<details><summary>{e(f["q"])}</summary><div class="answer"><p>{e(f["a"])}</p></div></details>'
        for f in h.get("faq", [])
    )
    others = "".join(
        f'<a href="{e(root + "hubs/" + o["slug"] + ".html")}"><span>{e(o["kicker"])}</span>{e(o["nav_title"])}</a>'
        for o in HUBS if o["slug"] != h["slug"]
    )

    body = f"""<div class="wrap">
  <nav class="breadcrumb" aria-label="위치"><ol>
    <li><a href="{e(root + 'index.html')}">홈</a></li>
    <li><a href="{e(root + 'index.html#hubs')}">주제별 착장 모음</a></li>
    <li aria-current="page">{e(h['nav_title'])}</li>
  </ol></nav>

  <header class="page-head hub-head">
    <span class="kicker">{e(h['kicker'])}</span>
    <h1>{e(h['h1'])}</h1>
    <p>{e(h['dek'])}</p>
    <dl class="hub-stats">
      <div><dt>모은 착장</dt><dd>{len(items)}벌</dd></div>
      <div><dt>원착장 가격</dt><dd>{e(hub_price_range(items))}</dd></div>
      <div><dt>기준일</dt><dd>{e(NOW)}</dd></div>
    </dl>
  </header>

  <div class="prose hub-intro">{intro}</div>

  <section class="section tight">
    <h2>착장 아이템 {len(items)}벌</h2>
    <div class="grid cols-3">{cards}</div>
  </section>

  <section class="section tight">
    <h2>한눈에 보는 비교표</h2>
    {table}
    <p class="table-hint">대체 상품 최저는 확인된 대체 상품 중 가장 낮은 가격입니다. 원단·실루엣이 같지 않으므로 상세 페이지의 ‘차이’를 함께 확인하세요.</p>
  </section>

  <section class="section tight">
    <h2>자주 묻는 질문</h2>
    <div class="faq">{faq}</div>
  </section>

  <section class="section tight">
    <h2>다른 착장 모음</h2>
    <div class="related">{others}</div>
  </section>
</div>"""

    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": h["h1"],
            "description": h["dek"],
            "url": absolute(path),
            "inLanguage": "ko-KR",
            "isPartOf": {"@type": "WebSite", "name": SITE["name"], "url": absolute("index.html")},
            "mainEntity": {
                "@type": "ItemList",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": it["name"],
                     "url": absolute("items/" + it["slug"] + ".html")}
                    for i, it in enumerate(items)
                ],
            },
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": absolute("index.html")},
                {"@type": "ListItem", "position": 2, "name": "주제별 착장 모음", "item": absolute("index.html")},
                {"@type": "ListItem", "position": 3, "name": h["nav_title"], "item": absolute(path)},
            ],
        },
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": f["q"],
                 "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                for f in h.get("faq", [])
            ],
        },
    ]

    return page_shell(
        f"{h['title']} | {SITE['name']}",
        h["dek"],
        path, root, "hubs", body, jsonld,
        keywords=", ".join(h.get("keywords", [])),
        og_type="website",
        og_image=items[0]["image"] if items and items[0].get("image") else None,
    )


# ---------------------------------------------------------------- item page
def broadcast_box(it):
    o = it["original"]
    return f"""<div class="broadcast-box" id="broadcast">
  <h3>방송 정보</h3>
  <dl class="spec-grid">
    <div><dt>프로그램</dt><dd>{e(program_label(it['program']))}</dd></div>
    <div><dt>회차</dt><dd>{e(it['episode'])}</dd></div>
    <div><dt>방영일</dt><dd>{e(date_text(it['air_date']))}</dd></div>
    <div><dt>출연자</dt><dd>{e(person_label(it['person']))}</dd></div>
    <div><dt>착장 장면</dt><dd>{e(it['scene'])}</dd></div>
  </dl>
  <div class="original-box">
    <h3>원착장 정보</h3>
    <dl class="spec-grid">
      <div><dt>브랜드</dt><dd>{e(o['brand'])}</dd></div>
      <div><dt>모델명</dt><dd>{e(o['model'])}</dd></div>
      <div><dt>확인 판매가</dt><dd>{e(o['price'])}</dd></div>
      <div><dt>가격 기준</dt><dd>{e(o['price_note'])}</dd></div>
      <div><dt>판매처</dt><dd>{e(o['where'])}</dd></div>
    </dl>
    <p class="alt-shops"><span class="label">원착장 판매처</span><a href="{e(o['url'])}" target="_blank" rel="noopener sponsored nofollow" {track_attr(track_label(it), '제품 페이지', 'original', 'original_seller')}>제품 페이지 열기</a></p>
  </div>
  <p class="table-hint">브랜드·소속사의 공식 착용 크레딧이 확인되지 않은 경우, 방송 화면과 판매처 제품 정보를 대조한 ‘거의 확실’ 기준으로 표기했습니다.</p>
</div>"""


def keyword_block(it):
    chips_ = "".join(f'<span class="kw-chip">{e(k)}</span>' for k in it.get("appearance_keywords", []))
    return f"""<div class="kw-block">
  <h2>이 옷을 부르는 말</h2>
  <p>브랜드명을 모를 때 시청자가 실제로 검색하는 생김새 키워드입니다. 같은 옷을 다른 이름으로 찾고 있다면 아래 키워드로 검색해 보세요.</p>
  <div class="kw-chips">{chips_}</div>
</div>"""


def alternative_table(it):
    rows = []
    for alt in it.get("alternatives", []):
        links = search_urls(alt["query"], alt.get("coupang", ""))
        alabel = track_label(None, "%s_%s" % (alt["brand"], alt["product"]))
        link_html = "<br>".join(
            '<a href="%s" target="_blank" rel="noopener sponsored nofollow" %s>%s</a>'
            % (e(u), track_attr(alabel, l, "alternative", "alt_table"), e(l))
            for l, u in links
        )
        rows.append(
            "<tr>"
            + '<th scope="row">%s<br><span class="muted small">%s</span></th>' % (e(alt["brand"]), e(alt["product"]))
            + td("가격", e(alt["price"]), "num")
            + td("어디서 확인했나", e(alt["source"]))
            + td("차이", e(alt["note"]))
            + td("가격 확인", link_html, "num")
            + "</tr>"
        )
    alts = it.get("alternatives", [])
    answer = direct_answer(
        "%s의 현실적인 대체템은 %s입니다. %s"
        % (e(it["name"]), e("%s %s(%s)" % (alts[0]["brand"], alts[0]["product"], alts[0]["price"]) if alts else ""),
           e(alts[0]["note"]) if alts else "")
    )
    return f"""<h2 id="alternatives">가성비 대체템 비교 — {e(it['name'])}의 현실적인 대체템은 무엇인가요?</h2>
{answer}
<p>원착장이 예산을 넘거나 품절일 때, 같은 용도로 비교할 수 있는 아이템입니다. 아래 가격은 해당 방송이 나온 시점의 판매처 표기이며, 지금은 달라졌을 수 있습니다.</p>
<div class="table-wrap"><table class="cmp alt-compare">
  <caption>{e(person_label(it['person']))} · {e(program_label(it['program']))} {e(it['episode'])} 대체 아이템 (가격은 확인 시점 기준)</caption>
  <thead><tr><th scope="col">대체 아이템</th><th scope="col">가격</th><th scope="col">어디서 확인했나</th><th scope="col">차이</th><th scope="col">가격 확인</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table></div>
<p class="scroll-hint">표는 좌우로 넘겨서 볼 수 있습니다.</p>
<p class="table-hint">대체템은 원착장과 원단·실루엣이 완전히 같지 않습니다. ‘같은 용도’ 기준으로 비교하고, 구매 전 판매처에서 재고와 가격을 확인하세요.</p>"""


def conclusion_box(it, alt_btn_label):
    """Above the Fold 한 줄 결론 — 원착장 vs 비슷한 룩 + 듀얼 CTA"""
    orig_price = it.get("price_krw") or _num(it["original"]["price"])
    alt_min, alt_max = alt_stats(it)
    cheaper = bool(alt_min and alt_min < orig_price * 0.95)
    alt_cap = "비슷한 룩" if cheaper else "대체템"
    if alt_min:
        alt_val = f"{band_text(alt_min)}부터" if cheaper else band_text(alt_min)
        alt_sub = "%s %s" % (it["alternatives"][0]["brand"], it["alternatives"][0]["product"])
    else:
        alt_val, alt_sub = "확인 중", "대체 상품 가격을 확인하고 있습니다"
    note = it.get("editor_verdict", {}).get("one_line") or it["summary_line"]
    cp = coupang_url(it["slug"], it["name"])
    return f"""<div class="conclusion" id="conclusion" aria-label="한 줄 결론">
  <p class="c-kicker">한 줄 결론 · {e(NOW)} 확인가</p>
  <div class="c-line">
    <span class="c-cell c-orig">
      <span class="c-cap">원착장</span>
      <b>{e(won_text(orig_price))}</b>
      <span class="c-sub">{e(it['original']['brand'])}</span>
    </span>
    <span class="c-vs" aria-hidden="true">vs</span>
    <span class="c-cell c-alt">
      <span class="c-cap">{e(alt_cap)}</span>
      <b>{e(alt_val)}</b>
      <span class="c-sub">{e(alt_sub)}</span>
    </span>
  </div>
  <p class="c-note">{e(note)}</p>
  <div class="c-cta">
    <a class="btn btn-primary" id="ctaOriginal" href="{e(cp)}" target="_blank" rel="noopener sponsored nofollow" {track_attr(track_label(it), 'coupang', 'original', 'conclusion_original')}>쿠팡에서 원착장 확인하기</a>
    <a class="btn btn-alt" id="ctaAlternative" href="#alternatives" {track_attr(track_label(it), '내부_대체템', 'alternative', 'conclusion_alternative')}>{e(alt_btn_label)}</a>
  </div>
</div>"""


def editor_verdict_html(it):
    ev = it.get("editor_verdict") or {}
    if not ev.get("original_for") and not ev.get("alternative_for"):
        return ""
    return f"""<div class="editor-note" id="editor">
  <h3>편집자의 판단 — 원착장 vs 대체템</h3>
  <div class="editor-cols">
    <div class="ed-orig"><span>원착장을 고를 때</span><p>{e(ev.get('original_for', ''))}</p></div>
    <div class="ed-alt"><span>대체템을 고를 때</span><p>{e(ev.get('alternative_for', ''))}</p></div>
  </div>
</div>"""


def buy_block(it, alt_btn_label):
    cp = coupang_url(it["slug"], it["name"])
    return f"""<div class="cta-box" id="buy">
  <h3>{e(it['name'])} — 오늘 가격 확인</h3>
  <p>원착장 확인가는 {e(it['original']['price'])}입니다. 현재 가격은 판매처에 따라 다르니, 아래 두 버튼으로 원착장과 대체 상품을 나눠 확인하세요.</p>
  <div class="c-cta">
    <a class="btn btn-primary" href="{e(cp)}" target="_blank" rel="noopener sponsored nofollow" {track_attr(track_label(it), 'coupang', 'original', 'buy_original')}>쿠팡에서 원착장 확인하기</a>
    <a class="btn btn-alt" href="#alternatives" {track_attr(track_label(it), '내부_대체템', 'alternative', 'buy_alternative')}>{e(alt_btn_label)}</a>
  </div>
  {alt_shops_html(it['slug'], it['name'], placement='buy_alt_shops')}
  <p class="price-note">쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 받을 수 있으며, 구매 가격에는 영향이 없습니다.</p>
</div>"""


def mobile_cta_bar(it, alt_btn_label):
    """모바일 하단 고정 듀얼 CTA — 원착장 / 비슷한 룩"""
    cp = coupang_url(it["slug"], it["name"])
    short_alt = alt_btn_label.replace(" 비슷한 룩 보기", " 비슷한 룩").replace("대체템 비교 보기", "대체템 비교")
    return f"""<div class="mobile-cta" role="group" aria-label="원착장·대체템 바로가기">
  <a class="mc mc-orig" href="{e(cp)}" target="_blank" rel="noopener sponsored nofollow" {track_attr(track_label(it), 'coupang', 'original', 'mobile_bar_original')}>
    <span class="mc-cap">원착장</span><span class="mc-txt">쿠팡에서 확인</span></a>
  <a class="mc mc-alt" href="#alternatives" {track_attr(track_label(it), '내부_대체템', 'alternative', 'mobile_bar_alternative')}>
    <span class="mc-cap">{e(short_alt)}</span><span class="mc-txt">비교표 보기</span></a>
</div>"""


def item_page(it):
    root = "../"
    path = "items/" + it["slug"] + ".html"
    guide = GUIDE_BY_SLUG.get(it["guide"])
    cp = coupang_url(it["slug"], it["name"])
    brand = it["original"]["brand"]
    model = it["original"]["model"]
    alts = it.get("alternatives", [])
    alt0 = alts[0] if alts else None
    fit0 = it["fit"][0] if it.get("fit") else None
    orig_price = it.get("price_krw") or _num(it["original"]["price"])
    alt_min, alt_max = alt_stats(it)
    cheaper = bool(alt_min and alt_min < orig_price * 0.95)
    alt_btn_label = (f"{band_text(alt_min)} 비슷한 룩 보기" if cheaper else "대체템 비교 보기")

    spec_rows = "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in it["specs"].items())
    pros = "".join(f"<li>{e(x)}</li>" for x in it["pros"])
    cons = "".join(f"<li>{e(x)}</li>" for x in it["cons"])
    fit_rows = "".join("<tr><th scope=\"row\">%s</th>%s</tr>" % (e(f['who']), td("권장 기준", e(f['advice']))) for f in it["fit"])

    siblings = [x for x in ITEMS if x["category"] == it["category"] and x["slug"] != it["slug"]]
    sibling_rows = "".join(
        "<tr>"
        + td("아이템", '<a href="%s">%s</a>' % (e(root + "items/" + s["slug"] + ".html"), e(s["name"])), "cell-name")
        + td("방송", "%s %s" % (e(program_label(s["program"])), e(s["episode"])))
        + td("가격", e(s["price_note"]), "num")
        + td("요약", e(s["summary_line"]))
        + "</tr>"
        for s in siblings
    )
    sibling_table = (
        '<div class="table-wrap"><table class="cmp">'
        f'<caption>같은 분류의 다른 방송 착장 ({e(category_label(it["category"]))})</caption>'
        "<thead><tr><th scope=\"col\">아이템</th><th scope=\"col\">방송</th><th scope=\"col\">가격</th><th scope=\"col\">요약</th></tr></thead>"
        f"<tbody>{sibling_rows}</tbody></table></div>"
    ) if siblings else ""

    intro = "".join(f"<p>{e(p)}</p>" for p in it["intro"])
    title = f"{it['name']} — {person_label(it['person'])} {program_label(it['program'])} {it['episode']} 착장 | {SITE['name']}"

    hero = (
        '<figure class="item-hero">'
        + side_image(it, root, lazy=False)
        + '<figcaption>%s · <a href="%s" target="_blank" rel="noopener nofollow" %s>판매처 원본 보기</a></figcaption></figure>'
        % (e(it["image_credit"]), e(it["image_source"]), track_attr(track_label(it), '제품 사진', 'original', 'image_credit'))
    )
    qa_pairs = [
        ("%s%s 어느 브랜드 제품인가요?" % (it["name"], josa(it["name"], "은/는")),
         "%s %s이며, 확인 판매가는 %s입니다." % (brand, model, it["original"]["price"])),
        ("%s%s 입은 게 맞나요?" % (person_label(it["person"]), josa(person_label(it["person"]), "이/가")),
         "네. %s %s %s 방송에서 %s 착용한 장면으로 확인했습니다."
         % (program_label(it["program"]), it["episode"], date_text(it["air_date"]),
            jp(person_label(it["person"]), "이/가"))),
        ("가성비 대체 상품은 무엇인가요?",
         ("%s %s(%s) 등 %d개를 비교했습니다." % (alt0["brand"], alt0["product"], alt0["price"], len(alts))) if alt0
         else "대체 상품 정보를 준비 중입니다."),
    ]
    qa = qa_box("한눈에 답하는 세 가지", qa_pairs)
    brand_q = (
        '<h2 id="brand">%s %s %s에서 착용한 %s%s 어느 브랜드인가요?</h2>'
        % (jp(person_label(it["person"]), "이/가"), e(program_label(it["program"])), e(it["episode"]),
           e(it["name"]), josa(it["name"], "은/는"))
        + direct_answer("%s %s이고, 확인 판매가는 %s입니다(%s). 취급 판매처는 %s입니다."
                        % (e(brand), e(model), e(it["original"]["price"]),
                           e(it["original"]["price_note"]), e(it["original"]["where"])))
    )
    spec_q = (
        '<h2 id="specs">원착장 스펙 요약 — %s %s%s 어떤 제품인가요?</h2>'
        % (e(brand), e(model), josa(model, "은/는"))
        + direct_answer("%s%s %s%s 분류되는 %s 아이템입니다. 핵심 스펙은 아래 표와 같습니다."
                        % (e(model), josa(model, "은/는"), e(category_label(it["category"])),
                           josa(category_label(it["category"]), "으로/로"), e(band_label(it["price_band"]))))
    )
    fit_q = (
        '<h2 id="fit">체형·상황별 선택 기준 — %s%s 어떤 체형·상황에 잘 맞나요?</h2>'
        % (e(it["name"]), josa(it["name"], "은/는"))
        + direct_answer(("%s 기준에 특히 잘 맞습니다. %s" % (e(fit0["who"]), e(fit0["advice"]))) if fit0
                        else "체형과 착용 상황에 따라 권장 기준이 달라집니다.")
    )

    body = f"""<div class="wrap">
  <nav class="breadcrumb" aria-label="위치"><ol>
    <li><a href="{e(root + 'index.html')}">홈</a></li>
    <li><a href="{e(root + 'index.html#items')}">착장 아이템 사전</a></li>
    <li><a href="{e(root + 'index.html#items')}">{e(program_label(it['program']))}</a></li>
    <li><a href="{e(root + 'index.html#items')}">{e(person_label(it['person']))}</a></li>
    <li aria-current="page">{e(it['name'])}</li>
  </ol></nav>

  <header class="article-head">
    <span class="kicker">{e(program_label(it['program']))} {e(it['episode'])} · {e(date_text(it['air_date']))} · {e(person_label(it['person']))} 착장</span>
    <h1>{e(it['headline'])}</h1>
    <p class="dek">{e(it['summary_line'])}</p>
    <div class="article-meta">
      <span><b>확인 판매가</b> {e(it['price_note'])}</span>
      <span><b>브랜드</b> {e(it['original']['brand'])}</span>
      <span><b>분류</b> {e(category_label(it['category']))}</span>
      <span><b>업데이트</b> {NOW}</span>
    </div>
  </header>

  <div class="layout-article">
    <article class="article">
      {conclusion_box(it, alt_btn_label)}

      {hero}

      {qa}

      {alternative_table(it)}

      {editor_verdict_html(it)}

      {buy_block(it, alt_btn_label)}

      <div class="item-intro" id="intro">{intro}</div>

      {keyword_block(it)}

      {brand_q}

      {broadcast_box(it)}

      {spec_q}
      <dl class="spec-grid">{spec_rows}</dl>

      <h2 id="proscons">장점과 단점</h2>
      <div class="grid cols-2">
        <div class="summary-box" style="margin:0">
          <h2>장점</h2><ul>{pros}</ul>
        </div>
        <div class="summary-box" style="margin:0">
          <h2>아쉬운 점</h2><ul>{cons}</ul>
        </div>
      </div>

      {fit_q}
      <div class="table-wrap"><table class="cmp">
        <caption>같은 제품도 체형과 착용 상황에 따라 만족도가 달라집니다.</caption>
        <thead><tr><th scope="col">체형·상황</th><th scope="col">권장 기준</th></tr></thead>
        <tbody>{fit_rows}</tbody></table></div>

      {sibling_table}

      <h2 id="faq">자주 묻는 질문</h2>
      {faq_block(it['faq'])}

      <div class="cta-box">
        <h3>구매 전에 체크리스트로 확인하세요</h3>
        <p>{e(guide['title']) if guide else '관련 가이드'}에서 같은 회차의 다른 착장과 대체템을 함께 볼 수 있습니다.</p>
        {f'<a class="btn btn-primary" href="{e(root + "items/" + guide["slug"] + ".html")}">{e(guide["nav_title"])} 가이드 보기 <span class="arrow">→</span></a>' if guide else ''}
      </div>

      {video_block(it['name'] + ' 공식 예고·클립', it.get('review_search', it['name']), it.get('youtube_id', ''), root, it.get('youtube_relation', ''), it.get('youtube_channel', ''))}
    </article>

    <aside>
      <div class="toc">
        <h2>이 페이지</h2>
        <ol>
          <li><a href="#conclusion">한 줄 결론</a></li>
          <li><a href="#alternatives">대체템 비교</a></li>
          <li><a href="#editor">편집자의 판단</a></li>
          <li><a href="#buy">원착장 가격·구매처</a></li>
          <li><a href="#broadcast">방송 정보</a></li>
          <li><a href="#specs">원착장 스펙</a></li>
          <li><a href="#fit">체형별 기준</a></li>
          <li><a href="#faq">자주 묻는 질문</a></li>
        </ol>
        <div class="side-cta">
          <a class="btn btn-primary btn-block" href="{e(cp)}" target="_blank" rel="noopener sponsored nofollow" {track_attr(track_label(it), 'coupang', 'original', 'item_side_original')}>쿠팡에서 원착장 확인하기</a>
          <a class="btn btn-alt btn-block" href="#alternatives" {track_attr(track_label(it), '내부_대체템', 'alternative', 'item_side_alternative')}>{e(alt_btn_label)}</a>
          <p class="side-note">쿠팡 파트너스 링크 · 구매 가격에는 영향이 없습니다.</p>
        </div>
      </div>
    </aside>
  </div>

  {ad_slot('articleBottom', root, 'articleBottom')}

  <section class="section tight">
    <h2>관련 가이드</h2>
    <div class="related">
      {f'<a href="{e(root + "items/" + guide["slug"] + ".html")}"><span>{e(program_label(ITEM_BY_SLUG[guide["items"][0]]["program"]) if guide["items"] else "")}</span>{e(guide["nav_title"])}</a>' if guide else ''}
      {''.join(f'<a href="{e(root + "items/" + s + ".html")}"><span>아이템</span>{e(ITEM_BY_SLUG[s]["name"])}</a>' for s in (guide['items'] if guide else []) if s in ITEM_BY_SLUG and s != it['slug'])}
    </div>
  </section>
</div>
{mobile_cta_bar(it, alt_btn_label)}"""

    price_num = re.sub(r"[^0-9]", "", it["original"]["price"].split("(")[0])
    product_ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": it["name"],
        "brand": {"@type": "Brand", "name": it["original"]["brand"]},
        "description": it["summary_line"],
        "url": absolute(path),
        "image": absolute(it["image"]),
    }
    if price_num and ("원" in it["original"]["price"]):
        product_ld["offers"] = {
            "@type": "Offer",
            "priceCurrency": "KRW",
            "price": price_num,
            "availability": "https://schema.org/InStock",
            "url": it["original"]["url"],
        }

    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": it["headline"],
            "description": it["summary_line"],
            "datePublished": NOW,
            "dateModified": NOW,
            "author": {"@type": "Person", "name": SITE["author"]},
            "publisher": {"@type": "Organization", "name": SITE["name"]},
            "mainEntityOfPage": absolute(path),
            "image": absolute(it["image"]),
            "articleSection": category_label(it["category"]),
            "keywords": ", ".join([it["name"], program_label(it["program"]), person_label(it["person"])] + it.get("tags", [])),
        },
        product_ld,
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": absolute("index.html")},
                {"@type": "ListItem", "position": 2, "name": "착장 아이템 사전", "item": absolute("index.html#items")},
                {"@type": "ListItem", "position": 3, "name": it["name"], "item": absolute(path)},
            ],
        },
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                for f in it["faq"]
            ],
        },
    ]

    desc = (f"{program_label(it['program'])} {it['episode']}({date_short(it['air_date'])}) {person_label(it['person'])} 착장. "
            f"{it['original']['brand']} {it['original']['model']}, 확인 판매가 {it['original']['price']}. "
            + " ".join(it.get("appearance_keywords", [])[:2]) + " 키워드와 대체 상품 가격 비교를 정리했습니다.")
    return page_shell(
        title, desc, path, root, "items", body, jsonld,
        keywords=", ".join([it["name"], it["original"]["model"], program_label(it["program"]),
                            person_label(it["person"])] + it.get("appearance_keywords", []) + it.get("tags", [])),
        og_type="article",
        og_image=it["image"],
        body_class="has-mobile-cta",
    )


# ---------------------------------------------------------------- static pages
def about_page():
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>{e(SITE['name'])} 소개</h1>
    <p>방송·유튜브에 나온 3040 남자 출연자의 옷과 소품을, 프로그램·회차·방영일·출연자·브랜드·모델명·확인 판매가로 정리하는 사이트입니다. 편집팀이 아니라 <b>1인 큐레이터</b>가 직접 확인하고 씁니다.</p>
  </header>
  <div class="prose">
    <h2>왜 ‘방송 착장’인가</h2>
    <p>옷을 고를 때 가장 먼저 떠오르는 질문은 “저 사람이 입은 그 옷”입니다. 그런데 방송에 나온 옷은 브랜드명이 화면에 나오지 않고, 검색해도 비슷한 무지 제품만 쏟아집니다. {e(SITE['name'])}는 그 간극을 프로그램·회차 단위로 정리해 채웁니다.</p>
    <p>모든 글은 ① 어느 방송 몇 회인지 ② 누가 입었는지 ③ 브랜드와 모델명 ④ 확인된 판매가 ⑤ 같은 용도의 더 저렴한 대체템 순서로 구성합니다.</p>

    <h2>검증 기준 여섯 가지</h2>
    <div class="value-grid">
      <div><h3>1. 회차와 방영일 명시</h3><p>프로그램·회차·방영일을 함께 적어, 다른 회차와 헷갈리지 않게 합니다.</p></div>
      <div><h3>2. 모델명까지</h3><p>브랜드명만 적지 않고 품번·제품명·색상을 확인해 적습니다.</p></div>
      <div><h3>3. 가격은 확인 날짜와 함께</h3><p>판매처에서 확인한 가격과 확인 날짜를 표기합니다. 시즌오프로 달라지면 그 사실을 본문에 씁니다.</p></div>
      <div><h3>4. 대체템을 함께</h3><p>원착장이 190만 원이면 15만 원대 대안을 같은 표에 놓습니다.</p></div>
      <div><h3>5. 확인되지 않은 것은 확인되지 않았다고</h3><p>브랜드·소속사의 공식 착용 크레딧이 없으면 ‘방송 화면 대조’ 기준임을 밝힙니다.</p></div>
      <div><h3>6. 추측 금지</h3><p>회차·모델명·가격을 추정해 쓰지 않습니다. 확인되지 않으면 비워 둡니다.</p></div>
    </div>

    <h2 id="policy">수익화·검수 원칙</h2>
    <p>이 사이트의 수익은 <b>쿠팡 파트너스</b> 하나로만 발생합니다. 상품 링크를 통해 구매가 이루어지면 쿠팡으로부터 일정액의 수수료를 받습니다. 이 수수료는 구매 가격에 영향을 주지 않으며, 순위나 평가를 바꾸지 않습니다. 쿠팡 파트너스 외의 제휴 프로그램은 사용하지 않으며, 해당 대가성 고지도 표기하지 않습니다.</p>
    <p>모든 페이지 상단과 하단에 쿠팡 파트너스 대가성 고지를 표시합니다. 방송·가격 정보는 공개된 자료와 판매처 표기를 바탕으로 1인이 정리하며, 오류를 발견하면 문의를 통해 알려 주시면 확인 후 수정합니다.</p>

    <h2>콘텐츠 제작 방식</h2>
    <p>제품을 직접 구매해 촬영한 리뷰가 아닌 경우, 방송 화면·공식 예고·클립과 회차 정보, 판매처의 제품 정보를 대조해 1인이 직접 정리합니다. ‘직접 사용해 보니’와 같은 표현은 실제 사용 경험이 있을 때만 사용합니다. 방송 영상은 저작권 정책에 따라 직접 임베드하지 않고 검색 링크 또는 공식 영상만 안내합니다.</p>

    <h2>운영 정보</h2>
    <table>
      <tr><th>사이트명</th><td>{e(SITE['name'])} ({e(SITE['nameEn'])})</td></tr>
      <tr><th>다루는 범위</th><td>방송·유튜브에 나온 3040 남성 출연자의 아우터·니트·셔츠·팬츠·신발·가방·안경</td></tr>
      <tr><th>운영</th><td>{e(CFG['legal']['operator'])}</td></tr>
      <tr><th>문의</th><td><a href="mailto:{e(SITE['contactEmail'])}">{e(SITE['contactEmail'])}</a></td></tr>
      <tr><th>최초 공개</th><td>{SITE['startYear']}년</td></tr>
    </table>
    <p class="muted small">본 사이트는 특정 브랜드와 공식 제휴 관계가 아닌 경우가 있으며, 브랜드명·제품명은 방송 착장을 설명하기 위한 표기입니다.</p>
  </div>
</div>"""
    return page_shell("사이트 소개 | " + SITE["name"],
                      "차콜노트의 방송 착장 검증 기준 6가지와 수익화·검수 원칙, 콘텐츠 제작 방식을 안내합니다. 제휴 수수료가 평가에 영향을 주지 않습니다.",
                      "about.html", "", "about", body)


def privacy_page():
    eff = CFG["legal"]["privacyEffectiveDate"]
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>개인정보처리방침</h1>
    <p>시행일 {e(eff)} · {e(SITE['name'])}는 이용자의 개인정보를 최소한으로 수집하고, 수집 목적 범위 안에서만 사용합니다.</p>
  </header>
  <div class="prose">
    <h2>1. 수집하는 개인정보 항목</h2>
    <p>본 사이트는 회원가입 기능이 없으며, 원칙적으로 개인정보를 직접 수집하지 않습니다. 다만 문의 이메일을 보내실 경우 다음 정보가 수집될 수 있습니다.</p>
    <table>
      <tr><th>수집 항목</th><td>이메일 주소, 문의 내용, (이용자가 기재한 경우) 이름</td></tr>
      <tr><th>수집 목적</th><td>문의 응대, 방송·가격 정보 오류 확인 및 정정</td></tr>
      <tr><th>보유 기간</th><td>처리 완료 후 1년, 관계 법령에 별도 규정이 있는 경우 해당 기간</td></tr>
      <tr><th>동의 거부 권리</th><td>동의하지 않으실 수 있으며, 이 경우 문의 응대가 제한될 수 있습니다.</td></tr>
    </table>

    <h2>2. 자동으로 수집되는 정보 (쿠키·로그)</h2>
    <p>사이트는 접속 기록(IP 주소, 브라우저 정보, 방문 페이지, 접속 시간)을 서버 또는 호스팅 사업자(GitHub Pages) 수준에서 처리할 수 있습니다. 이 정보는 보안과 통계 목적으로만 사용되며 개인을 식별하는 데 사용하지 않습니다.</p>
    <p>본 사이트는 이용자의 체크리스트 상태를 브라우저의 localStorage에 저장합니다. 이 값은 서버로 전송되지 않으며, 브라우저 데이터를 삭제하면 함께 삭제됩니다.</p>

    <h2>3. 제3자 광고(구글 애드센스)와 쿠키</h2>
    <p>본 사이트는 구글 애드센스를 통해 광고를 게재할 수 있습니다. 구글을 포함한 제3자 광고 사업자는 쿠키를 사용하여 이용자의 이전 방문 기록에 기반한 광고를 표시할 수 있습니다.</p>
    <ul>
      <li>구글의 광고 쿠키 사용에 대한 자세한 내용은 <a href="https://policies.google.com/technologies/ads?hl=ko" target="_blank" rel="noopener nofollow">구글 광고 정책</a>에서 확인하실 수 있습니다.</li>
      <li>맞춤 광고를 원하지 않으시면 <a href="https://adssettings.google.com/?hl=ko" target="_blank" rel="noopener nofollow">구글 광고 설정</a>에서 광고 개인화를 해제할 수 있습니다.</li>
      <li>브라우저 설정에서 쿠키를 차단할 수 있으며, 이 경우 일부 기능이 제한될 수 있습니다.</li>
    </ul>
    <p>본 사이트는 이용자의 동의 없이 민감한 개인정보를 광고 사업자에게 제공하지 않습니다.</p>

    <h2>4. 제휴 마케팅(쿠팡 파트너스)</h2>
    <p>본 사이트의 일부 링크는 쿠팡 파트너스 활동의 일환으로, 링크를 통해 구매가 이루어지면 운영자가 일정액의 수수료를 받습니다. 제휴 링크를 클릭하면 쿠팡의 쿠키가 설정될 수 있으며, 해당 쿠키는 쿠팡의 개인정보처리방침에 따라 처리됩니다.</p>

    <h2>5. 접속 통계 도구</h2>
    <p>방문 통계를 위해 구글 애널리틱스(GA4)를 사용할 수 있습니다. 이 도구는 쿠키를 통해 익명화된 이용 정보를 수집하며, 개인을 식별하는 정보는 수집하지 않습니다. 통계 수집을 원하지 않으시면 <a href="https://tools.google.com/dlpage/gaoptout?hl=ko" target="_blank" rel="noopener nofollow">구글 애널리틱스 차단</a> 브라우저 부가기능을 설치하실 수 있습니다.</p>

    <h2>6. 개인정보의 제3자 제공</h2>
    <p>본 사이트는 이용자의 개인정보를 제3자에게 제공하지 않습니다. 다만 법령에 따라 수사기관이 요청하는 경우에는 관련 절차에 따릅니다.</p>

    <h2>7. 이용자의 권리</h2>
    <p>이용자는 언제든지 자신의 개인정보 열람·정정·삭제·처리정지를 요구할 수 있습니다. 문의 이메일로 요청하시면 지체 없이 처리합니다.</p>

    <h2>8. 만 14세 미만 아동</h2>
    <p>본 사이트는 만 14세 미만 아동을 대상으로 하지 않으며, 아동의 개인정보를 의도적으로 수집하지 않습니다.</p>

    <h2>9. 개인정보 보호 책임자</h2>
    <table>
      <tr><th>책임자</th><td>{e(CFG['legal']['operator'])}</td></tr>
      <tr><th>연락처</th><td><a href="mailto:{e(SITE['contactEmail'])}">{e(SITE['contactEmail'])}</a></td></tr>
    </table>

    <h2>10. 고지의 의무</h2>
    <p>본 방침의 내용이 변경되는 경우 시행일 최소 7일 전에 사이트를 통해 공지합니다. 시행일: {e(eff)}</p>
  </div>
</div>"""
    return page_shell("개인정보처리방침 | " + SITE["name"],
                      "차콜노트의 개인정보 수집 항목, 쿠키·애드센스 광고, 제휴 마케팅 관련 개인정보 처리 방침입니다.",
                      "privacy.html", "", "", body)


def terms_page():
    eff = CFG["legal"]["termsEffectiveDate"]
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>이용약관</h1>
    <p>시행일 {e(eff)} · 본 약관은 {e(SITE['name'])}(이하 ‘사이트’)의 이용 조건과 책임 범위를 정합니다.</p>
  </header>
  <div class="prose">
    <h2>제1조 (목적)</h2>
    <p>본 약관은 사이트가 제공하는 방송·유튜브 착장 정보와 관련 서비스의 이용 조건 및 절차, 사이트와 이용자의 권리·의무를 규정하는 것을 목적으로 합니다.</p>

    <h2>제2조 (콘텐츠의 성격)</h2>
    <p>사이트의 모든 콘텐츠는 정보 제공을 목적으로 하며, 특정 상품의 구매를 권유하거나 판매를 중개하지 않습니다. 상품의 판매·배송·교환·환불은 해당 구매처의 정책에 따릅니다.</p>
    <p>방송 정보·가격·재고·스펙은 작성 시점의 공개 정보를 바탕으로 하며, 이후 변경될 수 있습니다. 사이트는 표기된 가격과 실제 판매 가격의 차이에 대해 책임지지 않습니다. 방송 착용 사실은 브랜드·소속사의 공식 확인 전까지 ‘방송 화면 대조’ 기준입니다.</p>

    <h2>제3조 (제휴 마케팅 고지)</h2>
    <p>사이트는 쿠팡 파트너스 프로그램에 참여합니다. 제휴 링크를 통해 상품을 구매하시면 사이트 운영자가 쿠팡으로부터 일정액의 수수료를 지급받을 수 있습니다. 이는 구매 가격에 영향을 주지 않습니다.</p>
    <p>사이트는 제휴 수수료를 이유로 특정 상품의 평가를 높이거나 순위를 조정하지 않습니다.</p>

    <h2>제4조 (지식재산권)</h2>
    <p>사이트가 직접 작성한 텍스트, 비교표, 이미지, 로고의 저작권은 사이트 운영자에게 있습니다. 방송 영상·제품 이미지·브랜드 상표는 각 권리자에게 귀속되며, 사이트는 정당한 인용 범위에서만 표기합니다. 무단 복제·배포·2차적 편집은 금지됩니다.</p>

    <h2>제5조 (이용자의 의무)</h2>
    <ul>
      <li>사이트의 콘텐츠를 자동 수집(크롤링)하여 재배포하는 행위</li>
      <li>사이트의 운영을 방해하거나 서버에 과도한 부하를 주는 행위</li>
      <li>허위 사실을 유포하거나 제3자의 권리를 침해하는 행위</li>
    </ul>
    <p>위 행위로 발생한 손해에 대해서는 이용자가 책임을 부담합니다.</p>

    <h2>제6조 (면책)</h2>
    <p>사이트는 콘텐츠의 정확성을 위해 노력하지만, 정보의 완전성이나 최신성을 보증하지 않습니다. 콘텐츠를 신뢰하여 내린 구매 결정과 그 결과는 이용자에게 귀속됩니다.</p>
    <p>사이트는 외부 링크(구매처, 영상 플랫폼 등)의 내용과 서비스에 대해 통제권이 없으며, 해당 사이트에서 발생한 거래·분쟁에 책임지지 않습니다.</p>
    <p>천재지변, 서비스 장애 등 불가항력으로 인한 서비스 중단에 대해서도 책임지지 않습니다.</p>

    <h2>제7조 (약관의 변경)</h2>
    <p>사이트는 필요한 경우 약관을 변경할 수 있으며, 변경 시 시행일 7일 전부터 사이트에 공지합니다. 변경된 약관에 동의하지 않는 경우 사이트 이용을 중단할 수 있습니다.</p>

    <h2>제8조 (준거법 및 분쟁 해결)</h2>
    <p>본 약관은 대한민국 법률에 따르며, 사이트와 이용자 간 분쟁은 상호 협의로 해결합니다. 협의가 이루어지지 않을 경우 관할 법원은 민사소송법에 따릅니다.</p>

    <h2>문의</h2>
    <p>약관과 관련한 문의는 <a href="mailto:{e(SITE['contactEmail'])}">{e(SITE['contactEmail'])}</a>로 보내 주시기 바랍니다.</p>
    <p class="muted small">시행일: {e(eff)}</p>
  </div>
</div>"""
    return page_shell("이용약관 | " + SITE["name"],
                      "차콜노트 이용약관 — 콘텐츠 성격, 제휴 마케팅 고지, 지식재산권, 면책 사항을 안내합니다.",
                      "terms.html", "", "", body)


def contact_page():
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>문의</h1>
    <p>착장 정보 오류 정정, 제휴·광고 문의, 자료 요청을 같은 주소로 받습니다. 답변은 {e(CFG['contact']['responseTime'])} 정도 걸립니다.</p>
  </header>
  <div class="prose">
    <h2>이메일</h2>
    <p style="font-size:20px;font-weight:700"><a href="mailto:{e(SITE['contactEmail'])}">{e(SITE['contactEmail'])}</a></p>
    <p>가능하면 아래 형식으로 보내 주시면 확인이 빠릅니다.</p>
    <div class="note">
      <p><strong>제목</strong> : [문의 유형] 프로그램·회차 또는 페이지 요약</p>
      <p><strong>본문</strong> : 페이지 주소(URL) · 문제가 되는 부분 · 근거 자료(있을 경우)</p>
    </div>

    <h2>문의 유형</h2>
    <table>
      <tr><th>착장 정보 정정</th><td>프로그램·회차·출연자·브랜드·모델명·가격 오류를 알려 주시면 확인 후 수정합니다. 수정 시 글의 업데이트 날짜를 변경합니다.</td></tr>
      <tr><th>브랜드·제작사</th><td>공식 착용 크레딧, 제품 정보 정정, 이미지 사용 관련 문의를 받습니다. 공식 확인 자료가 있으면 ‘정확 일치’로 표기를 바꿉니다.</td></tr>
      <tr><th>제휴·광고</th><td>브랜드·판매처 제휴 제안을 받습니다. 다만 광고비를 받고 평가 내용을 바꾸는 조건은 받지 않습니다.</td></tr>
      <tr><th>개인정보</th><td>열람·정정·삭제 요청은 <a href="privacy.html">개인정보처리방침</a>에 따라 처리합니다.</td></tr>
    </table>

    <h2>답변이 어려운 문의</h2>
    <ul>
      <li>특정 상품의 구매·배송·환불 문의 — 해당 판매처 고객센터로 문의해 주세요.</li>
      <li>방송 영상 원본·다시보기 — 방송사·제작사 공식 채널을 이용해 주세요.</li>
      <li>개별 상품의 재고·최저가 실시간 확인 — 판매처 페이지에서 확인하실 수 있습니다.</li>
    </ul>

    <h2>운영 정보</h2>
    <table>
      <tr><th>운영</th><td>{e(CFG['legal']['operator'])}</td></tr>
      <tr><th>이메일</th><td>{SITE['contactEmail']}</td></tr>
      <tr><th>답변 시간</th><td>{e(CFG['contact']['responseTime'])}</td></tr>
    </table>
    <p class="muted small">{e(CFG['contact']['note'])}</p>
  </div>
</div>"""
    return page_shell("문의 및 제휴 안내 | " + SITE["name"],
                      "착장 정보 정정, 브랜드·제작사 문의, 제휴·광고 문의 안내입니다. 문의 유형과 답변 기간, 이메일 주소를 확인하세요.",
                      "contact.html", "", "contact", body)


def not_found_page():
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>페이지를 찾을 수 없습니다</h1>
    <p>주소가 바뀌었거나 삭제된 페이지입니다. 아래에서 원하는 콘텐츠를 찾아보세요.</p>
  </header>
  <div class="prose">
    <p><a class="btn btn-primary" href="index.html">홈으로 이동</a></p>
    <h2>최근 착장</h2>
    <ul>
      {''.join(f'<li><a href="items/{e(it["slug"])}.html">{e(it["name"])}</a></li>' for it in sorted(ITEMS, key=lambda x: x["air_date"], reverse=True)[:8])}
    </ul>
    <h2>프로그램별 가이드</h2>
    <ul>
      {''.join(f'<li><a href="items/{e(g["slug"])}.html">{e(g["title"])}</a></li>' for g in GUIDES)}
    </ul>
  </div>
</div>"""
    return page_shell("페이지를 찾을 수 없습니다 | " + SITE["name"],
                      "요청하신 페이지를 찾을 수 없습니다. 홈과 최근 착장 목록, 프로그램별 가이드로 이동할 수 있습니다.",
                      "404.html", "", "", body, noindex=True)


def legacy_redirect():
    first = GUIDES[0]["slug"]
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>가이드 페이지가 이동했습니다</h1>
    <p>가이드는 이제 각각의 정적 페이지로 제공됩니다. 잠시 후 이동합니다.</p>
  </header>
  <div class="prose">
    <p><a class="btn btn-primary" href="items/{e(first)}.html">가이드 목록에서 보기</a></p>
  </div>
</div>
<script>
(function () {{
  var m = new URLSearchParams(location.search).get("slug");
  if (!m) return;
  var map = {json.dumps({g["slug"]: "items/" + g["slug"] + ".html" for g in GUIDES}, ensure_ascii=False)};
  if (map[m]) location.replace(map[m]);
}})();
</script>"""
    return page_shell("가이드로 이동 | " + SITE["name"],
                      "가이드 페이지 주소가 변경되었습니다. 새 주소로 자동 이동하며, 이동하지 않으면 목록에서 찾으실 수 있습니다.",
                      "guide.html", "", "", body, noindex=True)


# ---------------------------------------------------------------- seo files
def sitemap():
    urls = [("index.html", "1.0"), ("about.html", "0.6"), ("contact.html", "0.5"),
            ("privacy.html", "0.3"), ("terms.html", "0.3")]
    urls += [("hubs/" + h["slug"] + ".html", "0.9") for h in HUBS]
    urls += [("items/" + g["slug"] + ".html", "0.9") for g in GUIDES]
    urls += [("items/" + it["slug"] + ".html", "0.8") for it in ITEMS]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, prio in urls:
        out.append(
            "  <url>\n"
            f"    <loc>{e(absolute(path))}</loc>\n"
            f"    <lastmod>{NOW}</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n"
            f"    <priority>{prio}</priority>\n"
            "  </url>"
        )
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def robots():
    prefix = SITE.get("basePath", "").rstrip("/")
    lines = ["User-agent: *", "Allow: /", "",
             f"Disallow: {prefix}/guide.html" if prefix else "Disallow: /guide.html", ""]
    if BASE:
        lines += [f"Sitemap: {BASE}/sitemap.xml", ""]
    else:
        lines += ["# site.domain 값을 채우면 사이트맵 주소가 자동으로 생성됩니다.", ""]
    return "\n".join(lines)


def ads_txt():
    v = CFG.get("adsense", {}).get("adsTxt") or ""
    return (v + "\n") if v else ""


# ---------------------------------------------------------------- write
def write(path, content):
    full = os.path.join(ROOT, path)
    if os.path.dirname(full):
        os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fp:
        fp.write(content)
    return full


def clean_generated():
    """이전 빌드의 착장/가이드/허브 HTML 잔여물 제거 (data/*.json 기준으로 새로 쓴다)"""
    keep = {g["slug"] + ".html" for g in GUIDES} | {it["slug"] + ".html" for it in ITEMS}
    removed = []
    if os.path.isdir(ITEMS_DIR):
        for name in sorted(os.listdir(ITEMS_DIR)):
            if name.endswith(".html") and name not in keep:
                os.remove(os.path.join(ITEMS_DIR, name))
                removed.append("items/" + name)
    hub_keep = {h["slug"] + ".html" for h in HUBS}
    if os.path.isdir(HUBS_DIR):
        for name in sorted(os.listdir(HUBS_DIR)):
            if name.endswith(".html") and name not in hub_keep:
                os.remove(os.path.join(HUBS_DIR, name))
                removed.append("hubs/" + name)
    for name in ("index.html", "about.html", "privacy.html", "terms.html", "contact.html",
                 "404.html", "guide.html", "sitemap.xml", "robots.txt", "ads.txt"):
        pass  # 덮어쓴다
    return removed


def main():
    os.makedirs(ITEMS_DIR, exist_ok=True)
    os.makedirs(HUBS_DIR, exist_ok=True)
    removed = clean_generated()
    written = []
    written.append(write("index.html", index_page()))
    for h in HUBS:
        written.append(write("hubs/" + h["slug"] + ".html", hub_page(h)))
    for g in GUIDES:
        written.append(write("items/" + g["slug"] + ".html", guide_page(g)))
    for it in ITEMS:
        written.append(write("items/" + it["slug"] + ".html", item_page(it)))
    written.append(write("about.html", about_page()))
    written.append(write("privacy.html", privacy_page()))
    written.append(write("terms.html", terms_page()))
    written.append(write("contact.html", contact_page()))
    written.append(write("404.html", not_found_page()))
    written.append(write("guide.html", legacy_redirect()))
    written.append(write("sitemap.xml", sitemap()))
    written.append(write("robots.txt", robots()))
    at = ads_txt()
    if at:
        written.append(write("ads.txt", at))

    key = (CFG.get("indexnowKey") or CFG.get("verification", {}).get("indexNowKey") or "").strip()
    if key:
        written.append(write(key + ".txt", key + "\n"))

    print(f"빌드 완료: {len(written)}개 파일 (정리 {len(removed)}개)")
    print(f"  착장 아이템 {len(ITEMS)}개 · 가이드 {len(GUIDES)}편 · 착장 모음 {len(HUBS)}개")
    print(f"  기준 URL: {BASE or '(상대 경로)'}")
    print(f"  출력 위치: {ROOT}")


if __name__ == "__main__":
    main()
