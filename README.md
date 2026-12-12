# 차콜노트 (CHARCOAL NOTE)

3040 남자 패션·아이템 비교 큐레이션 정적 사이트입니다.
`data/*.json` 하나만 고치고 `python3 build.py`를 실행하면 전체 페이지가 다시 만들어집니다.

- 콘텐츠: 비교 가이드 7편 · 아이템 23개
- 페이지: 37개 HTML + sitemap.xml · robots.txt
- 의존성: 없음 (외부 폰트·이미지·스크립트 0, 애드센스·GA4는 ID 입력 시에만 삽입)
- 모든 내부 링크는 상대 경로 → GitHub Pages 프로젝트 경로(`/저장소명/`)와
  커스텀 도메인(`https://charcoalnote.kr/`) 양쪽에서 그대로 동작합니다.

## 1. 폴더 구조

```
mens3040-curation/
├─ index.html            # 메인 (필터·가이드·아이템·비교표·FAQ)
├─ items/                # 가이드 7편 + 아이템 23개 (정적 HTML)
├─ about.html privacy.html terms.html contact.html 404.html
├─ guide.html            # 예전 ?slug= 주소 → items/{slug}.html 리다이렉트
├─ sitemap.xml robots.txt
├─ assets/  css/style.css · js/app.js · img/*.svg(로고·아이콘·OG)
├─ data/
│  ├─ site-config.json   # 사이트명·도메인·문의·애드센스·GA4·검색엔진 확인 코드
│  ├─ guides.json        # 가이드 본문 (섹션·비교표·체크리스트·FAQ)
│  ├─ items.json         # 아이템 스펙·장단점·체형 기준·FAQ
│  └─ affiliate-links.json  # 제품별 쿠팡/공식/네이버/무신사 링크
├─ build.py              # HTML 생성기
└─ verify.py             # 링크·메타·고지·제휴태그 검증기
```

## 2. 빌드와 검증

```bash
python3 build.py     # HTML 재생성
python3 verify.py    # 링크·필수 메타·고지·lptag·sitemap 검증 (실패 시 exit 1)
```

로컬 확인:

```bash
python3 -m http.server 8000
# http://localhost:8000/index.html
```

## 3. GitHub Pages 배포

1. 새 저장소(예: `mens3040-curation`)를 만들고 이 폴더의 **내용물을 루트에** 올립니다.
2. Settings → Pages → Source: `Deploy from a branch` → Branch `main` / `/ (root)` → Save.
3. 1~2분 뒤 `https://<아이디>.github.io/mens3040-curation/` 에서 열립니다.
   (build.py·verify.py·data 폴더는 공개되어도 무방하지만, 숨기려면 `.nojekyll`과 별도 브랜치 사용)

### 커스텀 도메인(.kr) 연결

1. `CNAME.sample` → 파일 이름을 `CNAME`으로 바꾸고 도메인만 남깁니다 (예: `charcoalnote.kr`).
2. 도메인 업체 DNS에서 `A` 레코드 4개(`185.199.108.153`, `185.199.109.153`,
   `185.199.110.153`, `185.199.111.153`) 또는 `www`용 `CNAME`을 `아이디.github.io`로 지정.
3. GitHub Pages 설정에서 `Enforce HTTPS` 체크.
4. `data/site-config.json`의 `site.domain`을 `https://charcoalnote.kr`로 바꾸고
   `python3 build.py` → `python3 verify.py` → 다시 push.

> ⚠ 도메인을 바꾸면 canonical·og:url·sitemap·robots의 Sitemap 주소가 한 번에 갱신됩니다.
> `site.domain`만 고치면 되고, HTML을 직접 수정할 필요는 없습니다.

## 4. 콘텐츠 추가 (주 3~5회 운영)

### 아이템 1개 추가

1. `data/items.json` 배열 끝에 객체를 추가합니다. (아래 필수 필드 참고)
2. `data/affiliate-links.json`의 `links`에 **같은 slug**로 항목을 추가합니다.
   `coupang` 값이 비어 있으면 검색 URL로 대체되고 `lptag=AF9036274`가 자동 부착됩니다.
3. 쿠팡 파트너스에서 상품 단축 URL을 복사해 `coupang`에 넣습니다(선택, 권장).
4. `python3 build.py && python3 verify.py` → 커밋/푸시.

필수 필드:

```json
{
  "slug": "wool-single-coat",
  "name": "울 혼합 싱글 코트",
  "headline": "40대 직장인 출근용 울 싱글 코트 — 무릎 위 기장으로 단정하게",
  "brand_examples": ["무신사 스탠다드", "자라"],
  "category": "outer",
  "price_band": "10-20",
  "price_note": "12만~28만 원",
  "situations": ["commute", "formal"],
  "summary_line": "한 줄 요약",
  "tags": ["정장 호환", "출근 필수"],
  "intro": ["첫 문단(제품명+상황 키워드 포함)", "두 번째 문단"],
  "specs": { "소재": "...", "기장": "...", "가격대": "..." },
  "pros": ["...", "..."],
  "cons": ["...", "..."],
  "fit": [{ "who": "어깨가 넓은 편", "advice": "정핏을 고르세요." }],
  "faq": [{ "q": "질문", "a": "답변" }],
  "guide": "winter-commute-outer",
  "review_search": "울 싱글 코트 리뷰",
  "review_video_id": ""
}
```

### 가이드 1편 추가

`data/guides.json`에 객체를 추가하고, `items` 배열에 위에서 만든 아이템 slug를 넣습니다.
`related`에는 다른 가이드 slug를 넣습니다. 섹션은 `id`(영문·숫자·하이픈)가 필요합니다.

### 제휴 링크만 교체

`data/affiliate-links.json`의 `coupang` 값만 바꾸면 사이트 전체(메인·가이드·아이템 페이지)에
즉시 반영됩니다. HTML을 손댈 필요가 없습니다.

## 5. 설정 한 곳에서 바꾸는 것 (`data/site-config.json`)

| 항목 | 설명 |
| `site.name` / `nameEn` / `tagline` | 사이트명·영문명·한 줄 소개 |
| `site.domain` | canonical·sitemap 기준 도메인 |
| `site.contactEmail` | 문의 페이지·푸터에 노출되는 주소 |
| `coupang.partnerTag` | `AF9036274` (쿠팡 파트너스 추적 코드) |
| `coupang.disclosure` | 공정위 대가성 고지 문구 (모든 페이지 상단·푸터 자동 삽입) |
| `adsense.client` / `adsense.slots` | 애드센스 승인 후 `ca-pub-…`와 슬롯 ID 입력 시 광고 자동 삽입 |
| `analytics.ga4MeasurementId` | `G-XXXXXXX` 입력 시 GA4 스크립트 자동 삽입 |
| `verification.googleSiteVerification` | 구글 서치콘솔 소유확인 meta |
| `verification.naverSiteVerification` | 네이버 서치어드바이저 소유확인 meta |
| `verification.indexNowKey` | 입력 시 `{key}.txt` 파일 자동 생성 |

## 6. 배포 전 반드시 교체할 것

- [ ] `site.contactEmail` (현재 예시 도메인)
- [ ] `site.domain`
- [ ] `affiliate-links.json`의 `coupang` 23건 (상품 단축 URL)
- [ ] `CNAME.sample` → `CNAME`
- [ ] 애드센스 승인 후 `adsense.client`·`slots`, GA4 ID

## 7. 라이선스

콘텐츠와 코드는 사이트 운영자에게 있습니다. 브랜드명은 비교 목적의 예시 표기입니다.
