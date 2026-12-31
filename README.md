# 🧶 Ugly Sweater Setu

**The sweater is gloriously ugly. The accessibility is not.**

**Live demo:** https://ugly-sweater-setu-catty.sprites.app

A personal deadline agent that lives on a [Fly.io Sprite](https://fly.io/hackmas/)
and uses a **Sprites GitHub connector** — so the GitHub token never enters the
Sprite. Built during Fly.io Hack-mas 2026 (26 Dec 2026 – 1 Jan 2027) by
Shivam Sheth, a third-year B.Tech CSE student in Kanpur who works with his
institute's Training & Placement Cell and builds for Divyangjan
(differently-abled) users.

## Why this agent exists

A student in India gets opportunities as messy forwarded text: hackathon
notices, bounty posts, internship circulars, GitHub issues — each with a
deadline buried somewhere, eligibility in fine print, and dates written five
different ways. Miss the date, miss the opportunity. For a Divyangjan student,
dense small-print notices are an even bigger wall.

Setu ("bridge") turns that mess into one plain-language card per opportunity:

- **Last date + kitne din bache** (days left, IST) in very large type
- **Reward** (`$`, `₹`, `USDC`) pulled out of the text
- **Kaun apply kar sakta hai** — the eligibility lines, verbatim
- **Pehla step** — the action sentences (register / submit / post / upload…)
- A one-paragraph **plain-language summary** it can **read aloud**
  (browser speech synthesis, `en-IN`)

## What makes it an agent, not a form

1. **It fetches work itself.** It discovers the Sprites GitHub connector
   (`sprite-env connectors find github`), calls the GitHub API through the
   connector gateway with *no* `Authorization` header (the gateway attaches
   the credential, per the Sprites docs), and converts open issues into
   deadline cards. PRs are filtered out; re-syncs are de-duplicated.
2. **It remembers.** Cards persist in a JSON file on the Sprite's disk, so
   they survive the Sprite sleeping and waking.
3. **It prioritises.** Every visit opens with a morning briefing: how many
   open items, what is due first, what pays.
4. **It parses Indian reality.** Day-first dates (`11/01/2027` = 11 Jan),
   `4 January 2027`, `January 19, 2027`, ISO dates, `Rs 50,000`, Hinglish UI.
   If no date is found it says so honestly instead of inventing one.

## Accessibility (the serious part under the sweater)

- Large-text toggle, high-contrast toggle
- Read-aloud for the briefing and every card
- Visible keyboard focus, `aria-live` briefing, labelled inputs
- Blinking sweater lights respect `prefers-reduced-motion`
- Works with zero JavaScript frameworks and zero pip installs —
  pure Python 3 standard library, so it runs anywhere a Sprite does

## Run it

```bash
python3 agent.py            # web UI on http://localhost:8080
python3 agent.py --demo     # print a sample briefing in the terminal
python3 -m unittest test_agent -v
```

Local GitHub demo without a Sprite (public repos only, no token):
`ALLOW_PUBLIC_GITHUB=1 python3 agent.py`

## Run it on a Sprite

See [DEPLOY-STEPS.md](DEPLOY-STEPS.md). Short version: create the Sprite,
add the GitHub connector in the Fly dashboard and grant this Sprite access,
clone this repo inside the Sprite, register `agent.py` as the `http`
service on port 8080, make the URL public.

Connector discovery order in code: `GITHUB_GATEWAY_BASE_URL` env override →
`sprite-env connectors find github` → clear setup instructions if missing.

## Honest limitations

- Extraction is rule-based (no LLM key needed): it is predictable and
  testable, but a notice with a truly unusual date format may need the
  date checked by eye — the card always shows the original link/text.
- Sample cards are labelled `SAMPLE:`; nothing here claims real users,
  real winnings, or metrics.
- Built with AI assistance, as Hack-mas rules explicitly allow
  ("Use any AI tools you like to help you build").
