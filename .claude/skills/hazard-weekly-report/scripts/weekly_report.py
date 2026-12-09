#!/usr/bin/env python3
"""하자드1 주간 보고서 생성기.

입력: db_list(as_file=true)로 받은 hazards 파일 (한 줄에 JSON 하나, 각 줄의 "data"가 기록)
     또는 기록 배열이 담긴 JSON 파일.
출력: 마크다운 보고서 (표준 출력)

사용:
  python3 -I weekly_report.py HAZARDS_FILE [--week 2026-W49] [--master MASTER_FILE]
  --week 생략 시 이번 주(월요일 00:00 ~ 지금, 한국 시간)
  --master 는 config/master 문서(db_get as_file)로, 기록이 없는 라인도 표에 넣을 때 사용
"""
import argparse, json, sys
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
SEV = {1: "낮음", 2: "중간", 3: "높음"}
ST = {"open": "미접수", "ack": "조치 중", "done": "조치 완료"}


def load_records(path):
    raw = open(path, encoding="utf-8").read().strip()
    objs = []
    if raw.startswith("["):
        objs = json.loads(raw)
    else:
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                objs.append(json.loads(line))
            except ValueError:
                continue
    recs = []
    for o in objs:
        d = o.get("data", o) if isinstance(o, dict) else None
        if not isinstance(d, dict) or "zone" not in d or "t" not in d:
            continue
        recs.append(d)
    return recs


def load_zones(path):
    if not path:
        return []
    raw = open(path, encoding="utf-8").read().strip()
    m = None
    for line in [raw] + raw.splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue
        m = o.get("data", o) if isinstance(o, dict) else None
        if isinstance(m, dict) and "groups" in m:
            break
        m = None
    if not m:
        return []
    return [z for g in m.get("groups", []) for z in g[1]]


def cell(s, n=60):
    s = " ".join(str(s or "").split()).replace("|", "/")
    return s if len(s) <= n else s[: n - 1] + "…"


def ts(ms):
    return datetime.fromtimestamp(ms / 1000, KST)


def dur(minutes):
    minutes = int(round(minutes))
    d, rem = divmod(minutes, 1440)
    h, m = divmod(rem, 60)
    if d:
        return f"{d}일 {h}시간"
    if h:
        return f"{h}시간 {m}분"
    return f"{m}분"


def week_range(spec, now):
    if spec:
        y, w = spec.upper().split("-W")
        start = datetime.fromisocalendar(int(y), int(w), 1).replace(tzinfo=KST)
        end = start + timedelta(days=7)
        return start, min(end, now) if end > now else end
    start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, now


def kday(d):
    return "월화수목금토일"[d.weekday()]


def pct(a, b):
    return f"{round(a / b * 100)}%" if b else "-"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hazards")
    ap.add_argument("--week")
    ap.add_argument("--master")
    a = ap.parse_args()

    now = datetime.now(KST)
    start, end = week_range(a.week, now)
    s_ms, e_ms = start.timestamp() * 1000, end.timestamp() * 1000
    recs = load_records(a.hazards)
    zones = load_zones(a.master)
    for r in recs:
        if r["zone"] not in zones:
            zones.append(r["zone"])

    wk = [r for r in recs if s_ms <= r["t"] < e_ms]
    done_wk = [r for r in wk if r.get("status") == "done"]
    open_all = [r for r in recs if r.get("status") != "done"]
    done_in_period = [r for r in recs if r.get("status") == "done" and r.get("doneT") and s_ms <= r["doneT"] < e_ms]
    times = [(r["doneT"] - r["t"]) / 60000 for r in done_wk if r.get("doneT")]
    iso = start.isocalendar()

    out = []
    p = out.append
    p(f"# 하자드1 주간 보고서 — {iso[0]}년 {iso[1]}주차")
    p("")
    last = end - timedelta(seconds=1)
    p(f"- 기간: {start:%Y-%m-%d} ({kday(start)}) ~ {last:%Y-%m-%d} ({kday(last)}) {last:%H:%M} (한국 시간)")
    p(f"- 작성: {now:%Y-%m-%d %H:%M}")
    p("")
    p("## 요약")
    p("")
    p("| 항목 | 값 |")
    p("|---|---|")
    p(f"| 이번 주 신규 등록 | {len(wk)}건 |")
    p(f"| 그중 조치 완료 | {len(done_wk)}건 ({pct(len(done_wk), len(wk))}) |")
    p(f"| 이번 주 조치 완료 (이전 등록 포함) | {len(done_in_period)}건 |")
    p(f"| 평균 조치 시간 (이번 주 등록·완료 건) | {dur(sum(times) / len(times)) if times else '-'} |")
    p(f"| 현재 미조치 (전체 기간) | {len(open_all)}건 (위험도 높음 {sum(1 for r in open_all if r.get('sev') == 3)}건) |")
    p("")
    p("## 라인별 현황")
    p("")
    p("| 라인 | 이번 주 등록 | 조치 완료 | 완료율 | 현재 미조치 |")
    p("|---|---:|---:|---:|---:|")
    for z in zones:
        n = sum(1 for r in wk if r["zone"] == z)
        d = sum(1 for r in done_wk if r["zone"] == z)
        o = sum(1 for r in open_all if r["zone"] == z)
        p(f"| {cell(z)} | {n} | {d} | {pct(d, n)} | {o} |")
    p(f"| **합계** | **{len(wk)}** | **{len(done_wk)}** | **{pct(len(done_wk), len(wk))}** | **{len(open_all)}** |")
    p("")
    cats = {}
    for r in wk:
        cats[r.get("cat") or "기타"] = cats.get(r.get("cat") or "기타", 0) + 1
    p("## 유형별 등록 (이번 주)")
    p("")
    if cats:
        p("| 유형 | 건수 |")
        p("|---|---:|")
        for c, n in sorted(cats.items(), key=lambda x: -x[1]):
            p(f"| {cell(c)} | {n} |")
    else:
        p("이번 주 등록된 건이 없습니다.")
    p("")
    p("## 미조치 목록 (전체 기간)")
    p("")
    if open_all:
        p("| 위험도 | 라인 | 유형 | 내용 | 등록 | 경과 | 상태 | 대상 | 등록자 |")
        p("|---|---|---|---|---|---|---|---|---|")
        nms = now.timestamp() * 1000
        for r in sorted(open_all, key=lambda r: (-int(r.get("sev") or 0), r["t"])):
            p(
                f"| {SEV.get(r.get('sev'), '-')} | {cell(r['zone'])} | {cell(r.get('cat'))} | {cell(r.get('text'))} "
                f"| {ts(r['t']):%m/%d %H:%M} | {dur((nms - r['t']) / 60000)} | {ST.get(r.get('status'), '미접수')} "
                f"| {cell(r.get('target'), 20)} | {cell((r.get('by') or '').replace('감사자 ', ''), 20)} |"
            )
    else:
        p("미조치 건이 없습니다.")
    p("")
    print("\n".join(out))


if __name__ == "__main__":
    sys.exit(main())
