# 베이비픽 육아꿀템 SEO 블로그

`@babypick_kr` 인스타그램·네이버 블로그 원고(`work/blog/*.md`)를 구글에 색인되는 정적 HTML 페이지로 바꿔 `ktttwmn5nd-stack/babypick-links` 저장소의 `blog/` 폴더로 배포합니다.

- 블로그 주소: https://ktttwmn5nd-stack.github.io/babypick-links/blog/
- 링크 모음: https://ktttwmn5nd-stack.github.io/babypick-links/
- 인스타그램: https://www.instagram.com/babypick_kr/

## 구성 (`babypick-links` 저장소)

- `blog/index.html` — 최신순 글 목록, 검색·카테고리 필터
- `blog/posts/{slug}.html` — 글별 SEO 페이지 (Article JSON-LD, Open Graph, canonical, 쿠팡파트너스 CTA, 공정위 고지)
- `blog/sitemap.xml`, `blog/robots.txt`
- `blog/assets/style.css`, `blog/assets/favicon.svg`, `blog/assets/img/` (카드뉴스 썸네일)
- `blog/build.py` — 정적 사이트 생성기 (원본: `work/blog_site/build.py`)

## 새 글 추가 후 재빌드 (한 줄)

`work/blog/`에 새 원고 `YYYY-MM-DD-postNNN-slug.md`와 `work/instagram/partners_links.json`의 같은 번호 글이 준비된 뒤:

```bash
python3 work/blog_site/build.py --out work/blog_site/links_repo/blog --publish
```

`build.py`가 글을 파싱해 `blog/`의 HTML·사이트맵을 다시 만들고, `babypick-links` 저장소에 커밋 → `git pull --rebase` → 푸시까지 합니다. 루트 `index.html`(제품 링크 101개)은 건드리지 않습니다.
새 글의 카테고리는 키워드 규칙으로 자동 분류되며, `work/blog_site/build.py`의 `CATEGORY_BY_POST`에 번호를 추가하면 직접 지정할 수도 있습니다.

## 주의

- 이 블로그의 글은 쿠팡 파트너스 활동의 일환으로 수수료를 받는 링크를 포함합니다. 공정위 고지 문구를 유지하세요.
- 개인 연락처·주소 등 비공개 정보는 넣지 않습니다. 공개 채널(@babypick_kr) 콘텐츠만 싣습니다.
