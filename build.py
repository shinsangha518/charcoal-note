#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
차콜노트(CHARCOAL NOTE) 정적 사이트 빌더
=========================================
data/site-config.json · data/guides.json · data/items.json · data/affiliate-links.json
  → index.html, items/*.html, about/privacy/terms/contact.html, 404.html,
    sitemap.xml, robots.txt, guide.html(레거시 리다이렉트)

원칙
- 모든 내부 링크·에셋은 상대 경로. GitHub Pages 프로젝트 경로(/repo/)와
  커스텀 도메인(https://charcoalnote.kr/) 양쪽에서 동작한다.
- 제휴 링크·고지 문구·애드센스 ID·분석 ID는 data/affiliate-links.json 과
  data/site-config.json 한 곳에서만 관리한다.
- 외부 이미지·폰트·스크립트 의존성 없음(애드센스·GA4는 ID 입력 시에만 삽입).

사용법
  python3 build.py        # 빌드
  python3 verify.py       # 검증
"""
import html
import json
import os
import re
import shutil
import sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
ITEMS_DIR = os.path.join(ROOT, "items")

NOW = "2026-12-12"


# ---------------------------------------------------------------- helpers
def load(name):
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as fp:
        return json.load(fp)


CFG = load("site-config.json")
GUIDES = load("guides.json")
ITEMS = load("items.json")
AFF = load("affiliate-links.json")

SITE = CFG["site"]
TAX = CFG["taxonomy"]
CP = CFG["coupang"]
SHOPS = CFG.get("shops", {})
BASE = (SITE.get("domain", "").rstrip("/") + SITE.get("basePath", "").rstrip("/")).strip()

GUIDE_BY_SLUG = {g["slug"]: g for g in GUIDES}
ITEM_BY_SLUG = {i["slug"]: i for i in ITEMS}


def esc(text):
    return html.escape(str(text), quote=True)


def e(text):
    """짧은 별칭"""
    return esc(text)


def keyword_slug(text):
    return re.sub(r"[^a-z0-9\-]", "", text.lower())


def absolute(path):
    """canonical·OG·sitemap용 절대 URL (도메인 미설정이면 상대 경로 유지)"""
    if not BASE:
        return path
    return BASE + "/" + path.lstrip("/")


def coupang_url(slug, fallback_query=None):
    link = AFF["links"].get(slug, {})
    url = (link.get("coupang") or "").strip()
    if not url:
        q = link.get("query") or fallback_query or ""
        url = AFF.get("fallback", {}).get("coupangSearch", CP["searchUrlTemplate"]).format(q=quote(q))
    if CP["shortLinkHost"] in url:
        return url  # 단축 URL에는 lptag가 이미 포함되어 있다
    if "lptag=" in url:
        return re.sub(r"lptag=[^&]*", "lptag=" + CP["partnerTag"], url)
    return url + ("&" if "?" in url else "?") + "lptag=" + CP["partnerTag"]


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
            out.append((meta.get("label", key), url))
    return out


def alt_shops_html(slug, fallback_query=None, dark=False):
    links = shop_links(slug, fallback_query)
    if not links:
        return ""
    parts = []
    for label, url in links:
        parts.append(f'<a href="{e(url)}" target="_blank" rel="noopener sponsored nofollow">{e(label)}</a>')
    return ('<p class="alt-shops"><span class="label">다른 구매처</span>'
            + '<span class="sep">·</span>'.join(parts) + "</p>")


def situations_text(item):
    labels = TAX["situations"]
    return ", ".join(labels.get(s, s) for s in item.get("situations", []))


def category_label(key):
    return TAX["categories"].get(key, key)


def band_label(key):
    return TAX["bands"].get(key, key)


def disclosure_html(dark=True):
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
    ("index.html#guides", "비교 가이드", "guides"),
    ("index.html#items", "아이템 사전", "items"),
    ("about.html", "사이트 소개", "about"),
    ("contact.html", "문의", "contact"),
]


def head(title, desc, path, root, current="", jsonld=None, keywords="", noindex=False, og_type="website"):
    css = root + "assets/css/style.css"
    fav = root + "assets/img/favicon.svg"
    og = absolute(SITE["ogImage"])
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
    # 검색엔진 소유확인 (ID 입력 시 자동 삽입)
    ver = CFG.get("verification", {})
    if ver.get("googleSiteVerification"):
        parts.append(f'<meta name="google-site-verification" content="{e(ver["googleSiteVerification"])}">')
    if ver.get("naverSiteVerification"):
        parts.append(f'<meta name="naver-site-verification" content="{e(ver["naverSiteVerification"])}">')
    # 애드센스 로더
    client = CFG.get("adsense", {}).get("client") or ""
    if client:
        parts.append(
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={e(client)}" crossorigin="anonymous"></script>'
        )
    # GA4
    ga = CFG.get("analytics", {}).get("ga4MeasurementId") or ""
    if ga:
        parts.append(
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={e(ga)}"></script>'
            "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
            "gtag('js',new Date());gtag('config','%s');</script>" % e(ga)
        )
    if jsonld:
        for block in jsonld:
            parts.append('<script type="application/ld+json">' + json.dumps(block, ensure_ascii=False) + "</script>")
    parts += ["</head>", "<body>"]
    return "\n".join(parts)


def notice_bar(root=""):
    return (
        '<div class="notice-bar"><div class="wrap"><span class="dot" aria-hidden="true"></span>'
        "<p>이 사이트의 상품 링크는 쿠팡 파트너스 등 제휴 활동의 일환으로, 구매 시 일정액의 수수료를 제공받습니다. "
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
    return f"""<footer class="site-footer">
  <div class="wrap">
    <div class="footer-top">
      <div>
        <a class="brand" href="{e(root + 'index.html')}">
          <img class="brand-mark" src="{e(root + 'assets/img/logo.svg')}" alt="" width="30" height="30">
          <span class="brand-text"><span class="brand-name">{e(SITE['name'])}</span><span class="brand-en">{e(SITE['nameEn'])}</span></span>
        </a>
        <p class="footer-about">{e(SITE['tagline'])}.<br>스펙과 가격대를 공개된 정보로 비교하고, 구매 전에 확인할 항목을 정리합니다. 모든 가격은 시점에 따라 달라질 수 있습니다.</p>
      </div>
      <div class="footer-col">
        <h2>콘텐츠</h2>
        <ul>
          <li><a href="{e(root + 'index.html#guides')}">비교 가이드</a></li>
          <li><a href="{e(root + 'index.html#items')}">아이템 사전</a></li>
          <li><a href="{e(root + 'index.html#compare')}">핵심 아이템 비교표</a></li>
          <li><a href="{e(root + 'about.html')}">큐레이션 기준</a></li>
        </ul>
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
    <p class="copyright">© {SITE['startYear']}–2026 {e(SITE['name'])}. 본 사이트의 가격·스펙 정보는 공개 자료를 바탕으로 정리한 것으로, 실제 판매 조건과 다를 수 있습니다.</p>
  </div>
</footer>"""


def page_shell(title, desc, path, root, current, body, jsonld=None, keywords="", noindex=False, og_type="website"):
    return "\n".join([
        head(title, desc, path, root, current, jsonld, keywords, noindex, og_type),
        notice_bar(root),
        header(root, current),
        "<main>",
        body,
        "</main>",
        footer(root),
        f'<script src="{e(root + "assets/js/app.js")}" defer></script>',
        "</body>",
        "</html>",
        "",
    ])


# ---------------------------------------------------------------- index
def guide_card(g, root):
    icon = {
        "outer": "icon-outer.svg", "shoes": "icon-shoes.svg", "bag": "icon-bag.svg",
        "accessory": "icon-wallet.svg", "top": "icon-top.svg", "styling": "icon-styling.svg",
    }.get(g["category"], "icon-google.svg")
    situations = " ".join(g.get("situations", []))
    text = " ".join([g["title"], g["nav_title"], g["dek"]] + g.get("keywords", []))
    return f"""<a class="guide-card" href="{e(root + 'items/' + g['slug'] + '.html')}"
   data-card data-situations="{e(situations)}" data-category="{e(g['category'])}" data-band="{e(g['price_band'])}" data-text="{e(text)}">
  <div class="thumb"><span class="cat">{e(category_label(g['category']))}</span>
    <img src="{e(root + 'assets/img/' + icon)}" alt="" width="74" height="74" loading="lazy"></div>
  <div class="body">
    <h3>{e(g['title'])}</h3>
    <p>{e(g['dek'])}</p>
    <div class="meta"><span>{e(band_label(g['price_band']))}</span><span>{g['read_min']}분 읽기</span><span class="kw">{e(g['keywords'][0] if g.get('keywords') else '')}</span></div>
  </div>
</a>"""


def item_card(it, root):
    situations = " ".join(it.get("situations", []))
    text = " ".join([it["name"], it["headline"], it["summary_line"]] + it.get("tags", []))
    tags = "".join(f'<span class="tag">{e(t)}</span>' for t in it.get("tags", [])[:3])
    return f"""<article class="item-card" data-card data-situations="{e(situations)}" data-category="{e(it['category'])}" data-band="{e(it['price_band'])}" data-text="{e(text)}">
  <div class="top"><span class="badge">{e(category_label(it['category']))}</span><span class="price">{e(it['price_note'])}</span></div>
  <h3><a href="{e(root + 'items/' + it['slug'] + '.html')}">{e(it['name'])}</a></h3>
  <p class="brandline">{e(situations_text(it))}</p>
  <p class="desc">{e(it['summary_line'])}</p>
  <div class="tags">{tags}</div>
  <div class="foot">
    <a class="btn btn-outline" href="{e(root + 'items/' + it['slug'] + '.html')}">상세 비교</a>
    <a class="btn btn-primary" href="{e(coupang_url(it['slug'], it['name']))}" target="_blank" rel="noopener sponsored nofollow">최저가 보기</a>
  </div>
</article>"""


def chips(key, options, total, root):
    out = []
    for value, label in options.items():
        pressed = "true" if value == "all" else "false"
        out.append(
            f'<button type="button" class="chip" data-key="{key}" data-value="{e(value)}" aria-pressed="{pressed}">'
            f'{e(label)}<span class="count" data-count-for="{key}" data-count-value="{e(value)}">{total if value == "all" else ""}</span></button>'
        )
    return "".join(out)


def filterbar():
    return f"""<div class="filterbar" id="filter">
  <div class="wrap">
    <div class="filter-row">
      <span class="filter-label">상황</span>
      <div class="chips">{chips('situation', TAX['situations'], len(GUIDES) + len(ITEMS), None)}</div>
    </div>
    <div class="filter-row">
      <span class="filter-label">분류</span>
      <div class="chips">{chips('category', TAX['categories'], len(GUIDES) + len(ITEMS), None)}</div>
      <div class="search"><input type="search" id="filterSearch" placeholder="예: 코트, 로퍼, 지갑" aria-label="콘텐츠 검색"></div>
    </div>
    <div class="filter-row">
      <span class="filter-label">가격</span>
      <div class="chips">{chips('band', TAX['bands'], len(GUIDES) + len(ITEMS), None)}</div>
    </div>
    <p class="filter-summary" id="filterSummary">전체 <b>{len(GUIDES) + len(ITEMS)}개</b> 콘텐츠</p>
  </div>
</div>"""


def master_table(root):
    rows = []
    for it in ITEMS:
        rows.append(
            "<tr>"
            f"<td><a href=\"{e(root + 'items/' + it['slug'] + '.html')}\">{e(it['name'])}</a></td>"
            f"<td>{e(category_label(it['category']))}</td>"
            f"<td class=\"num\">{e(it['price_note'])}</td>"
            f"<td>{e(situations_text(it))}</td>"
            f"<td>{e(it['summary_line'])}</td>"
            f"<td class=\"num\"><a href=\"{e(coupang_url(it['slug'], it['name']))}\" target=\"_blank\" rel=\"noopener sponsored nofollow\">가격 보기</a></td>"
            "</tr>"
        )
    return f"""<div class="table-wrap">
  <table class="cmp">
    <caption>가격은 2026년 12월 기준 일반적인 판매 범위이며, 브랜드·시즌·프로모션에 따라 달라집니다.</caption>
    <thead><tr><th scope="col">아이템</th><th scope="col">분류</th><th scope="col">가격대</th><th scope="col">어울리는 상황</th><th scope="col">한 줄 요약</th><th scope="col">구매처</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
</div>
<p class="table-hint">같은 카테고리 안에서도 용도가 다릅니다. 표의 ‘상세’ 링크에서 스펙과 체형별 기준을 확인하세요.</p>"""


def index_page():
    root = ""
    featured = GUIDE_BY_SLUG["winter-commute-outer"]
    feat_item = ITEM_BY_SLUG["wool-single-coat"]
    hero = f"""<section class="hero">
  <div class="wrap">
    <span class="eyebrow">MEN'S 3040 · CURATION</span>
    <h1>3040 남자의 옷과 소품,<br><em>스펙과 가격</em>으로 비교합니다</h1>
    <p class="lede">출근룩·주말룩·아우터·구두·가방·지갑·시계를 ‘어디에 얼마를 쓸지’ 기준으로 정리했습니다. 광고 문구 대신 비교표와 체형별 선택 기준, 구매 전 체크리스트를 먼저 보여 드립니다.</p>
    <div class="hero-actions">
      <a class="btn btn-primary" href="{e('items/' + featured['slug'] + '.html')}">이번 주 비교: 겨울 출근 아우터 <span class="arrow">→</span></a>
      <a class="btn btn-ghost" href="#guides">전체 가이드 {len(GUIDES)}편</a>
    </div>
    {alt_shops_html(feat_item['slug'], feat_item['name'])}
    <div class="hero-stats">
      <div><b>{len(GUIDES)}</b><span>비교 가이드</span></div>
      <div><b>{len(ITEMS)}</b><span>검토한 아이템</span></div>
      <div><b>6</b><span>카테고리</span></div>
      <div><b>주 3~5회</b><span>업데이트 목표</span></div>
    </div>
  </div>
</section>"""

    guide_cards = "".join(guide_card(g, root) for g in GUIDES)
    item_cards = "".join(item_card(it, root) for it in ITEMS)

    body = f"""{hero}
{filterbar()}
<section class="section" id="guides">
  <div class="wrap">
    <div class="section-head">
      <span class="kicker">Guides</span>
      <h2>상황별 비교 가이드</h2>
      <p>하나를 고르기 전에 ‘무엇을 비교해야 하는지’부터 정리했습니다. 각 글에는 비교표·체형별 기준·구매 체크리스트·FAQ가 들어 있습니다.</p>
    </div>
    <div class="grid cols-3" data-empty-trigger>
      {guide_cards}
      <div class="empty-state" hidden><b>조건에 맞는 가이드가 없습니다</b>필터를 초기화하거나 다른 조건을 선택해 보세요.</div>
    </div>
  </div>
</section>

{ad_slot('homeTop', root, 'homeTop')}

<section class="section" id="items">
  <div class="wrap">
    <div class="section-head">
      <div class="head-row">
        <div>
          <span class="kicker">Items</span>
          <h2>아이템 사전 — {len(ITEMS)}개</h2>
          <p>가격대·상황·분류로 걸러 보세요. 카드의 ‘최저가 보기’는 쿠팡 파트너스 링크이며, 상세 페이지에서 스펙과 체형별 기준을 볼 수 있습니다.</p>
        </div>
        <a class="btn btn-outline" href="#compare">한눈 비교표 보기</a>
      </div>
    </div>
    <div class="grid cols-3" data-empty-trigger>
      {item_cards}
      <div class="empty-state" hidden><b>조건에 맞는 아이템이 없습니다</b>검색어를 줄이거나 필터를 초기화해 보세요.</div>
    </div>
  </div>
</section>

<section class="section tight" id="compare">
  <div class="wrap">
    <div class="section-head">
      <span class="kicker">Comparison</span>
      <h2>핵심 아이템 비교표</h2>
      <p>가격대와 용도만 먼저 보고, 필요한 항목만 상세 페이지로 이동하는 방식이 가장 빠릅니다.</p>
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
      <div><h3>1. 상황을 먼저 고릅니다</h3><p>출근·주말·결혼식·출장 중 하나를 정하면 후보가 3~4개로 줄어듭니다.</p></div>
      <div><h3>2. 비교표로 스펙을 봅니다</h3><p>소재·기장·무게·가격대를 같은 기준으로 비교합니다. 과장된 표현은 쓰지 않습니다.</p></div>
      <div><h3>3. 체크리스트로 확인합니다</h3><p>구매 전 확인 항목을 체크하며 지웁니다. 체크 상태는 브라우저에 저장됩니다.</p></div>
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
      <details><summary>가격 정보는 얼마나 정확한가요?</summary><div class="answer"><p>브랜드와 시즌에 따라 달라지는 범위를 ‘가격대’로 표기합니다. 특정 시점의 최저가를 단정하지 않으며, 실제 가격은 연결된 구매처에서 확인하실 수 있습니다.</p></div></details>
      <details><summary>추천 기준은 무엇인가요?</summary><div class="answer"><p>소재 표기, 실측 스펙, 관리 난이도, 사용 상황 적합도를 기준으로 정리합니다. 특정 브랜드의 광고비를 받고 순위를 정하지 않습니다.</p></div></details>
      <details><summary>링크를 통해 구매하면 가격이 달라지나요?</summary><div class="answer"><p>아니요. 제휴 링크를 통한 구매 가격은 동일하며, 사이트 운영자는 구매처로부터 일정액의 수수료를 받습니다.</p></div></details>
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
            "name": "3040 남자 패션·아이템 비교 가이드",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": g["title"],
                 "url": absolute("items/" + g["slug"] + ".html")}
                for i, g in enumerate(GUIDES)
            ],
        },
    ]

    return page_shell(
        f"{SITE['name']} — 3040 남자 패션·아이템 비교 큐레이션",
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
                (f'<th scope="row">{e(cell)}</th>' if idx == 0 else f"<td>{e(cell)}</td>")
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
            (f'<th scope="row">{e(cell)}</th>' if idx == 0 else f"<td>{e(cell)}</td>")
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
    """가이드 페이지: 참여 아이템의 체형·상황별 선택 기준을 모아 표로 보여 준다."""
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
        f'<tr><th scope="row">{e(n)}</th><td>{e(w)}</td><td>{e(a)}</td></tr>' for n, w, a in rows
    )
    return (
        '<h2 id="fit-compare">체형·상황별 선택 기준</h2>'
        '<div class="table-wrap"><table class="cmp">'
        '<caption>같은 가이드 안에서도 체형과 사용 상황에 따라 선택이 달라집니다.</caption>'
        '<thead><tr><th scope="col">아이템</th><th scope="col">체형·상황</th><th scope="col">권장 기준</th></tr></thead>'
        f'<tbody>{body}</tbody></table></div>'
    )


def video_block(title, search_query, video_id="", root=""):
    if video_id:
        inner = (
            f'<div class="video-frame"><button type="button" class="video-facade" data-video-id="{e(video_id)}" '
            f'data-video-title="{e(title)}" aria-label="리뷰 영상 재생">'
            '<span class="play" aria-hidden="true"></span>'
            f'<span class="vtitle">{e(title)}</span>'
            '<span class="vmeta">클릭하면 YouTube 영상이 재생됩니다 (youtube-nocookie)</span></button></div>'
        )
        note = "영상은 외부(YouTube)에서 제공되며, 재생 시점에만 로드됩니다. 영상 내용은 제작자 의견으로 사이트의 평가와 다를 수 있습니다."
    else:
        yt = "https://www.youtube.com/results?search_query=" + quote(search_query)
        inner = (
            '<div class="video-search"><p>이 제품의 실제 착용·개봉 리뷰를 영상으로 먼저 확인해 보세요. '
            '영상은 제작자마다 평가가 다르므로, 스펙 비교와 함께 보시길 권합니다.</p>'
            f'<a class="btn btn-outline" href="{e(yt)}" target="_blank" rel="noopener nofollow">유튜브에서 ‘{e(search_query)}’ 검색</a></div>'
        )
        note = "리뷰 영상은 사이트에 직접 임베드하지 않고 검색 링크로 안내합니다. 광고·과장이 섞인 영상이 많아, 비교표와 함께 판단하시길 권합니다."
    return f"""<div class="video-block">
  <h3>영상으로 먼저 보기</h3>
  <p class="vsub">스펙표로 확인하기 어려운 실루엣·착용감은 영상이 빠릅니다.</p>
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
    item_cards = "".join(item_card(ITEM_BY_SLUG[s], root) for s in g["items"] if s in ITEM_BY_SLUG)

    related_items = "".join(
        f'<a href="{e(root + "items/" + s + ".html")}"><span>아이템</span>{e(ITEM_BY_SLUG[s]["name"])}</a>'
        for s in g["items"] if s in ITEM_BY_SLUG
    )

    body = f"""<div class="wrap">
  <nav class="breadcrumb" aria-label="위치"><ol>
    <li><a href="{e(root + 'index.html')}">홈</a></li>
    <li><a href="{e(root + 'index.html#guides')}">비교 가이드</a></li>
    <li aria-current="page">{e(g['nav_title'])}</li>
  </ol></nav>

  <header class="article-head">
    <span class="kicker">{e(category_label(g['category']))} · {e(band_label(g['price_band']))}</span>
    <h1>{e(g['title'])}</h1>
    <p class="dek">{e(g['dek'])}</p>
    <div class="article-meta">
      <span><b>업데이트</b> {e(g['updated'])}</span>
      <span><b>읽는 시간</b> {g['read_min']}분</span>
      <span><b>비교 아이템</b> {len(g['items'])}개</span>
      <span><b>대상</b> 30~40대 남성</span>
    </div>
  </header>

  <div class="cta-strip">
    <a class="btn btn-primary" href="{e(cta_url)}" target="_blank" rel="noopener sponsored nofollow">추천 1순위 최저가 확인 <span class="arrow">→</span></a>
    {alt_shops_html(first_item['slug'] if first_item else '', first_item['name'] if first_item else '')}
  </div>

  <div class="layout-article">
    <article class="article">
      <div class="summary-box">
        <h2>이 글의 결론</h2>
        <ul>{summary}</ul>
        <p class="verdict">{e(g['verdict'])}</p>
      </div>

      {sections_html}

      {guide_fit_table(g)}

      <h2 id="comparison">한눈에 보는 비교표</h2>
      {comparison_table(g['comparison'])}

      <h2 id="picks">추천 아이템과 가격대</h2>
      <p>아래 카드의 가격은 시점에 따라 달라집니다. 상세 페이지에서 스펙과 체형별 기준을 확인하세요.</p>
      <div class="grid cols-3">{item_cards}</div>

      {video_block(g['nav_title'] + ' 리뷰', g.get('review_search', g['nav_title']), g.get('review_video_id', ''), root)}

      {checklist_block(g['slug'], g['checklist'])}

      <h2 id="faq">자주 묻는 질문</h2>
      {faq_block(g['faq'])}

      <div class="cta-box">
        <h3>가격은 구매처에서 확인하세요</h3>
        <p>비교표의 가격대는 일반적인 판매 범위입니다. 오늘의 가격·재고·배송 조건은 연결된 구매처에서 확인하실 수 있습니다.</p>
        <a class="btn btn-primary" href="{e(cta_url)}" target="_blank" rel="noopener sponsored nofollow">1순위 아이템 최저가 확인 <span class="arrow">→</span></a>
        {alt_shops_html(first_item['slug'] if first_item else '', first_item['name'] if first_item else '')}
      </div>

      <h2 id="related">함께 보면 좋은 글</h2>
      {related_block(g, root)}
    </article>

    <aside>
      <div class="toc">
        <h2>목차</h2>
        <ol>{toc}</ol>
        <div class="side-cta">
          <a class="btn btn-primary btn-block" href="{e(cta_url)}" target="_blank" rel="noopener sponsored nofollow">추천 1순위 가격 보기</a>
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
                {"@type": "ListItem", "position": 2, "name": "비교 가이드", "item": absolute("index.html#guides")},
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
    )


# ---------------------------------------------------------------- item page
def item_page(it):
    root = "../"
    path = "items/" + it["slug"] + ".html"
    guide = GUIDE_BY_SLUG.get(it["guide"])
    cp = coupang_url(it["slug"], it["name"])

    spec_rows = "".join(
        f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in it["specs"].items()
    )
    pros = "".join(f"<li>{e(x)}</li>" for x in it["pros"])
    cons = "".join(f"<li>{e(x)}</li>" for x in it["cons"])
    fit_rows = "".join(f"<tr><th scope=\"row\">{e(f['who'])}</th><td>{e(f['advice'])}</td></tr>" for f in it["fit"])

    siblings = [x for x in ITEMS if x["category"] == it["category"] and x["slug"] != it["slug"]]
    sibling_rows = "".join(
        "<tr>"
        f'<td><a href="{e(root + "items/" + s["slug"] + ".html")}">{e(s["name"])}</a></td>'
        f'<td class="num">{e(s["price_note"])}</td>'
        f'<td>{e(situations_text(s))}</td>'
        f'<td>{e(s["summary_line"])}</td>'
        "</tr>"
        for s in siblings
    )
    sibling_table = (
        '<div class="table-wrap"><table class="cmp">'
        f'<caption>같은 분류의 다른 선택지 ({e(category_label(it["category"]))})</caption>'
        "<thead><tr><th scope=\"col\">아이템</th><th scope=\"col\">가격대</th><th scope=\"col\">상황</th><th scope=\"col\">요약</th></tr></thead>"
        f"<tbody>{sibling_rows}</tbody></table></div>"
    ) if siblings else ""

    intro = "".join(f"<p>{e(p)}</p>" for p in it["intro"])

    body = f"""<div class="wrap">
  <nav class="breadcrumb" aria-label="위치"><ol>
    <li><a href="{e(root + 'index.html')}">홈</a></li>
    <li><a href="{e(root + 'index.html#items')}">아이템 사전</a></li>
    <li><a href="{e(root + 'index.html#items')}">{e(category_label(it['category']))}</a></li>
    <li aria-current="page">{e(it['name'])}</li>
  </ol></nav>

  <header class="article-head">
    <span class="kicker">{e(category_label(it['category']))} · {e(band_label(it['price_band']))} · {e(situations_text(it))}</span>
    <h1>{e(it['headline'])}</h1>
    <p class="dek">{e(it['summary_line'])}</p>
    <div class="article-meta">
      <span><b>가격대</b> {e(it['price_note'])}</span>
      <span><b>대표 브랜드 예시</b> {e(' · '.join(it['brand_examples'][:4]))}</span>
      <span><b>업데이트</b> {NOW}</span>
    </div>
  </header>

  <div class="layout-article">
    <article class="article">
      <div class="cta-box" id="buy">
        <h3>{e(it['name'])} — 오늘 가격 확인</h3>
        <p>{e(it['summary_line'])} 가격은 2026년 12월 기준 {e(it['price_note'])} 범위이며, 프로모션에 따라 달라집니다.</p>
        <a class="btn btn-primary btn-block" href="{e(cp)}" target="_blank" rel="noopener sponsored nofollow">쿠팡에서 최저가 확인 <span class="arrow">→</span></a>
        {alt_shops_html(it['slug'], it['name'])}
        <p class="price-note">쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 받을 수 있으며, 구매 가격에는 영향이 없습니다.</p>
      </div>

      {intro}

      <h2 id="specs">스펙 요약</h2>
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

      <h2 id="fit">체형·상황별 선택 기준</h2>
      <div class="table-wrap"><table class="cmp">
        <caption>같은 제품도 체형과 사용 상황에 따라 만족도가 달라집니다.</caption>
        <thead><tr><th scope="col">체형·상황</th><th scope="col">권장 기준</th></tr></thead>
        <tbody>{fit_rows}</tbody></table></div>

      {sibling_table}

      {video_block(it['name'] + ' 리뷰', it.get('review_search', it['name']), it.get('review_video_id', ''), root)}

      <h2 id="faq">자주 묻는 질문</h2>
      {faq_block(it['faq'])}

      <div class="cta-box">
        <h3>구매 전에 체크리스트로 확인하세요</h3>
        <p>{e(guide['title']) if guide else '관련 가이드'}에서 비교표와 체크리스트를 함께 볼 수 있습니다.</p>
        {f'<a class="btn btn-primary" href="{e(root + "items/" + guide["slug"] + ".html")}">{e(guide["nav_title"])} 가이드 보기 <span class="arrow">→</span></a>' if guide else ''}
      </div>
    </article>

    <aside>
      <div class="toc">
        <h2>이 페이지</h2>
        <ol>
          <li><a href="#buy">가격·구매처</a></li>
          <li><a href="#specs">스펙 요약</a></li>
          <li><a href="#proscons">장점과 단점</a></li>
          <li><a href="#fit">체형별 기준</a></li>
          <li><a href="#faq">자주 묻는 질문</a></li>
        </ol>
        <div class="side-cta">
          <a class="btn btn-primary btn-block" href="{e(cp)}" target="_blank" rel="noopener sponsored nofollow">최저가 확인</a>
          <p class="side-note">쿠팡 파트너스 링크 · 구매 가격에는 영향이 없습니다.</p>
        </div>
      </div>
    </aside>
  </div>

  {ad_slot('articleBottom', root, 'articleBottom')}

  <section class="section tight">
    <h2>관련 가이드</h2>
    <div class="related">
      {f'<a href="{e(root + "items/" + guide["slug"] + ".html")}"><span>{e(category_label(guide["category"]))}</span>{e(guide["nav_title"])}</a>' if guide else ''}
      {''.join(f'<a href="{e(root + "items/" + s + ".html")}"><span>아이템</span>{e(ITEM_BY_SLUG[s]["name"])}</a>' for s in (guide['items'] if guide else []) if s in ITEM_BY_SLUG and s != it['slug'])}
    </div>
  </section>
</div>"""

    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": it["headline"],
            "description": it["summary_line"],
            "datePublished": NOW,
            "dateModified": NOW,
            "author": {"@type": "Organization", "name": SITE["author"]},
            "publisher": {"@type": "Organization", "name": SITE["name"]},
            "mainEntityOfPage": absolute(path),
            "image": absolute(SITE["ogImage"]),
            "articleSection": category_label(it["category"]),
            "keywords": ", ".join([it["name"]] + it.get("tags", [])),
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": absolute("index.html")},
                {"@type": "ListItem", "position": 2, "name": "아이템 사전", "item": absolute("index.html#items")},
                {"@type": "ListItem", "position": 3, "name": it["name"], "item": absolute(path)},
            ],
        },
    ]
    if it.get("faq"):
        jsonld.append({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                for f in it["faq"]
            ],
        })

    title = f"{it['name']} 추천·비교 — {it['headline'].split('—')[-1].strip()} | {SITE['name']}"
    return page_shell(
        title,
        f"{it['summary_line']} 가격대 {it['price_note']}, {situations_text(it)}용. 스펙·체형별 기준·구매 체크리스트와 FAQ를 정리했습니다.",
        path, root, "items", body, jsonld,
        keywords=", ".join([it["name"]] + it.get("tags", []) + it.get("brand_examples", [])),
        og_type="article",
    )


# ---------------------------------------------------------------- static pages
def about_page():
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>{e(SITE['name'])} 소개</h1>
    <p>3040 남성이 옷과 소품을 살 때 ‘무엇을 비교해야 하는지’를 먼저 정리하는 사이트입니다. 광고 문구보다 스펙과 사용 조건을 앞세웁니다.</p>
  </header>
  <div class="prose">
    <h2>왜 이 사이트를 만들었나</h2>
    <p>30~40대 남자의 옷은 선택지가 많지 않습니다. 온라인에는 비슷한 상품이 수백 개씩 올라오지만, 정작 ‘내 체형에 맞는 기장은 얼마인지’, ‘울 함량 50%와 70%가 어떤 차이를 만드는지’를 설명하는 글은 드뭅니다. {e(SITE['name'])}는 그 빈자리를 비교표와 체크리스트로 채웁니다.</p>
    <p>모든 글은 ① 실제로 검색되는 질문에서 출발하고 ② 같은 기준으로 여러 제품을 나란히 놓고 ③ 구매 전에 확인할 항목을 체크리스트로 남기는 순서로 작성합니다.</p>

    <h2>큐레이션 기준 다섯 가지</h2>
    <div class="value-grid">
      <div><h3>1. 같은 기준으로 비교</h3><p>소재·기장·무게·관리 난이도를 동일한 항목으로 비교합니다.</p></div>
      <div><h3>2. 가격은 범위로</h3><p>특정 시점의 최저가를 단정하지 않고, 현실적인 판매 범위를 표기합니다.</p></div>
      <div><h3>3. 체형별 기준 제시</h3><p>어깨·키·발볼 등 실제로 문제가 되는 지점을 숫자로 안내합니다.</p></div>
      <div><h3>4. 단점도 기록</h3><p>모든 제품에는 아쉬운 점이 있습니다. 장점만 나열하지 않습니다.</p></div>
      <div><h3>5. 광고와 평가 분리</h3><p>제휴 수수료가 순위에 영향을 주지 않습니다.</p></div>
      <div><h3>6. 업데이트 명시</h3><p>글마다 최종 업데이트 날짜를 표시하고, 계절 상품은 시즌마다 점검합니다.</p></div>
    </div>

    <h2 id="policy">수익화·검수 원칙</h2>
    <p>이 사이트는 두 가지 방식으로 운영됩니다. 첫째, 쿠팡 파트너스 등 제휴 마케팅입니다. 상품 링크를 통해 구매가 이루어지면 구매처로부터 일정액의 수수료를 받습니다. 이 수수료는 구매 가격에 영향을 주지 않으며, 순위나 평가를 바꾸지 않습니다. 둘째, 구글 애드센스를 통한 디스플레이 광고입니다. 광고는 콘텐츠와 분리되어 표시되며, 광고주가 콘텐츠 내용에 관여하지 않습니다.</p>
    <p>모든 제휴 링크에는 대가성 고지 문구를 페이지 상단과 하단에 표시합니다. 가격·스펙은 공개된 판매 정보를 바탕으로 정리하며, 오류를 발견하면 문의를 통해 알려 주시면 확인 후 수정합니다.</p>

    <h2>콘텐츠 제작 방식</h2>
    <p>제품을 직접 구매해 촬영한 리뷰가 아닌 경우, 공개된 스펙·판매 정보·제조사 자료를 비교해 정리합니다. ‘직접 사용해 보니’와 같은 표현은 실제 사용 경험이 있을 때만 사용합니다. 영상 리뷰는 외부 제작자의 것으로, 사이트 평가와 다를 수 있음을 명시합니다.</p>

    <h2>운영 정보</h2>
    <table>
      <tr><th>사이트명</th><td>{e(SITE['name'])} ({e(SITE['nameEn'])})</td></tr>
      <tr><th>다루는 범위</th><td>출근룩·주말룩·아우터·구두·가방·지갑·시계·스타일링</td></tr>
      <tr><th>운영</th><td>{e(CFG['legal']['operator'])}</td></tr>
      <tr><th>문의</th><td><a href="mailto:{e(SITE['contactEmail'])}">{e(SITE['contactEmail'])}</a></td></tr>
      <tr><th>최초 공개</th><td>{SITE['startYear']}년</td></tr>
    </table>
    <p class="muted small">본 사이트는 특정 브랜드와 공식 제휴 관계가 아닌 경우가 있으며, 브랜드명은 비교를 위한 예시로만 표기합니다.</p>
  </div>
</div>"""
    return page_shell("사이트 소개 | " + SITE["name"],
                      "차콜노트의 큐레이션 기준 6가지와 수익화·검수 원칙, 콘텐츠 제작 방식을 안내합니다. 제휴 수수료가 평가에 영향을 주지 않습니다.",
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
      <tr><th>수집 목적</th><td>문의 응대, 콘텐츠 오류 확인 및 정정</td></tr>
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
    <p>본 약관은 사이트가 제공하는 패션·아이템 비교 정보와 관련 서비스의 이용 조건 및 절차, 사이트와 이용자의 권리·의무를 규정하는 것을 목적으로 합니다.</p>

    <h2>제2조 (콘텐츠의 성격)</h2>
    <p>사이트의 모든 콘텐츠는 정보 제공을 목적으로 하며, 특정 상품의 구매를 권유하거나 판매를 중개하지 않습니다. 상품의 판매·배송·교환·환불은 해당 구매처의 정책에 따릅니다.</p>
    <p>가격·재고·스펙은 작성 시점의 공개 정보를 바탕으로 하며, 이후 변경될 수 있습니다. 사이트는 표기된 가격과 실제 판매 가격의 차이에 대해 책임지지 않습니다.</p>

    <h2>제3조 (제휴 마케팅 고지)</h2>
    <p>사이트는 쿠팡 파트너스 등 제휴 마케팅 프로그램에 참여합니다. 제휴 링크를 통해 상품을 구매하시면 사이트 운영자가 구매처로부터 일정액의 수수료를 지급받을 수 있습니다. 이는 구매 가격에 영향을 주지 않습니다.</p>
    <p>사이트는 제휴 수수료를 이유로 특정 상품의 평가를 높이거나 순위를 조정하지 않습니다.</p>

    <h2>제4조 (지식재산권)</h2>
    <p>사이트가 직접 작성한 텍스트, 비교표, 이미지, 로고의 저작권은 사이트 운영자에게 있습니다. 출처를 표시한 인용은 허용되나, 무단 복제·배포·2차적 편집은 금지됩니다. 상품 이미지와 브랜드 상표는 각 권리자에게 귀속됩니다.</p>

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
    <p>콘텐츠 오류 정정, 제휴·광고 문의, 자료 요청을 같은 주소로 받습니다. 답변은 {e(CFG['contact']['responseTime'])} 정도 걸립니다.</p>
  </header>
  <div class="prose">
    <h2>이메일</h2>
    <p style="font-size:20px;font-weight:700"><a href="mailto:{e(SITE['contactEmail'])}">{e(SITE['contactEmail'])}</a></p>
    <p>가능하면 아래 형식으로 보내 주시면 확인이 빠릅니다.</p>
    <div class="note">
      <p><strong>제목</strong> : [문의 유형] 내용 요약</p>
      <p><strong>본문</strong> : 페이지 주소(URL) · 문제가 되는 부분 · 요청 사항</p>
    </div>

    <h2>문의 유형</h2>
    <table>
      <tr><th>콘텐츠 정정</th><td>가격·스펙·표현 오류를 알려 주시면 확인 후 수정합니다. 수정 시 글의 업데이트 날짜를 변경합니다.</td></tr>
      <tr><th>제휴·광고</th><td>브랜드·판매처 제휴 제안을 받습니다. 다만 광고비를 받고 평가 내용을 바꾸는 조건은 받지 않습니다.</td></tr>
      <tr><th>자료 요청</th><td>비교표 이미지, 데이터 정리본 요청은 검토 후 제공합니다.</td></tr>
      <tr><th>개인정보</th><td>열람·정정·삭제 요청은 <a href="privacy.html">개인정보처리방침</a>에 따라 처리합니다.</td></tr>
    </table>

    <h2>답변이 어려운 문의</h2>
    <ul>
      <li>특정 상품의 구매·배송·환불 문의 — 해당 판매처 고객센터로 문의해 주세요.</li>
      <li>의학적·법률적 판단이 필요한 내용 — 사이트는 해당 분야의 조언을 제공하지 않습니다.</li>
      <li>개별 상품의 재고·최저가 실시간 확인 — 구매처 페이지에서 확인하실 수 있습니다.</li>
    </ul>

    <h2>운영 정보</h2>
    <table>
      <tr><th>운영</th><td>{e(CFG['legal']['operator'])}</td></tr>
      <tr><th>이메일</th><td>{e(SITE['contactEmail'])}</td></tr>
      <tr><th>답변 시간</th><td>{e(CFG['contact']['responseTime'])}</td></tr>
    </table>
    <p class="muted small">{e(CFG['contact']['note'])}</p>
  </div>
</div>"""
    return page_shell("문의 및 제휴 안내 | " + SITE["name"],
                      "콘텐츠 정정, 제휴·광고, 자료 요청 문의 안내입니다. 문의 유형과 답변 기간, 이메일 주소를 확인하세요.",
                      "contact.html", "", "contact", body)


def not_found_page():
    body = f"""<div class="wrap">
  <header class="page-head">
    <h1>페이지를 찾을 수 없습니다</h1>
    <p>주소가 바뀌었거나 삭제된 페이지입니다. 아래에서 원하는 콘텐츠를 찾아보세요.</p>
  </header>
  <div class="prose">
    <p><a class="btn btn-primary" href="index.html">홈으로 이동</a></p>
    <h2>많이 찾는 가이드</h2>
    <ul>
      {''.join(f'<li><a href="items/{e(g["slug"])}.html">{e(g["title"])}</a></li>' for g in GUIDES)}
    </ul>
  </div>
</div>"""
    return page_shell("페이지를 찾을 수 없습니다 | " + SITE["name"],
                      "요청하신 페이지를 찾을 수 없습니다. 홈과 주요 비교 가이드 목록으로 이동할 수 있습니다.",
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
    lines = ["User-agent: *", "Allow: /", "",
             "Disallow: /guide.html", ""]
    if BASE:
        lines += [f"Sitemap: {BASE}/sitemap.xml", ""]
    else:
        lines += ["# 커스텀 도메인 연결 후 data/site-config.json의 site.domain 값을 채우면",
                  "# 사이트맵 주소가 자동으로 생성됩니다.", ""]
    return "\n".join(lines)


def ads_txt():
    v = CFG.get("adsense", {}).get("adsTxt") or ""
    return (v + "\n") if v else ""


# ---------------------------------------------------------------- write
def write(path, content):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True) if os.path.dirname(full) else None
    with open(full, "w", encoding="utf-8") as fp:
        fp.write(content)
    return full


def main():
    os.makedirs(ITEMS_DIR, exist_ok=True)
    written = []
    written.append(write("index.html", index_page()))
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

    key = CFG.get("verification", {}).get("indexNowKey") or ""
    if key:
        written.append(write(key + ".txt", key + "\n"))

    print(f"빌드 완료: {len(written)}개 파일")
    print(f"  가이드 {len(GUIDES)}편 · 아이템 {len(ITEMS)}개")
    print(f"  출력 위치: {ROOT}")
    if not BASE:
        print("  ⚠ site.domain 이 비어 있어 canonical/sitemap이 상대 경로입니다.")


if __name__ == "__main__":
    main()
