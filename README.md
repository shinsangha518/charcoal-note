# 차콜노트 (CHARCOAL NOTE) v2

방송·유튜브에 나온 **3040 남자 출연자의 착장 아이템**을 프로그램·회차·방영일·출연자·브랜드·모델명·확인 판매가로 정리하는 정적 사이트입니다.
원착장이 비싸거나 품절이면 같은 방송에 나온 **가성비 대체템**을 같은 표에서 비교합니다.

- 콘텐츠: 프로그램별 가이드 6편 · 착장 아이템 15개
- 페이지: HTML 28개 + sitemap.xml · robots.txt (빌드 산출물 30개 파일)
- 기준 URL: `https://shinsangha518.github.io/charcoal-note/`
- 의존성: 없음 (외부 폰트·이미지·스크립트 0, 애드센스·GA4는 ID 입력 시에만 삽입)
- 모든 내부 링크는 상대 경로 → GitHub Pages 프로젝트 경로(`/charcoal-note/`)에서 그대로 동작합니다.

## 1. 폴더 구조

```
mens3040-curation/
├─ index.html            # 메인 (프로그램·출연자·상황·분류·가격 필터 + 검색)
├─ items/                # 가이드 6편 + 착장 아이템 15개 (정적 HTML)
├─ about.html privacy.html terms.html contact.html 404.html
├─ guide.html            # 예전 ?slug= 주소 → items/{slug}.html 리다이렉트
├─ sitemap.xml robots.txt
├─ assets/  css/style.css · js/app.js · img/*.svg(로고·아이콘·OG)
├─ data/
│  ├─ site-config.json   # 사이트명·도메인·basePath·문의·애드센스·GA4·taxonomy(프로그램/출연자/분류/가격대)
│  ├─ guides.json        # 프로그램별 가이드 본문 (섹션·비교표·체크리스트·FAQ)
│  ├─ items.json         # 방송 정보·원착장 스펙·생김새 키워드·대체템·장단점·체형 기준·FAQ
│  └─ affiliate-links.json  # 제품별 쿠팡/공식/네이버/무신사 링크
├─ build.py              # HTML 생성기 (빌드 전 잔여 items/*.html 정리)
└─ verify.py             # 방송 스키마·SEO·링크·고지·제휴태그 검증기
```

## 2. 빌드와 검증

```bash
python3 build.py     # 기존 생성 HTML 정리 후 재생성
python3 verify.py    # 스키마·링크·메타·고지·lptag·sitemap 검증 (실패 시 exit 1)
```

로컬 확인 (basePath까지 그대로 재현):

```bash
mkdir -p /tmp/qa-root && ln -sfn "$PWD" /tmp/qa-root/charcoal-note
cd /tmp/qa-root && python3 -m http.server 8000
# http://localhost:8000/charcoal-note/index.html
```

## 3. GitHub Pages 배포 (`shinsangha518/charcoal-note`)

1. 저장소 `charcoal-note`를 만들고 이 폴더의 **내용물을 루트에** 올립니다.
2. Settings → Pages → Source: `Deploy from a branch` → Branch `main` / `/ (root)` → Save.
3. `https://shinsangha518.github.io/charcoal-note/` 에서 열립니다.
4. `data/site-config.json`의 `site.domain`·`site.basePath`가 위 주소와 같아야 canonical·og:url·sitemap·robots가 맞습니다.

> 도메인을 바꾸면 `site.domain`·`site.basePath`만 고치고 `python3 build.py`를 다시 실행하세요.
> HTML을 직접 수정할 필요는 없습니다.

## 4. 콘텐츠 추가 (방송 직후 업데이트)

### 착장 아이템 1개 추가

1. `data/items.json` 배열 끝에 객체를 추가합니다(아래 필수 필드).
2. `data/affiliate-links.json`의 `links`에 **같은 slug**로 `query`를 넣습니다.
   `coupang` 값이 비어 있으면 검색 URL로 대체되고 `lptag=AF9036274`가 자동 부착됩니다.
3. 쿠팡 파트너스에서 상품 단축 URL을 복사해 `coupang`에 넣습니다(선택, 권장).
4. 네이버 쇼핑 커넥트에서 발급받은 링크를 같은 항목의 `naver`에 넣습니다(선택).
   값이 있으면 아이템 상세의 구매 영역(본문 CTA·사이드바)에 초록색 **‘네이버 쇼핑에서 보기’** 제휴 버튼이 자동 생성되고,
   빈 문자열이면 버튼을 만들지 않습니다. 15개 아이템 모두 `naver` 키를 유지하고, 링크가 없으면 `"naver": ""`로 둡니다.
5. `python3 build.py && python3 verify.py` → 커밋/푸시.

필수 필드(요약):

```json
{
  "slug": "dod-paisley-patchwork-padding",
  "name": "디오디(DOD) 페이즐리 패치워크 리버시블 패딩 자켓 BLUE",
  "headline": "출연자 + 프로그램·회차 + 브랜드·모델 + 생김새 키워드",
  "category": "outer", "price_band": "20-40", "price_note": "319,000원(무신사)",
  "situations": ["winter", "studio"],
  "program": "i-live-alone", "episode": "677회", "air_date": "2026-12-11",
  "person": "jeon-hyunmoo", "scene": "어느 장면에서 입었는지",
  "appearance_keywords": ["파란 페이즐리 패딩", "패치워크 퀼팅 자켓"],
  "original": { "brand": "...", "model": "...", "price": "...", "price_note": "확인 날짜 포함", "where": "...", "url": "https://..." },
  "alternatives": [{ "brand": "...", "product": "...", "price": "...", "source": "프로그램 회차 · 출연자", "note": "...", "query": "검색어" }],
  "intro": ["첫 문단(출연자·프로그램·브랜드·생김새 키워드 포함)", "두 번째 문단"],
  "specs": { "제품 유형": "...", "확인 판매가": "..." },
  "pros": ["..."], "cons": ["..."],
  "fit": [{ "who": "...", "advice": "..." }],
  "faq": [{ "q": "...", "a": "..." }],
  "guide": "i-live-alone-winter-outer",
  "review_search": "검색어", "review_video_id": ""
}
```

**검증 규칙**: 프로그램·출연자는 `site-config.json`의 `taxonomy`에 있어야 하고, `air_date`는 `YYYY-MM-DD`이며 기준일 이후일 수 없습니다. `intro` 첫 2문단에는 출연자·프로그램·브랜드·생김새 키워드가 모두 들어가야 `verify.py`를 통과합니다.

### 가이드 1편 추가

`data/guides.json`에 객체를 추가하고 `items`에 아이템 slug, `related`에 다른 가이드 slug를 넣습니다.
섹션은 `id`(영문·숫자·하이픈)가 필요하고, 비교표 열 수와 행 길이가 맞아야 합니다.

## 5. 설정 한 곳에서 바꾸는 것 (`data/site-config.json`)

| 항목 | 설명 |
| `site.domain` / `site.basePath` | canonical·sitemap·robots 기준 (`https://shinsangha518.github.io` + `/charcoal-note`) |
| `site.contactEmail` | 문의 페이지·푸터에 노출되는 주소 (`8s8h8@naver.com`) |
| `taxonomy.programs` / `taxonomy.people` | 메인 필터·방송 정보 라벨 |
| `coupang.partnerTag` | `AF9036274` (쿠팡 파트너스 추적 코드) |
| `coupang.disclosure` | 공정위 대가성 고지 문구 — 쿠팡 파트너스 문장 (모든 페이지 상단·푸터 자동 삽입) |
| `naver.buttonLabel` / `naver.disclosure` | 네이버 쇼핑 커넥트 버튼 문구·대가성 고지 문장 (쿠팡 문장과 함께 푸터에 들어감) |
| `adsense.client` / `adsense.slots` | 애드센스 승인 후 입력 시 광고 자동 삽입 |
| `analytics.ga4MeasurementId` | `G-XXXXXXX` 입력 시 GA4 스크립트 자동 삽입 |
| `verification.*` | 구글·네이버 소유확인, IndexNow 키 |

## 6. 배포 전 체크

- [ ] `affiliate-links.json`의 `coupang` 15건 (상품 단축 URL) — 현재는 검색 URL + lptag로 동작
- [ ] `affiliate-links.json`의 `naver` 15건 (네이버 쇼핑 커넥트 링크) — 현재는 모두 빈 값이라 버튼이 숨겨져 있음
- [ ] 애드센스 승인 후 `adsense.client`·`slots`, GA4 ID
- [ ] 구글 서치콘솔·네이버 서치어드바이저 소유확인 코드
- [ ] 사이트맵 제출: `https://shinsangha518.github.io/charcoal-note/sitemap.xml`

## 7. 라이선스·표기

콘텐츠와 코드는 사이트 운영자에게 있습니다. 브랜드명·제품명은 방송 착장을 설명하기 위한 표기이며,
방송 영상·제품 이미지의 권리는 각 권리자에게 있습니다. 방송 착용 크레딧은 브랜드·소속사 공식 확인 전까지
‘방송 화면 대조’ 기준입니다.
