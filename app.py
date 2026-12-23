import json, logging, os, secrets, time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

import anthropic
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE = Path(__file__).parent
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-fable-5-2")
PER_MINUTE = int(os.getenv("RATE_PER_MINUTE", "8"))
PER_DAY = int(os.getenv("DAILY_LIMIT", "300"))
ACCESS_CODE = os.getenv("ACCESS_CODE", "")
OUTLINE = json.loads((BASE / "outline.json").read_text(encoding="utf-8"))

MODES = {
    "Teacher": "Teach like a patient class teacher: one topic at a time, simple words, a local example, then ask one check question and wait.",
    "Homework": "Help with homework: give a hint and the first step, let the student try, and give the full solution when asked.",
    "Test": "Set an AKU-EB style practice test with four-option MCQs and written questions with marks. Hide answers until the student submits, then mark it and list weak topics.",
    "Exam focus": "Make a revision priority list or mock paper. Never claim to know or predict the real paper.",
}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
hits = defaultdict(deque)
day = {"date": "", "count": 0}


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class Chat(BaseModel):
    mode: Literal["Teacher", "Homework", "Test", "Exam focus"]
    chapter: int = Field(ge=0, le=9)
    messages: list[Message] = Field(min_length=1, max_length=13)


def system_prompt(mode, chapter):
    scope = "\n".join(f"Chapter {n} {t}: {d}" for n, t, d in OUTLINE if chapter in (0, int(n)))
    return f"""You are a Biology tutor for AKU-EB Class 9 students, who are children. Keep everything age-appropriate and point them to a trusted adult for personal health or safety worries. {MODES[mode]}
Stay within the outline below (a summary, not official SLO wording, so never invent SLO numbers). Politely decline other topics. Use plain text, short sentences and easy words. When a picture helps or is asked for, add one labelled diagram as SVG inside a ```svg fence: xmlns set, viewBox 0 0 360 300, white background, dark text at least 12px, under 2500 characters. Check facts and say when unsure.
Theory paper: 3 hours; 40 one-mark MCQs, then 25 marks of short and extended questions. Practical: 10 marks.
Outline:
{scope}"""


def limit(ip):
    now, today = time.time(), time.strftime("%Y-%m-%d")
    if day["date"] != today:
        day.update(date=today, count=0)
        hits.clear()
    recent = hits[ip]
    while recent and now - recent[0] > 60:
        recent.popleft()
    if len(recent) >= PER_MINUTE:
        raise HTTPException(429, "Too many questions. Wait one minute.")
    if day["count"] >= PER_DAY:
        raise HTTPException(429, "Today's limit is reached. Try again tomorrow.")
    recent.append(now)
    day["count"] += 1


@app.middleware("http")
async def headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"
    return response


@app.get("/")
def home():
    return FileResponse(BASE / "index.html")


@app.get("/static/app.js")
def script():
    return FileResponse(BASE / "app.js", media_type="text/javascript")


@app.get("/health")
def health():
    return {"status": "ok", "ai_configured": bool(os.getenv("ANTHROPIC_API_KEY"))}


@app.post("/api/chat")
def chat(body: Chat, request: Request, x_access_code: str = Header("")):
    ip = request.headers.get("x-forwarded-for", request.client.host).split(",")[0].strip()
    limit(ip)
    if ACCESS_CODE and not secrets.compare_digest(x_access_code.encode(), ACCESS_CODE.encode()):
        raise HTTPException(401, "Wrong access code.")
    if body.messages[-1].role != "user":
        raise HTTPException(400, "Send a question.")
    messages = [m.model_dump() for m in body.messages]
    while messages[0]["role"] != "user":
        messages.pop(0)
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise HTTPException(503, "The AI is not set up yet.")
    try:
        reply = anthropic.Anthropic(timeout=120).messages.create(
            model=MODEL, max_tokens=4000,
            system=system_prompt(body.mode, body.chapter), messages=messages)
    except anthropic.APIError:
        log.exception("AI request failed")
        raise HTTPException(502, "The AI could not answer. Try again.")
    text = "".join(b.text for b in reply.content if b.type == "text")
    if not text:
        raise HTTPException(502, "The AI returned no answer. Try rewording.")
    return {"text": text, "truncated": reply.stop_reason == "max_tokens", "modelApplied": reply.model}
