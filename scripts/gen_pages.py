#!/usr/bin/env python3
"""data/cases.json → 렌더용 마크다운 생성(생성물은 git 밖, 배포 때마다 다시 만든다).

산출: _gen/overview.md(index.qmd 포함) · _gen/table.md(cases.qmd 포함) · _gen/log.md(log.qmd 포함)
      cases/<id>.qmd — 사건별 상세 페이지
사용: python3 scripts/gen_pages.py   (배포 때 추가로 --briefings: 일일 브리핑에 용어 풀이, 커밋 금지)
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
from pathlib import Path

from check_collection_audit import collection_notice

REPO = Path(__file__).resolve().parent.parent
GEN, CASES = REPO / "_gen", REPO / "cases"
STATUS_KR = {"pending": "계류", "active": "진행", "ruled": "판결", "closed": "종결", "enjoined": "집행정지"}
STATUS_ORDER = ["enjoined", "pending", "active", "ruled", "closed"]
# 첫 화면의 상태 색과 기호. 미국 연구 사이트 공통 규칙이고 2028 선거법 쪽과 같다
STATUS_TONE = {"enjoined": ("s-fail", "✕"), "pending": ("s-pres", "◔"), "active": ("s-live", "▶"), "ruled": ("s-end", "■"), "closed": ("s-stale", "□")}
RESULT_URL = "https://us-elections-2026.github.io/issues/2026-12-14.html"   # 선거 결과 집계의 출처(12월 20일 발행 주간호)
STATE_KR = {"US": "연방", "AL": "앨라배마", "AK": "알래스카", "AZ": "애리조나", "AR": "아칸소", "CA": "캘리포니아",
            "CO": "콜로라도", "CT": "코네티컷", "DE": "델라웨어", "FL": "플로리다", "GA": "조지아", "HI": "하와이",
            "ID": "아이다호", "IL": "일리노이", "IN": "인디애나", "IA": "아이오와", "KS": "캔자스", "KY": "켄터키",
            "LA": "루이지애나", "ME": "메인", "MD": "메릴랜드", "MA": "매사추세츠", "MI": "미시간", "MN": "미네소타",
            "MS": "미시시피", "MO": "미주리", "MT": "몬태나", "NE": "네브래스카", "NV": "네바다", "NH": "뉴햄프셔",
            "NJ": "뉴저지", "NM": "뉴멕시코", "NY": "뉴욕", "NC": "노스캐롤라이나", "ND": "노스다코타", "OH": "오하이오",
            "OK": "오클라호마", "OR": "오리건", "PA": "펜실베이니아", "RI": "로드아일랜드", "SC": "사우스캐롤라이나",
            "SD": "사우스다코타", "TN": "테네시", "TX": "텍사스", "UT": "유타", "VT": "버몬트", "VA": "버지니아",
            "WA": "워싱턴", "WV": "웨스트버지니아", "WI": "위스콘신", "WY": "와이오밍", "DC": "워싱턴 DC"}


class Glossary:
    """data/glossary.json 의 용어를 페이지에서 처음 나오는 곳에 풀이(툴팁)로 감싼다.
    머리말(YAML)·제목 줄·링크 주소·HTML 태그·이미 감싼 용어 안은 건드리지 않는다. 영문 용어는 단어 경계에서만 맞춘다."""
    PROTECT = re.compile(r'<span class="term".*?</span>|<[^>]+>|\]\([^)]*\)|https?://\S+|`[^`]*`|\{[^}]*\}')

    def __init__(self):
        p = REPO / "data" / "glossary.json"
        self.items = json.loads(p.read_text())["items"] if p.exists() else []
        pats = []
        for it in self.items:
            for m in it.get("match") or [it["term"]]:
                rx = re.escape(m)
                if re.fullmatch(r"[A-Za-z][A-Za-z .\-]*", m):
                    rx = rf"(?<![A-Za-z]){rx}(?![A-Za-z])"
                pats.append((len(m), re.compile(rx), it))
        self.pats = sorted(pats, key=lambda z: -z[0])

    def _wrap_first(self, text, rx, it):
        pos, out = 0, []
        for m in list(self.PROTECT.finditer(text)) + [None]:
            end = m.start() if m else len(text)
            seg = text[pos:end]
            hit = rx.search(seg)
            if hit:
                tip = html.escape(it["explain_kr"], quote=True)
                seg = seg[:hit.start()] + f'<span class="term" tabindex="0" data-tip="{tip}">{hit.group()}</span>' + seg[hit.end():]
                return "".join(out) + seg + text[end:], True
            out.append(seg + (m.group() if m else ""))
            pos = m.end() if m else end
        return text, False

    def page(self, md, box=True, root=""):
        """md 전체에 첫 등장 풀이를 달고, box=True면 끝에 「용어 풀이」 상자를 붙인다."""
        lines, body_from = md.split("\n"), 0
        if lines and lines[0].strip() == "---":
            body_from = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), 0) + 1
        idx = [i for i in range(body_from, len(lines)) if not lines[i].lstrip().startswith(("#", ":::", "|---"))]
        used = []
        for _, rx, it in self.pats:
            if it in used:
                continue
            for i in idx:
                lines[i], ok = self._wrap_first(lines[i], rx, it)
                if ok:
                    used.append(it); break
        out = "\n".join(lines)
        if "<!--GLOSSARY-->" in out:   # 자리표시가 있으면 그 자리에(사건 페이지의 「출처·용어」 탭), 없으면 끝에 붙인다
            rows = "\n".join(f"- **{it['term']}** — {it['explain_kr']}" for it in used)
            boxmd = (f'::: {{.glossary-box}}\n**이 페이지의 용어 풀이**\n\n{rows}\n\n[전체 용어 풀이]({root}glossary.qmd)\n:::\n'
                     if used else "")
            return out.replace("<!--GLOSSARY-->", boxmd)
        if box and used:
            rows = "\n".join(f"- **{it['term']}** — {it['explain_kr']}" for it in used)
            out += f'\n\n::: {{.glossary-box}}\n**용어 풀이**\n\n{rows}\n\n[전체 용어 풀이]({root}glossary.qmd)\n:::\n'
        return out

    def glossary_md(self):
        out = []
        for cat in dict.fromkeys(it["category"] for it in self.items):
            out.append(f"\n## {cat}\n")
            out += [f"- **{it['term']}** — {it['explain_kr']}" for it in self.items if it["category"] == cat]
        return "\n".join(out) + "\n"


KST = dt.timezone(dt.timedelta(hours=9))


def kst_date(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        raise ValueError("현재 시각에는 시간대가 필요합니다")
    return now.astimezone(KST).date()


def recent_events(items, today=None):
    """KST 오늘까지의 최근 14일(양 끝 포함). 미래 기일은 움직임으로 세지 않는다."""
    today = today or kst_date()
    start = today - dt.timedelta(days=13)
    return sorted(((e, c) for c in items for e in c.get("events", [])
                   if start <= dt.date.fromisoformat(e["date"]) <= today),
                  key=lambda z: z[0]["date"], reverse=True)


def kday(d):
    return f"{int(d[5:7])}월 {int(d[8:10])}일" if d else "미확인"


def cell(s):
    return (s or "—").replace("|", "／").replace("\n", " ")


def states_kr(c):
    return "·".join(STATE_KR.get(s, s) for s in c.get("states") or []) or "—"


def badge(st):
    return f'<span class="st st-{st}">{STATUS_KR.get(st, st)}</span>'


def ev_line(e, case=None):
    src = f" ([{e.get('outlet') or '출처'}]({e['url']}))" if e.get("url") else " <span class=\"mu\">(브리핑 기록, URL 없음)</span>"
    who = f"[{case['title_kr']}](cases/{case['id']}.qmd) — " if case else ""
    return f"- <b class=\"d\">{e['date']}</b> {who}{e['text']}{src}"


def opinion_line(label, o):
    if not o or not o.get("summary_kr"):
        return ""
    who = o.get("author") or "서명 없음(per curiam)"
    if o.get("joined_by"):
        who += f" (동참: {'·'.join(o['joined_by'])})"
    return f"- **{label} — {who}**: {o['summary_kr']}"


def glance_md(c):
    """사건 페이지 맨 위 「한눈에 보기」: 상태 · 다음 기일 · 최근 판결(없으면 최근 움직임) · 선거 영향."""
    rows = []
    if c.get("plain_kr"):
        rows.append(f"- **쉽게 말하면** {c['plain_kr']}")
    rows.append(f"- **상태** {badge(c['status'])} {c.get('status_kr') or ''}")
    if c.get("next_kr") or c.get("next_date"):
        rows.append(f"- **다음** {c.get('next_kr') or ''}" + (f" ({c['next_date']})" if c.get("next_date") else ""))
    # 최근 판결: 판결 탭(rulings)과 소송별 카드(litigation[].rulings) 중 날짜가 가장 늦은 것
    cands = [(r["date"], r.get("court") or "", r.get("vote"), r.get("decision_kr") or "") for r in c.get("rulings") or [] if r.get("date")]
    cands += [(r["date"], r.get("court") or "", r.get("vote"), r.get("summary_kr") or "")
              for l in c.get("litigation") or [] for r in l.get("rulings") or [] if r.get("date")]
    if cands:
        d, court, v, txt = max(cands, key=lambda z: z[0])
        vote = f" · {v}" if v else ""
        rows.append(f"- **최근 판결** {d} · {court}{vote} — {txt}")
    elif c.get("events"):
        e = c["events"][-1]
        rows.append(f"- **최근 움직임** {e['date']} — {e['text']}")
    if c.get("impact_kr"):
        rows.append(f"- **유권자에게** {c['impact_kr']}")
    rows.append(f'- **확인** <span class="mu">최근 확인 {c.get("last_checked") or "—"} · 상태 갱신 {c.get("status_updated") or "—"}</span>')
    return "\n".join(["::: {.glance}", "**한눈에 보기**", ""] + rows +
                     ["", ":::: {.glance-help .mu}", "처음이신가요? 임시 결정과 최종 판결의 차이 같은 기본 지식은 [처음 읽는 분께](../primer.qmd)에 있습니다.", "::::", ":::"])


RESULT_CLS = {"원고 승": "win", "원고 패": "lose", "일부": "mixed"}


def litigation_md(L):
    """소송별 카드: 맨 위 요약표 → 사건마다 쟁점 한 줄, 원고|피고 주장 나란히, 법원 판단(결과 배지)."""
    def badge_r(r):
        return f'<span class="res res-{RESULT_CLS.get(r.get("result"), "mixed")}">{r.get("result") or "—"}</span>'
    rows = ["| 사건 | 쟁점 | 최종 결과 |", "|---|---|---|"]
    for l in L:
        last = l["rulings"][-1] if l.get("rulings") else {}
        rows.append(f"| {cell(l['name'])} | {cell(l['issue_kr'])} | {badge_r(last)} {cell(last.get('court'))} |")
    out = ['<p class="mu">원고·피고의 주장을 나란히 두고, 그 아래에 법원 판단을 시간순으로 적었습니다.</p>', "",
           "\n".join(rows), "", ": {.lit-table}", ""]
    for l in L:
        out += ["::: {.lit-card}", f"### {l['name']}", "",
                f'<p class="mu">{l.get("court") or ""}</p>', "",
                f"**쟁점** — {l['issue_kr']}", "",
                ":::: {.claims}", "::::: {.claim-p}", f"**원고** · {l.get('plaintiffs') or ''}", ""]
        out += [f"- {x}" for x in l.get("plaintiff_claims") or []] or ["- (주장 요지 미확인)"]
        out += ["", ":::::", "::::: {.claim-d}", f"**피고** · {l.get('defendants') or ''}", ""]
        out += [f"- {x}" for x in l.get("defendant_claims") or []] or ['- <span class="mu">별도로 확인한 주장 없음</span>']
        out += ["", ":::::", "::::", "", "**법원 판단**", ""]
        for r in l.get("rulings") or []:
            vote = f" · {r['vote']}" if r.get("vote") else ""
            out.append(f"- {badge_r(r)} <b class=\"d\">{r.get('date') or '날짜 미확인'}</b> {r.get('court') or ''}{vote} — {r.get('summary_kr') or ''}")
            out += [f"    - {p}" for p in r.get("points") or []]
            if r.get("note_kr"):
                out.append(f"    - *{r['note_kr']}*")
        out += ["", ":::", ""]
    return "\n".join(out)


def ruling_md(r):
    head = f"### {r['date']} · {r.get('court') or ''}" + (f" · {r['vote']}" if r.get("vote") else "")
    lines = [head, "", f"**결론** — {r.get('decision_kr') or '미확인'}", ""]
    ops = [opinion_line("다수의견", r.get("majority"))]
    ops += [opinion_line("보충의견", o) for o in r.get("concurrences") or []]
    ops += [opinion_line("반대의견", o) for o in r.get("dissents") or []]
    ops = [x for x in ops if x]
    if ops:
        lines += ops + [""]
    tail = []
    if r.get("url"):
        tail.append(f"[{'판결문·명령' if r.get('verified') == 'primary' else '보도'}]({r['url']})")
    if r.get("verified") == "secondary":
        tail.append("2차 출처 기준(판결문 미열람)")
    if r.get("note_kr"):
        tail.append(r["note_kr"])
    if tail:
        lines.append(f'<p class="mu">{" · ".join(tail)}</p>')
    return "\n".join(lines) + "\n"


def main():
    doc = json.loads((REPO / "data" / "cases.json").read_text())
    items = doc["items"]
    G = Glossary()
    today = kst_date()
    shutil.rmtree(GEN, ignore_errors=True); GEN.mkdir(exist_ok=True)
    shutil.rmtree(CASES, ignore_errors=True); CASES.mkdir(exist_ok=True)

    # 개요: 상태별 건수(누르면 아래 목록을 거른다) · 다가오는 기일 · 최근 2주 움직임 · 상태로 묶은 사건 목록
    n_open = sum(c["status"] in ("enjoined", "pending", "active") for c in items)
    order = sorted(sorted(items, key=lambda c: c.get("last_date") or "", reverse=True), key=lambda c: STATUS_ORDER.index(c["status"]))
    groups = [(s, [c for c in order if c["status"] == s]) for s in STATUS_ORDER]
    # 상태 줄 = 필터 버튼(assets/filter.js). 아래 목록의 data-status 로 보이기/숨기기. 네모 하나가 사건 하나다.
    o = [f'<p class="r-note"><b>11월 3일 선거는 끝났습니다.</b> 결과는 상원 민주 56, 공화 44, 하원 민주 260, 공화 175, 주지사 민주 30, 공화 20입니다(<a href="{RESULT_URL}">중간선거 사이트의 12월 20일 주간호</a>). '
         f'선거 규칙을 둘러싼 사건 {len(items)}건 가운데 {n_open}건은 집행정지, 계류, 진행 상태로 남아 있습니다. 사건 설명에는 선거 전에 쓴 문장이 있으므로 사건마다 적은 날짜를 함께 보십시오.</p>\n',
         '<div class="r-two">', '<section class="r-box">',
         f'<div class="r-bh"><h2>사건 {len(items)}건의 지금 상태</h2><span>누르면 아래 목록에서 그 상태만 보입니다</span></div>',
         '<div class="kpis" role="group" aria-label="상태로 거르기">' + "".join(
             f'<button type="button" class="kpi r-st {STATUS_TONE[s][0]}" data-filter="{s}" aria-pressed="false"><i aria-hidden="true">{STATUS_TONE[s][1]}</i><b>{STATUS_KR[s]}</b>'
             f'<strong>{len(g)}</strong><span class="r-sq" aria-hidden="true">' + "".join(f'<u class="k" data-tip="{html.escape(c["title_kr"], quote=True)}"></u>' for c in g) + '</span></button>' for s, g in groups)
         + f'<button type="button" class="kpi r-st" data-filter="all" aria-pressed="true"><i aria-hidden="true">≡</i><b>전체 사건</b><strong>{len(items)}</strong></button></div>',
         '<p class="r-key"><span>네모 하나가 사건 하나입니다</span><span>판결은 법원 결정이 나온 상태이고 항소 같은 후속 절차가 남았을 수 있습니다. <a href="about.html">상태의 뜻</a></span></p></section>',
         '<section class="r-box">\n']
    up = sorted((c for c in items if c.get("next_date") and dt.date.fromisoformat(c["next_date"]) >= today - dt.timedelta(days=3)),
                key=lambda c: c["next_date"])
    recent = recent_events(items, today)
    side = ["## 최근 2주 움직임\n"]
    side += [ev_line(e, c) for e, c in recent] or ["- 최근 2주 안에 기록된 움직임이 없습니다."]
    side.append("\n## 다가오는 기일\n")
    side += [f"- <b class=\"d\">{c['next_date']}</b> [{c['title_kr']}](cases/{c['id']}.qmd) — {c.get('next_kr') or ''}" for c in up] \
        or ["- 날짜가 정해진 다음 기일이 없습니다. 날짜가 정해지지 않은 절차는 각 사건의 「다음」 칸에 있습니다."]
    top, o = o, side + ["\n</section></div>\n", '<div class="case-filter">']
    for s, g in groups:
        if not g:
            continue
        o.append(f'<section class="u-sec {STATUS_TONE[s][0]}" data-status="{s}"><div class="u-band"><i aria-hidden="true">{STATUS_TONE[s][1]}</i><h2><!--{s}-->{len(g)}건</h2></div>')
        for c in g:
            nd, last = c.get("next_date"), c.get("last_date") or ""
            late = nd and nd < today.isoformat() and last < nd   # 기일이 지났는데 그 뒤 기록이 없는 사건
            o.append(f'<div class="u-row case"><div><a class="u-nm" href="cases/{c["id"]}.html">{c["title_kr"]}</a>'
                     f'<span class="u-one">{c.get("status_kr") or ""}</span><span class="u-sub"><span class="u-tag">{c["category"].replace("·", ", ")}</span>{", ".join(STATE_KR.get(x, x) for x in c.get("states") or [])}</span></div>'
                     f'<p class="u-meta">최근 기록 <b>{kday(last)}</b> <br>{"지난 기일" if late else "다음 기일"} <b>{kday(nd) + (", 결과 미확인" if late else "") if nd else "미정"}</b> <br>이 설명을 쓴 날 {kday(c.get("status_updated"))} <br>마지막 확인 {kday(c.get("last_checked"))}</p></div>')
        o.append('</section>')
    o.append('</div>\n')
    o.append(collection_notice(REPO / "inbox"))
    # 용어 풀이는 글에만 단다. 상태 단추와 묶음 제목 안에는 넣지 않는다
    (GEN / "overview.md").write_text("\n".join(top) + "\n" + re.sub(
        r"<!--(\w+)-->(?=\d+건</h2>)", lambda m: STATUS_KR[m[1]] + " ", G.page("\n".join(o) + "\n", box=False)))

    # 사건표
    rows = sorted(items, key=lambda c: (c.get("last_date") or ""), reverse=True)
    t = ["| 분류 | 사건 | 지역 | 상태 | 현재 상태 | 최근 | 다음 |", "|---|---|---|---|---|---|---|"]
    t += [f"| {cell(c['category'])} | [{cell(c['title_kr'])}](cases/{c['id']}.qmd) | {states_kr(c)} | {badge(c['status'])} | "
          f"{cell(c.get('status_kr'))} | {cell(c.get('last_date'))} | {cell(c.get('next_kr'))} |" for c in rows]
    (GEN / "table.md").write_text(f'<p class="mu">기준 {doc.get("as_of")} · {len(items)}건 · 최근 움직임 순</p>\n\n'
                                  + "\n".join(t) + "\n\n: {.cases-table}\n")

    # 날짜별 기록
    allev = sorted(((e, c) for c in items for e in c.get("events", [])), key=lambda z: z[0]["date"], reverse=True)
    (GEN / "log.md").write_text(G.page("\n".join(ev_line(e, c) for e, c in allev) + "\n", box=False))
    (GEN / "glossary.md").write_text(G.glossary_md())

    # 사건 상세
    for c in items:
        src = "\n".join(f"- [{s['label']}]({s['url']})" for s in c.get("sources") or [])
        body = [
            "---", f'title: "{c["title_kr"].replace(chr(34), chr(39))}"',
            f'subtitle: "{c["category"]} · {states_kr(c)}"', "---", "",
            glance_md(c), "",
            f'<p class="mu">{c.get("name_en") or ""} · {c.get("court") or ""}</p>', "",
        ]
        # 탭은 모든 사건에서 같은 5개·같은 순서. 내용이 없으면 한 줄 안내.
        issue = ["### 요약", "", c.get("summary_kr") or "", ""]
        for d in c.get("detail") or []:   # 쟁점 상세(선택): [{"heading", "md"}] — 지도 비교·배경·앞으로·미확인
            issue += [f"### {d['heading']}", "", d["md"], ""]
        lit = [litigation_md(c["litigation"])] if c.get("litigation") else \
              ['<p class="tab-empty">아직 소송별 원고·피고 주장을 정리하지 않았습니다. 판결 요지는 「판결」 탭에 있습니다.</p>']
        rul = [ruling_md(r) for r in sorted(c.get("rulings") or [], key=lambda r: r["date"], reverse=True)] or \
              ['<p class="tab-empty">아직 법원 판결·명령이 없습니다.</p>']
        log = ["::: {.timeline}"] + [ev_line(e) for e in reversed(c.get("events", []))] + [":::"]
        refs = ([src, ""] if src else ['<p class="tab-empty">따로 정리한 주요 출처가 없습니다. 시간순 기록의 각 항목에 출처가 붙어 있습니다.</p>', ""]) + \
               ["<!--GLOSSARY-->", "", '<p class="mu">' + f'최근 확인 {c.get("last_checked") or "—"} · 상태 갱신 {c.get("status_updated") or "—"} · [사건표로](../cases.qmd)</p>']
        body += ["::: {.panel-tabset .case-tabs}",
                 "## 쟁점", ""] + issue + \
                ["## 소송과 주장", ""] + lit + [""] + \
                [f"## 판결 ({len(c.get('rulings') or [])})", ""] + rul + [""] + \
                [f"## 시간순 기록 ({len(c.get('events') or [])})", ""] + log + [""] + \
                ["## 출처·용어", ""] + refs + ["", ":::"]
        (CASES / f"{c['id']}.qmd").write_text(G.page("\n".join(body) + "\n", root="../"))
    print(f"gen_pages: 사건 {len(items)}쪽 · 다가오는 기일 {len(up)} · 최근 2주 이벤트 {len(recent)} · 전체 이벤트 {len(allev)}")


def annotate_briefings():
    """배포 작업 공간에서만 쓴다(Actions): briefings/*.md 에 용어 풀이를 달아 덮어쓴다. 커밋하지 않는다."""
    G = Glossary()
    for p in sorted((REPO / "briefings").glob("20??-??-??.md")):
        p.write_text(G.page(p.read_text(), root="../"))
    print("annotate_briefings: 완료")


if __name__ == "__main__":
    import sys
    annotate_briefings() if "--briefings" in sys.argv else main()
