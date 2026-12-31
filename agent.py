#!/usr/bin/env python3
"""Ugly Sweater Setu - a personal, accessibility-first deadline agent.

Built for Fly.io Hack-mas 2026 (26 Dec 2026 - 1 Jan 2027).
Runs on a Fly.io Sprite. Uses a Sprites *GitHub connector* so the GitHub
token never enters the Sprite: the agent discovers the connector gateway
(`sprite-env connectors find github`) and calls the GitHub API through it
with no Authorization header, exactly as the Sprites docs describe.

What it does for its owner (a student who juggles placements, hackathons
and content, and builds for Divyangjan / differently-abled users):
  1. Paste any messy notice / opportunity text -> it extracts the deadline,
     reward, eligibility lines and action steps, and makes a plain-language
     card with a big countdown in IST.
  2. Pulls open GitHub issues through the connector and turns them into
     the same kind of deadline cards (bounties, applications, tasks).
  3. Keeps everything in a JSON file on the Sprite's persistent disk, so
     the agent remembers across sleeps and restarts.
  4. Morning briefing: what is due first, what pays, what to do next.
  5. The sweater is gloriously ugly; the accessibility is not. Large text,
     high contrast, read-aloud, keyboard focus, reduced-motion support.

Pure Python 3 standard library. No pip installs, no API keys in the Sprite.
Run:  python3 agent.py            (web UI on port 8080)
      python3 agent.py --demo     (print a briefing from sample data)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30), name="IST")
DATA_FILE = Path(os.environ.get("SETU_DATA", Path(__file__).with_name("setu-data.json")))

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


# ---------------------------------------------------------------- parsing --
def _mkdate(day: int, mon: int, year: int) -> date | None:
    try:
        return date(year, mon, day)
    except ValueError:
        return None


def find_dates(text: str) -> list[date]:
    """Extract dates in the formats Indian college notices actually use."""
    found: list[date] = []
    t = text.lower()
    # 4 Jan 2027 / 4th January, 2027 / 4-Jan-2027
    for d, mon, y in re.findall(
            r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-]+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s,\-]+(\d{4})\b", t):
        dt = _mkdate(int(d), MONTHS[mon], int(y))
        if dt:
            found.append(dt)
    # January 4, 2027 / Jan 4 2027
    for mon, d, y in re.findall(
            r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s]+(\d{1,2})(?:st|nd|rd|th)?[\s,]+(\d{4})\b", t):
        dt = _mkdate(int(d), MONTHS[mon], int(y))
        if dt:
            found.append(dt)
    # 04/01/2027 or 04-01-2027  (day-first, as used in India)
    for d, m, y in re.findall(r"\b(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})\b", t):
        dt = _mkdate(int(d), int(m), int(y))
        if dt:
            found.append(dt)
    # 2027-01-04 (ISO)
    for y, m, d in re.findall(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t):
        dt = _mkdate(int(d), int(m), int(y))
        if dt:
            found.append(dt)
    return sorted(set(found))


def find_money(text: str) -> list[str]:
    out = []
    for m in re.findall(r"(?:\$|US\$|USD\s?|₹|Rs\.?\s?|INR\s?)\s?[\d,]+(?:\.\d+)?(?:\s?(?:USDC|USD|INR|lakh|k))?", text):
        m = m.strip()
        if m and m not in out:
            out.append(m)
    for m in re.findall(r"\b[\d,]+(?:\.\d+)?\s?(?:USDC|USDG)\b", text):
        if m not in out:
            out.append(m)
    return out[:4]


ELIGIBILITY_HINTS = ("eligible", "eligibility", "open to", "students", "india",
                     "global", "team of", "solo", "final year", "third year",
                     "b.tech", "anyone", "residents", "only for")
ACTION_HINTS = ("submit", "register", "apply", "post", "upload", "fill",
                "join", "create", "record", "send", "complete", "build",
                "sign up", "attend", "share", "tag")


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip(" -*•\t") for p in parts if len(p.strip()) > 12]


def parse_notice(text: str, source: str = "pasted", url: str = "",
                 today: date | None = None) -> dict:
    """Turn messy notice text into one plain-language deadline card."""
    today = today or datetime.now(IST).date()
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    title = (lines[0][:110] if lines else "Untitled notice")
    dates = find_dates(text)
    future = [d for d in dates if d >= today]
    deadline = future[0] if future else (dates[-1] if dates else None)
    sents = _sentences(text)
    eligibility = [s for s in sents if any(h in s.lower() for h in ELIGIBILITY_HINTS)][:3]
    actions = [s for s in sents if any(s.lower().startswith(h) or f" {h} " in f" {s.lower()} "
                                       for h in ACTION_HINTS)][:5]
    money = find_money(text)
    days_left = (deadline - today).days if deadline else None
    if days_left is None:
        urgency = "no-date"
    elif days_left < 0:
        urgency = "overdue"
    elif days_left <= 2:
        urgency = "urgent"
    elif days_left <= 7:
        urgency = "soon"
    else:
        urgency = "later"
    if deadline and days_left is not None and days_left >= 0:
        when = f"{deadline.strftime('%d %b %Y')} ({days_left} din bache / days left)"
    elif deadline:
        when = f"{deadline.strftime('%d %b %Y')} (date nikal gayi / passed)"
    else:
        when = "koi date nahi mili / no date found - notice dobara check karo"
    plain = (f"{title}. Last date: {when}."
             + (f" Reward/prize: {', '.join(money)}." if money else "")
             + (f" Kaun apply kar sakta hai: {eligibility[0]}" if eligibility else "")
             + (f" Pehla step: {actions[0]}" if actions else ""))
    return {
        "id": uuid.uuid4().hex[:10],
        "title": title,
        "source": source,
        "url": url,
        "deadline": deadline.isoformat() if deadline else None,
        "days_left": days_left,
        "urgency": urgency,
        "money": money,
        "eligibility": eligibility,
        "actions": actions,
        "plain": plain,
        "done": False,
        "created": datetime.now(IST).isoformat(timespec="seconds"),
    }


# ------------------------------------------------------------------ store --
class Store:
    """Tiny persistent memory on the Sprite's disk (survives sleep)."""

    def __init__(self, path: Path = DATA_FILE):
        self.path = path
        self.cards: list[dict] = []
        if path.exists():
            try:
                self.cards = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                self.cards = []

    def save(self) -> None:
        self.path.write_text(json.dumps(self.cards, indent=2, ensure_ascii=False),
                             encoding="utf-8")

    def add(self, card: dict) -> dict:
        # de-dupe on title+deadline so re-syncing GitHub does not spam cards
        for c in self.cards:
            if c["title"] == card["title"] and c.get("deadline") == card.get("deadline"):
                return c
        self.cards.append(card)
        self.save()
        return card

    def mark_done(self, card_id: str) -> bool:
        for c in self.cards:
            if c["id"] == card_id:
                c["done"] = True
                self.save()
                return True
        return False

    def sorted_cards(self, today: date | None = None) -> list[dict]:
        today = today or datetime.now(IST).date()
        live = []
        for c in self.cards:
            c = dict(c)
            if c.get("deadline"):
                c["days_left"] = (date.fromisoformat(c["deadline"]) - today).days
            live.append(c)
        return sorted(live, key=lambda c: (c["done"], c["days_left"] is None,
                                           c["days_left"] if c["days_left"] is not None else 9999))


def briefing(cards: list[dict]) -> str:
    open_cards = [c for c in cards if not c["done"]]
    if not open_cards:
        return "Sab clear hai. Koi open deadline nahi. Sweater pehno, chai piyo."
    lines = [f"Namaste! {len(open_cards)} open kaam hain. Sabse pehle ye:"]
    for c in open_cards[:5]:
        dl = c.get("deadline") or "date?"
        money = f" [{', '.join(c['money'])}]" if c.get("money") else ""
        lines.append(f"- {c['title']} | last date {dl} "
                     f"({c['days_left']} din){money}")
    return "\n".join(lines)


# ------------------------------------------------- Sprites GitHub connector --
def discover_gateway(provider: str = "github") -> str | None:
    """Find the Sprites connector gateway for a provider.

    Order: explicit env override, then `sprite-env connectors find <provider>`
    inside the Sprite (Sprites 2 docs). Returns the gateway base URL or None.
    The provider token is never seen by this process.
    """
    env = os.environ.get(f"{provider.upper()}_GATEWAY_BASE_URL")
    if env:
        return env.rstrip("/")
    try:
        proc = subprocess.run(["sprite-env", "connectors", "find", provider],
                              capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = proc.stdout or ""
    # sprite-env may print JSON (possibly with a human-readable preamble)
    for blob in (out, out[out.find("{"):]):
        try:
            data = json.loads(blob)
        except ValueError:
            continue
        if data.get("match") == "connected":
            url = (data.get("connector") or {}).get("gateway_base_url")
            if url:
                return url.rstrip("/")
        return None
    m = re.search(r"https?://[^\s\"']*gateway[^\s\"']*", out)
    return m.group(0).rstrip("/") if m else None


def _get_json(url: str) -> object:
    # No Authorization header: the Sprites gateway attaches the credential.
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "ugly-sweater-setu"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_issues(repo: str, gateway: str | None = None,
                        fetcher=None) -> tuple[list[dict], str]:
    """Open issues of owner/repo -> deadline cards, via the connector.

    Locally (no Sprite), set ALLOW_PUBLIC_GITHUB=1 to read a public repo
    through api.github.com with no token, just to try the demo.
    """
    if not re.fullmatch(r"[\w.\-]+/[\w.\-]+", repo or ""):
        raise ValueError("repo must look like owner/name")
    gateway = gateway or discover_gateway("github")
    if gateway:
        url = f"{gateway}/repos/{repo}/issues?state=open&per_page=20"
        via = "Sprites GitHub connector (token never entered this Sprite)"
    elif os.environ.get("ALLOW_PUBLIC_GITHUB") == "1":
        url = f"https://api.github.com/repos/{repo}/issues?state=open&per_page=20"
        via = "public GitHub API (local demo mode, no token)"
    else:
        raise RuntimeError(
            "GitHub connector not found. In the Fly dashboard: your org -> "
            "Connectors -> Add connection -> GitHub, approve OAuth, then grant "
            "this Sprite access (name prefix) and Save. Then run: "
            "sprite-env connectors find github  (expect match: connected)")
    issues = (fetcher or _get_json)(url)
    cards = []
    for issue in issues if isinstance(issues, list) else []:
        if "pull_request" in issue:      # issues endpoint also returns PRs
            continue
        body = issue.get("body") or ""
        text = f"{issue.get('title', 'GitHub issue')}\n{body}"
        cards.append(parse_notice(text, source=f"github:{repo}",
                                  url=issue.get("html_url", "")))
    return cards, via


SAMPLE_NOTICES = [
    # Clearly-labelled samples so the demo works before any real sync.
    "SAMPLE: TokenPocket Holiday Creator Challenge\n"
    "Global creator challenge, open to students in India. Prize pool 1000 USDC. "
    "Submit your post link before 4 January 2027. Record a short video, "
    "post it with the hashtags, and submit the form.",
    "SAMPLE: Campus hackathon registration\n"
    "Team of 2-4 students, B.Tech students eligible. Register your team and "
    "upload the idea deck by 11/01/2027. Winners get Rs 50,000 and swag.",
    "SAMPLE: Internship application window\n"
    "Third year and final year students can apply. Fill the form and upload "
    "your resume before January 19, 2027.",
]


# --------------------------------------------------------------------- UI --
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ugly Sweater Setu - personal deadline agent</title>
<style>
 :root{--fs:19px}
 body{font-family:Verdana,Geneva,sans-serif;font-size:var(--fs);line-height:1.55;
  margin:0;color:#141414;background:
  repeating-linear-gradient(45deg,#0b6e2f 0 46px,#b3001b 46px 92px,#f4c20d 92px 138px,#123a8f 138px 184px)}
 body.contrast{background:#000;color:#fff}
 main{max-width:880px;margin:0 auto;padding:18px}
 .panel{background:#fffdf4;border:6px dashed #b3001b;border-radius:22px;
  padding:22px;margin:18px 0;box-shadow:0 6px 0 #123a8f}
 body.contrast .panel{background:#000;color:#fff;border-color:#ffe600;box-shadow:none}
 h1{font-size:2.1em;margin:.1em 0} .tag{font-weight:bold}
 .lights{font-size:1.5em;letter-spacing:.35em}
 @media (prefers-reduced-motion:no-preference){
   .lights span{animation:blink 1.1s infinite alternate}
   .lights span:nth-child(2n){animation-delay:.35s}
   .lights span:nth-child(3n){animation-delay:.7s}
   @keyframes blink{from{opacity:.25}to{opacity:1}}}
 textarea,input{width:100%;font-size:1em;padding:12px;border:3px solid #141414;border-radius:12px;box-sizing:border-box}
 button{font-size:1em;font-weight:bold;padding:12px 20px;margin:6px 6px 6px 0;
  border:3px solid #141414;border-radius:999px;background:#f4c20d;color:#141414;cursor:pointer}
 button:focus-visible,a:focus-visible,textarea:focus-visible,input:focus-visible{
  outline:5px solid #123a8f;outline-offset:3px}
 .card{border:4px solid #0b6e2f;border-radius:16px;padding:16px;margin:14px 0;background:#fff}
 body.contrast .card{background:#111;border-color:#ffe600}
 .urgent{border-color:#b3001b}.soon{border-color:#e07b00}
 .big{font-size:1.7em;font-weight:bold}
 .done{opacity:.55;text-decoration:line-through}
 .sr{position:absolute;left:-9999px}
</style></head><body><main>
<div class="panel">
 <div class="lights" aria-hidden="true"><span>🔴</span><span>🟡</span><span>🟢</span><span>🔵</span><span>🟣</span><span>🔴</span><span>🟡</span><span>🟢</span></div>
 <h1>🧶 Ugly Sweater Setu</h1>
 <p class="tag">The sweater is gloriously ugly. The accessibility is not.</p>
 <p>Main tumhara personal deadline agent hoon, ek Fly.io Sprite par rehta hoon.
 Paste any messy notice - hackathon, bounty, internship, college circular -
 and I turn it into a plain-language card: last date, kitne din bache, reward,
 kaun apply kar sakta hai, aur pehla step. I can also pull your open GitHub
 issues through a Sprites connector, so your GitHub token never enters this Sprite.</p>
 <button onclick="toggleText()">Bada text / Large text</button>
 <button onclick="document.body.classList.toggle('contrast')">High contrast</button>
 <button onclick="readBriefing()">🔊 Briefing suno / Read aloud</button>
 <p id="briefing" aria-live="polite"></p>
</div>
<div class="panel">
 <h2>Notice paste karo</h2>
 <label for="notice">Notice ya opportunity ka text</label>
 <textarea id="notice" rows="7" placeholder="Yahan pura notice paste karo..."></textarea>
 <button onclick="addNotice()">Card banao</button>
 <button onclick="addSample()">Sample try karo</button>
 <h2>GitHub se lao (Sprites connector)</h2>
 <label for="repo">Repository (owner/name)</label>
 <input id="repo" placeholder="shivam64339/skillmatch-ai">
 <button onclick="syncGithub()">Open issues sync karo</button>
 <p id="status" role="status"></p>
</div>
<div class="panel"><h2>Tumhare cards</h2><div id="cards"></div></div>
<script>
let big=false;
function toggleText(){big=!big;document.documentElement.style.setProperty('--fs',big?'25px':'19px')}
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',
 headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
 return r.json()}
function esc(s){const d=document.createElement('div');d.textContent=s||'';return d.innerHTML}
async function refresh(){const d=await api('/api/cards');
 document.getElementById('briefing').textContent=d.briefing;
 document.getElementById('cards').innerHTML=d.cards.map(c=>`
  <article class="card ${c.urgency} ${c.done?'done':''}">
   <h3>${esc(c.title)}</h3>
   <p class="big">${c.days_left===null?'Date nahi mili':c.days_left<0?'Date nikal gayi':c.days_left+' din bache'}
   <span>(${esc(c.deadline||'no date')})</span></p>
   ${c.money.length?`<p><strong>Reward:</strong> ${esc(c.money.join(', '))}</p>`:''}
   <p>${esc(c.plain)}</p>
   ${c.actions.length?`<p><strong>Steps:</strong></p><ul>${c.actions.map(a=>`<li>${esc(a)}</li>`).join('')}</ul>`:''}
   ${c.url?`<p><a href="${esc(c.url)}">Original link kholo</a></p>`:''}
   <button onclick="speak('${c.id}')">🔊 Suno</button>
   ${c.done?'':'<button onclick="done(\\''+c.id+'\\')">Ho gaya ✓</button>'}
  </article>`).join('')||'<p>Abhi koi card nahi. Upar notice paste karo.</p>';
 window._cards=d.cards}
function speak(id){const c=(window._cards||[]).find(x=>x.id===id);
 if(c)talk(c.plain)}
function talk(t){speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(t);
 u.lang='en-IN';u.rate=.95;speechSynthesis.speak(u)}
async function readBriefing(){const d=await api('/api/cards');talk(d.briefing)}
async function addNotice(){const t=document.getElementById('notice').value;
 const d=await api('/api/add',{text:t});
 document.getElementById('status').textContent=d.error||'Card ban gaya!';
 refresh()}
async function addSample(){await api('/api/sample',{});refresh()}
async function syncGithub(){const repo=document.getElementById('repo').value.trim();
 document.getElementById('status').textContent='Sync ho raha hai...';
 const d=await api('/api/github',{repo});
 document.getElementById('status').textContent=d.error||('Sync ho gaya: '+d.added+' cards, via '+d.via);
 refresh()}
async function done(id){await api('/api/done',{id});refresh()}
refresh();
</script></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    store = Store()

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json")

    def do_GET(self):  # noqa: N802
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/api/cards":
            cards = self.store.sorted_cards()
            self._json({"cards": cards, "briefing": briefing(cards)})
        elif self.path == "/api/health":
            gw = discover_gateway("github")
            self._json({"ok": True, "cards": len(self.store.cards),
                        "github_connector": "connected" if gw else "not-found",
                        "time_ist": datetime.now(IST).isoformat(timespec="seconds")})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):  # noqa: N802
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, OSError):
            return self._json({"error": "bad JSON"}, 400)
        try:
            if self.path == "/api/add":
                text = (payload.get("text") or "").strip()
                if len(text) < 15:
                    return self._json({"error": "Thoda bada notice paste karo (15+ characters)."}, 400)
                return self._json({"card": self.store.add(parse_notice(text))})
            if self.path == "/api/sample":
                added = [self.store.add(parse_notice(s, source="sample"))
                         for s in SAMPLE_NOTICES]
                return self._json({"added": len(added)})
            if self.path == "/api/github":
                cards, via = fetch_github_issues((payload.get("repo") or "").strip())
                for c in cards:
                    self.store.add(c)
                return self._json({"added": len(cards), "via": via})
            if self.path == "/api/done":
                ok = self.store.mark_done(payload.get("id") or "")
                return self._json({"ok": ok}, 200 if ok else 404)
            return self._json({"error": "not found"}, 404)
        except (ValueError, RuntimeError) as exc:
            return self._json({"error": str(exc)}, 400)

    def log_message(self, fmt, *args):  # keep Sprite logs readable
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> None:
    ap = argparse.ArgumentParser(description="Ugly Sweater Setu personal agent")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    ap.add_argument("--demo", action="store_true", help="print a sample briefing and exit")
    args = ap.parse_args()
    if args.demo:
        cards = sorted((parse_notice(s, source="sample") for s in SAMPLE_NOTICES),
                       key=lambda c: (c["days_left"] is None, c["days_left"] or 9999))
        print(briefing(cards))
        for c in cards:
            print("\n*", c["plain"])
        return
    print(f"Ugly Sweater Setu listening on 0.0.0.0:{args.port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
