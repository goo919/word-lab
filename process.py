"""requests/ 폴더의 요청을 읽어서 자막을 가져오고, Claude로 단어장을 만들어 data/ 에 저장해요.

GitHub Actions에서 실행돼요. 로컬에서 시험하려면:
    pip install anthropic youtube-transcript-api
    ANTHROPIC_API_KEY=... python scripts/process.py
"""

import datetime
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQ_DIR = os.path.join(ROOT, "requests")
DATA_DIR = os.path.join(ROOT, "data")
MODEL = os.environ.get("CLAUDE_MODEL") or "claude-sonnet-5-5"

# ---------------------------------------------------------------- 유튜브 링크

ID_PATTERNS = [
    r"(?:v=|/v/)([A-Za-z0-9_-]{11})",
    r"youtu\.be/([A-Za-z0-9_-]{11})",
    r"/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})",
]


def video_id(url: str) -> str:
    url = url.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    for p in ID_PATTERNS:
        m = re.search(p, url)
        if m:
            return m.group(1)
    raise ValueError("유튜브 링크에서 영상 ID를 찾지 못했어요: " + url)


def video_title(vid: str) -> str:
    """oEmbed로 제목 가져오기 (키 필요 없음). 실패하면 ID를 제목으로."""
    try:
        q = urllib.parse.urlencode(
            {"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"}
        )
        with urllib.request.urlopen(f"https://www.youtube.com/oembed?{q}", timeout=15) as r:
            return json.load(r).get("title") or vid
    except Exception:
        return vid


# ---------------------------------------------------------------- 자막

SUPADATA_URL = "https://api.supadata.ai/v1/transcript"


def _supadata_get(url: str, key: str):
    req = urllib.request.Request(
        url, headers={"x-api-key": key, "Accept": "application/json", "User-Agent": "word-lab/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"Supadata {e.code}: {body}") from None


def fetch_supadata(vid: str, key: str):
    """Supadata API로 자막을 [(초, 문장), ...] 로 가져와요.

    mode=native: 유튜브에 이미 있는 자막만 써요 (AI 받아쓰기는 크레딧을 많이 써서 끔).
    """
    video_url = f"https://www.youtube.com/watch?v={vid}"
    last_err = None
    for lang in ("en", None):  # 영어 자막 먼저, 없으면 기본 자막
        params = {"url": video_url, "mode": "native"}
        if lang:
            params["lang"] = lang
        try:
            status, data = _supadata_get(f"{SUPADATA_URL}?{urllib.parse.urlencode(params)}", key)
        except RuntimeError as e:
            last_err = e
            continue

        # 오래 걸리는 작업이면 jobId를 주고, 끝날 때까지 기다려야 해요
        job = data.get("jobId") if isinstance(data, dict) else None
        if status == 202 or job:
            for _ in range(60):
                time.sleep(5)
                _, data = _supadata_get(f"{SUPADATA_URL}/{job}", key)
                st = data.get("status")
                if st == "completed":
                    break
                if st == "failed":
                    raise RuntimeError(f"Supadata 작업 실패: {data.get('error')}")
            else:
                raise RuntimeError("Supadata 작업이 5분 안에 끝나지 않았어요.")

        content = data.get("content") if isinstance(data, dict) else None
        if isinstance(content, str) and content.strip():
            return [(0.0, content.strip())]
        if isinstance(content, list) and content:
            # offset 단위는 밀리초
            return [
                (float(c.get("offset", 0)) / 1000.0, c.get("text", ""))
                for c in content
                if c.get("text")
            ]
        last_err = RuntimeError("Supadata가 빈 자막을 돌려줬어요.")
    raise last_err or RuntimeError("Supadata에서 자막을 못 가져왔어요.")


def fetch_transcript(vid: str):
    """영어 자막을 [(초, 문장), ...] 로 가져와요.

    SUPADATA_API_KEY가 있으면 Supadata를 먼저 쓰고, 안 되면 유튜브에서 직접 시도해요.
    """
    errors = []
    key = os.environ.get("SUPADATA_API_KEY", "").strip()
    if key:
        try:
            return fetch_supadata(vid, key)
        except Exception as e:
            errors.append(f"Supadata — {e}")
            print(f"Supadata 실패, 유튜브 직접 시도: {e}", file=sys.stderr)
    try:
        return fetch_youtube(vid)
    except Exception as e:
        errors.append(f"YouTube — {type(e).__name__}: {str(e)[:300]}")
    raise RuntimeError(" / ".join(errors))


def fetch_youtube(vid: str):
    """youtube-transcript-api로 유튜브에서 직접 가져오기 (클라우드 서버에서는 자주 막혀요)."""
    from youtube_transcript_api import YouTubeTranscriptApi

    langs = ["en", "en-US", "en-GB"]
    api = YouTubeTranscriptApi()
    if hasattr(api, "fetch"):  # 1.x 버전
        fetched = api.fetch(vid, languages=langs)
        return [(float(s.start), s.text) for s in fetched]
    raw = YouTubeTranscriptApi.get_transcript(vid, languages=langs)  # 0.x 버전
    return [(float(d["start"]), d["text"]) for d in raw]


TS_LINE = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})$")
SKIP_LINE = re.compile(
    r"^(\d+\s*(시간|분|초)(\s*\d+\s*(분|초))*"  # "25초", "1분 9초"
    r"|\d+\s*(hours?|minutes?|seconds?)(,?\s*\d+\s*(minutes?|seconds?))*"  # "25 seconds"
    r"|(챕터|Chapter)\s*\d+.*)$",
    re.IGNORECASE,
)


def parse_pasted(text: str):
    """유튜브 '스크립트 표시'에서 복사한 텍스트를 [(초, 문장), ...] 로 바꿔요.

    타임스탬프 줄(0:25), '25초' 같은 읽기용 줄, '챕터 2: …' 줄을 알아서 처리해요.
    타임스탬프가 하나도 없으면 전체를 0초짜리 한 덩어리로 돌려줘요.
    """
    items, cur, buf = [], None, []

    def flush():
        if buf:
            items.append((cur or 0.0, " ".join(buf)))
            buf.clear()

    for line in (l.strip() for l in text.splitlines()):
        if not line:
            continue
        m = TS_LINE.match(line)
        if m:
            flush()
            h, mi, s = m.groups()
            cur = int(h or 0) * 3600 + int(mi) * 60 + int(s)
            continue
        if SKIP_LINE.match(line):
            continue
        buf.append(line)
    flush()
    if not items and text.strip():
        items = [(0.0, text.strip())]
    return items


def fmt_time(sec: float) -> str:
    sec = int(sec)
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---------------------------------------------------------------- Claude

SYSTEM = """너는 한국인 미대생(조각 전공, 신체·퍼포먼스 작업)의 영어 듣기 선생님이야.
학생은 일상 영어는 잘 들리지만, 작가 인터뷰·미술 강연에서 쓰는 단어와 긴 문장에서 막혀.

주어진 영어 스크립트를 보고 학생이 공부할 노트를 만들어.
- 쉬운 일상 단어(look, important, people 등)는 빼고, 실제로 막힐 만한 것만 골라.
- 해부학·재료·기법 단어, 미술 담론 단어(agency, legibility 등), 원래 뜻과 미술 맥락의 뜻이 다른 단어를 우선.
- 설명은 모두 한국어로, 짧고 구체적으로.
- quote에는 그 단어가 나온 영상 속 문장을 15단어 이내로 잘라 넣어.
- time은 그 표현이 나온 스크립트 줄의 시작 초(숫자).
- 영상 길이에 맞춰 양을 조절해: 5분 영상이면 단어 10~18개, 표현 6~12개, 긴 문장 3~6개.
  강연처럼 길면 단어 최대 40개, 표현 최대 25개, 긴 문장 최대 10개.
반드시 save_study_notes 도구로 답해."""

TOOL = {
    "name": "save_study_notes",
    "description": "영상 하나에 대한 영어 공부 노트를 저장한다.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary_ko": {
                "type": "string",
                "description": "영상 내용을 한국어 2~3문장으로 요약",
            },
            "words": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "term": {"type": "string"},
                        "pron": {"type": "string", "description": "강세를 대문자로 표시한 발음, 예: KOK-siks"},
                        "meaning_ko": {"type": "string", "description": "기본 뜻"},
                        "in_context_ko": {"type": "string", "description": "이 영상에서의 뜻이나 미술 맥락"},
                        "quote": {"type": "string"},
                        "time": {"type": "number"},
                        "category": {
                            "type": "string",
                            "enum": ["몸·감각", "작업·재료", "개념·이론", "기타"],
                        },
                    },
                    "required": ["term", "meaning_ko", "in_context_ko", "quote", "time", "category"],
                },
            },
            "phrases": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "phrase": {"type": "string"},
                        "meaning_ko": {"type": "string"},
                        "quote": {"type": "string"},
                        "time": {"type": "number"},
                    },
                    "required": ["phrase", "meaning_ko", "quote", "time"],
                },
            },
            "chunks": {
                "type": "array",
                "description": "길어서 안 들렸을 법한 문장. 숨 쉬는 자리마다 ' / ' 로 끊어서",
                "items": {
                    "type": "object",
                    "properties": {
                        "chunked": {"type": "string"},
                        "note_ko": {"type": "string", "description": "문장 구조 설명"},
                        "time": {"type": "number"},
                    },
                    "required": ["chunked", "note_ko", "time"],
                },
            },
        },
        "required": ["summary_ko", "words", "phrases", "chunks"],
    },
}


def make_notes(title: str, items) -> dict:
    import anthropic

    lines = "\n".join(f"[{fmt_time(t)} = {int(t)}초] {txt}" for t, txt in items)
    prompt = f"영상 제목: {title}\n\n스크립트:\n{lines}"
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        tools=[TOOL],
        tool_choice={"type": "tool", "name": "save_study_notes"},
        messages=[{"role": "user", "content": prompt}],
    )
    for block in msg.content:
        if block.type == "tool_use":
            return block.input
    raise RuntimeError("Claude가 노트를 돌려주지 않았어요.")


# ---------------------------------------------------------------- 저장

def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def update_index(entry: dict) -> None:
    path = os.path.join(DATA_DIR, "index.json")
    try:
        with open(path, encoding="utf-8") as f:
            index = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        index = []
    index = [e for e in index if e.get("id") != entry["id"]]
    index.insert(0, entry)
    write_json(path, index)


def process_request(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        req = json.load(f)
    url = req.get("url", "")
    pasted = (req.get("transcript") or "").strip()

    vid = video_id(url)
    title = video_title(vid)
    base = {
        "id": vid,
        "url": f"https://www.youtube.com/watch?v={vid}",
        "title": title,
        "created": now_iso(),
        "request": os.path.basename(path),
    }
    try:
        if pasted:
            items, source = parse_pasted(pasted), "pasted"
        else:
            items, source = fetch_transcript(vid), "youtube"
        if not items:
            raise RuntimeError("스크립트가 비어 있어요.")
        notes = make_notes(title, items)
        data = {**base, "source": source, **notes}
        print(f"완료: {title} ({len(notes.get('words', []))}개 단어)")
    except Exception as e:  # 실패해도 페이지에서 이유를 볼 수 있게 저장
        msg = f"{type(e).__name__}: {e}"
        data = {**base, "error": msg[:800], "needs_paste": not pasted}
        print(f"실패: {title} — {msg}", file=sys.stderr)

    write_json(os.path.join(DATA_DIR, f"{vid}.json"), data)
    update_index(
        {"id": vid, "title": title, "created": data["created"], "error": bool(data.get("error"))}
    )


def main() -> None:
    reqs = sorted(glob.glob(os.path.join(REQ_DIR, "*.json")))
    if not reqs:
        print("처리할 요청이 없어요.")
        return
    for path in reqs:
        try:
            process_request(path)
        except Exception as e:
            print(f"요청 파일을 읽지 못했어요 ({path}): {e}", file=sys.stderr)
        finally:
            os.remove(path)


if __name__ == "__main__":
    main()
