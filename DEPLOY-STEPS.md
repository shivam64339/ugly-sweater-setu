# Deploy steps — Ugly Sweater Setu on a Fly.io Sprite

Deadline: **before midnight PST, Friday 1 Jan 2027 = 2 Jan 2027, 1:30 PM IST**
(official page: https://fly.io/hackmas/). **Apna target: 1 Jan raat tak submit**
— last-minute risk mat lo. Prizes: Grand $2,500 / Second $1,500 /
Ugliest Sweater $1,000 + partner prizes. Winners email se announce honge
4–7 Jan. Payout ka exact method page par nahi diya — jeetne par email me confirm hoga.

Nothing below has been done yet. Account, OAuth consent, posting and final
submission are Shivam's own steps (rules allow AI help for building, and even
say a coding agent may create the Fly account — but Shivam ki haan ke bina
signup nahi hoga).

## Step 1 — Fly.io account (Shivam, ~3 min)
1. https://fly.io par sign up (GitHub se login sabse easy).
2. Free plan automatic milta hai: bina card ke $1 credit, 7 din valid,
   Sprites cover hote hain (docs: https://docs.fly.io/about/free-plan).
   Card mat lagao jab tak zaroorat na pade.

## Step 2 — Code ko GitHub par rakho (submission ko code link chahiye)
- Repo naam suggestion: `ugly-sweater-setu` (public).
- Is folder ki files push karo: `agent.py`, `test_agent.py`, `README.md`,
  `DEPLOY-STEPS.md`, `DEMO-SCRIPT.md`, `SUBMISSION.md`.
- `setu-data.json` push mat karo (personal data file hai).

## Step 3 — flyctl + Sprite banao
```bash
# flyctl install: https://fly.io/docs/flyctl/install/  (v0.5.34+ chahiye)
fly version
fly auth login
fly sprites create ugly-sweater-setu --skip-console --service http:8080
```

## Step 4 — GitHub connector jodo (yahi Hack-mas ki shart hai)
1. Fly dashboard → apni organization → **Connectors** → **Add connection** → **GitHub**.
2. GitHub OAuth consent approve karo.
3. Connector detail page → **Access Configuration** → Name Prefix me
   `ugly-sweater-setu` likho → **Save**.
   (Connectors deny-by-default hote hain; ye step skip kiya to agent ko
   403 milega — docs: https://docs.fly.io/sprites/concepts/connectors)
4. Verify karo:
```bash
fly sprites exec -s ugly-sweater-setu -- sh -lc 'sprite-env connectors find github'
# expect: "match": "connected" aur gateway_base_url
```

## Step 5 — Code Sprite ke andar chalao
```bash
fly sprites exec -s ugly-sweater-setu -- sh -lc \
  'git clone https://github.com/<tumhara-username>/ugly-sweater-setu.git ~/setu && cd ~/setu && python3 -m unittest test_agent -v && python3 agent.py --demo'
```
Phir service register karo taaki Sprite ki URL par agent hamesha mile
(Sprite ke andar shell me; exact flags pehle `--help` se confirm kar lena,
docs: https://docs.fly.io/sprites/quickstart aur
https://docs.fly.io/sprites/concepts/services):
```bash
fly sprites console -s ugly-sweater-setu
# --- ab Sprite ke andar ---
cd ~/setu
sprite-env services create http --port 8080 --cwd ~/setu -- python3 agent.py
# agar ye syntax error de to fallback:
# sprite-env service register http --port 8080 -- python3 agent.py
sprite-env connectors find github
curl -s localhost:8080/api/health
```

## Step 6 — URL public karo + test karo
```bash
fly sprites url ugly-sweater-setu        # Sprite ki URL print karega
fly sprites config update --help         # public karne ka exact flag dekho
# docs ke hisaab se http service ko --url-auth public se public karte hain
```
URL kholo → **Sample try karo** dabao → apna repo
(`<username>/ugly-sweater-setu`) GitHub sync me daalo → cards bane to
connector proof ready hai. Screenshot + 60–90 sec screen recording lo
(DEMO-SCRIPT.md follow karo).

## Step 7 — Post + submit (Shivam)
1. LinkedIn (aur ho sake to X) par SUBMISSION.md wala draft post karo,
   demo video/photo lagao, **@flydotio** tag karo.
2. https://fly.io/hackmas/ par "send us a link" wala submission form kholo:
   code link (GitHub repo) + demo link (post ya Sprite URL) + description
   (SUBMISSION.md me ready hai).
3. Submit karke confirmation ka screenshot le lo.

## Agar kuch atke
- Connector `restricted` dikhe → Step 4 ka access policy Save nahi hua.
- Connector `available` dikhe → GitHub connection bana hi nahi, Step 4 dobara.
- Service start na ho → Sprite ke andar `curl -s localhost:8080/api/health`
  aur service logs check karo; port 8080 aur `0.0.0.0` binding code me fix hai.
- $1 credit khatam ho jaye to ruk jao aur Shivam se poochho — card khud mat lagao.
