#!/usr/bin/env python3
"""이 사이트의 메뉴, 제목 띠, 바닥글. _quarto.yml의 post-render가 부른다. 공통 틀은 quarto_look.py(정본 projects/US_Congress/site_common)."""
import json, os
from pathlib import Path
from quarto_look import apply

# 수집을 마치고 보관할 때 이 값 하나만 바꾼다. 예를 들어 "2027-01-03"을 넣으면 모든 쪽 위에 "수집 마침, 보관" 띠가 켜진다. 빈 글이면 띠가 없다.
ENDED = ""

ROOT = Path(__file__).resolve().parent.parent
doc = json.loads((ROOT / "data/cases.json").read_text(encoding="utf-8"))
y, m, d = (int(x) for x in doc["as_of"].split("-"))
apply(os.environ.get("QUARTO_PROJECT_OUTPUT_DIR") or ROOT / "_site",
      menu=[("index.html", "한눈에 보기"), ("cases.html", "사건표"), ("log.html", "날짜별 기록"), ("briefings.html", "브리핑"),
            ("primer.html", "처음 읽는 분께"), ("glossary.html", "용어 풀이"), ("about.html", "자료와 방법")],
      foot="<span>사건마다 출처와 마지막 확인일을 적었습니다. 확인하지 못한 것은 미확인으로 둡니다.</span>",
      title="2026 선거법",
      heads={"index.html": ("2026 선거법", f"{y}년 {m}월 {d}일 기준", f"2026년 11월 3일 중간선거의 규칙을 두고 벌어진 소송과 행정명령, 법안 {len(doc['items'])}건이 지금 어디까지 왔는지 보여 줍니다")},
      ended=ENDED)
