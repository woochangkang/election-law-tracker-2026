# election-law-tracker-2026

2026 미국 중간선거(상원·하원·주지사)의 선거 법·제도 분쟁 트래커 — 행정명령·연방 규칙·우편투표·유권자 명부·재획정·선거자금·후보 자격 소송의 현재 상태.

- 공개 사이트: https://woochangkang.github.io/election-law-tracker-2026/
- 배포: `main` push → `.github/workflows/publish.yml` → build.py(병합) → gen_pages.py(페이지 생성) → Quarto render → GitHub Pages

## 수집 파이프라인 (2026-12-22까지 매일, 이후 매주 월요일 08시 KST)
1. 수집: 클라우드 루틴이 `prompts/legal_daily.md`를 따라 웹 조사 → `inbox/YYYY-MM-DD.json` + `briefings/YYYY-MM-DD.md`
2. 게시 전 점검: `python3 scripts/check_collection_audit.py --strict inbox/YYYY-MM-DD.json` — 실행별 공화/민주/주제 최소 3/3/5 검색과 후속 확인 미달을 검출합니다. 재실행은 마지막 audit만 검사합니다. 차단·미확인 기록은 보존하며 홈페이지에 수집 점검 상태를 표시합니다.
3. 병합: `python3 scripts/build.py` — 항목 단위 검증(출처 URL 필수·category/status/tier enum) → `data/cases.json`. 거부 항목은 `inbox/YYYY-MM-DD.rejected.json`. 처리한 inbox는 내용 해시로 `data/build_state.json`에 기록(고친 파일만 재적용, 사람이 직접 고친 cases.json을 옛 inbox가 되돌리지 않음).
4. 커밋·push → Actions 배포

## 데이터
- `data/cases.json` 사건 목록. 사건 = 소송·행정명령·규칙·법안 하나. 필드: id, category, title_kr, name_en, court, states, status(pending·active·enjoined·ruled·closed), status_kr, next_date, next_kr, summary_kr, impact_kr, events[{date,text,url,outlet,tier}], sources, last_date(자동), last_checked, status_updated
- 2026-09-25~10-09 자료는 us-elections-2026.github.io 의 `data/legal_tracker.json`에서 이관(14건). URL 없는 이벤트는 당시 _NIS 상원·전국 일일 브리핑 기록이 근거.
- 사람이 고칠 때는 `data/cases.json`을 직접 편집하고 push.

로컬 확인: `python3 scripts/build.py && python3 scripts/gen_pages.py && quarto render && python3 -m http.server -d _site`

## 접속 차단 도메인 알림
- 클라우드 루틴 환경은 Network access = Custom. 허용 목록은 `data/allowed_domains.txt`(환경 설정과 같이 유지).
- 배포 때 `scripts/blocked_report.py`가 inbox의 audit에서 막힌 사이트를 모아 `docs/blocked_domains.md`를 갱신하고, 최근 실행에 허용 목록 밖 도메인이 있으면 이슈 「네트워크 차단 도메인 — 허용 목록 추가 필요」에 날짜별 댓글(붙여넣기용 목록)을 단다.

## 잠금 (2026-12-26)
사이트의 모든 HTML은 [StatiCrypt](https://github.com/robinmoisson/staticrypt)로 암호화되어 있어 비밀번호가 있어야 볼 수 있습니다.
- 원본(`.qmd`, 데이터)은 평소처럼 평문으로 고치고 렌더합니다. 배포 직전에 `publish.yml`이 `scripts/encrypt_site.sh`를 돌려 그림과 목록 자료는 페이지 안에 넣고 검색 자료는 따로 암호화한 뒤(`scripts/embed_data.py`) 잠급니다.
- 비밀번호는 Actions secret `SITE_PASSWORD`에서만 받습니다. 없거나 평문이 남으면 배포가 멈춥니다. 새 데이터 파일을 사이트에 내보내도 멈추므로 `encrypt_site.sh`의 허용 목록에서 판단합니다.
- 한계: 이 저장소가 공개라 원본과 이전 커밋은 평문으로 남아 있습니다.
