# Climate Reg Radar

**A weekly, automated digest of sustainability-reporting and GHG-accounting regulation**:
CSRD/ESRS, ISSB (IFRS S1/S2), California SB 253/261, SBTi, the GHG Protocol, CBAM and carbon markets.

It runs on GitHub Actions every Monday. It reads trade-press and standards feeds, keeps only what matters to an emissions accounting or decarbonisation team, removes duplicate stories, rates each item's impact and publishes a filterable web page.

> 🔗 **Live digest:** `https://<your-username>.github.io/climate-reg-radar/`

![Screenshot of the digest page (sample data)](assets/screenshot.png)
<sub>Screenshot rendered from the test fixtures, so the headlines are placeholders.</sub>

---

## Why I built this

In sustainability consulting, a lot of time goes into keeping up with fast-moving disclosure rules, which are often revised, delayed and re-scoped. Clients ask "does this change affect our Scope 3 inventory or our reporting date?" well before formal guidance comes out. This tool automates the first pass of that horizon scanning, so the analyst's time goes on interpretation, not on reading feeds.

## How it works

```
 RSS / Google News feeds ──► fetch ──► classify & score ──► de-duplicate ──► drop already-reported
                                         (topic taxonomy)     (fuzzy titles)     (seen.json)
                                                                     │
                     GitHub Pages ◄── render (HTML/MD/JSON) ◄── summarise (Claude, optional)
                                              │
                                              └──► Telegram channel (optional)
```

| Stage | What it does | Where |
|---|---|---|
| **Fetch** | Pulls each source in `config/sources.yaml` over the last *N* days. A source that fails is logged and skipped, so one broken feed never stops the digest. | `src/radar/fetch.py` |
| **Classify** | Scores each item against a practitioner taxonomy (`config/topics.yaml`). Keywords are matched as whole words, so "CARB" doesn't match "carbonate". A keyword in the headline counts double. Items below `min_score` are dropped. | `src/radar/classify.py` |
| **Impact rating** | Flags **High** (adopted, delayed, final rule, court ruling), **Watch** (consultation, exposure draft, guidance) or **FYI**. | `config/topics.yaml → impact_signals` |
| **De-duplicate** | Collapses the same story reported by several outlets and keeps the most authoritative source. | `classify.dedupe` |
| **Summarise** | If an `ANTHROPIC_API_KEY` is set, Claude writes a short summary, a *"why it matters for an emissions/disclosure team"* note, an impact check and an editor's note. Without a key, it falls back to the feed text, so it runs for free. | `src/radar/summarise.py` |
| **Publish** | Writes `docs/index.html` (GitHub Pages), a page per week, a Markdown digest and a machine-readable JSON file. | `src/radar/render.py` |
| **Notify** | Posts the High-impact and Watch items to a Telegram chat or channel, split to fit Telegram's message-size limit. | `src/radar/notify.py` |

### Design choices

- **Rules first, then the LLM.** Relevance filtering is deterministic and traceable: every item stores the keywords that matched (`matched` in the JSON). The LLM only writes the summaries and refines the impact rating, which keeps costs low and makes the output easier to audit.
- **Configuration, not code.** Adding a jurisdiction or a new standard means editing YAML, not Python.
- **Fails gracefully.** No API key, a dead feed or an LLM error each still produce a digest.
- **Links to sources, not copies.** Summaries are written fresh and every headline links to the original publisher.

## Run it yourself

```bash
pip install -r requirements.txt
export PYTHONPATH=src
python -m radar                   # live feeds, last 7 days
python -m radar --days 30 --no-llm --ignore-seen

# offline demo with made-up sample feeds
python tests/sample_feeds.py && python -m radar --fixtures tests/fixtures --no-llm --ignore-seen
open docs/index.html
```

Tests: `python -m pytest -q tests`

## Deploy on GitHub (about 5 minutes)

1. Push this folder to a new **public** repo called `climate-reg-radar`.
2. **Settings → Pages:** set Source to *Deploy from a branch*, branch `main`, folder `/docs`.
3. *(Optional)* **Settings → Secrets and variables → Actions:** add the secret `ANTHROPIC_API_KEY` for AI summaries.
4. **Actions → Weekly digest → Run workflow** to build the first issue now. After that it runs every Monday.

### Optional: post each digest to Telegram

1. In Telegram, message **@BotFather** and send `/newbot`. Copy the **bot token** it gives you.
2. Choose where the digest should go:
   - **A public channel** (others can subscribe): create the channel, add your bot as an **admin** with permission to post, and use `@yourchannelname` as the chat ID.
   - **Just you**: send your bot any message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `message.chat.id`.
3. Add two repo secrets: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
4. Run the workflow. High-impact and Watch items are posted, with a link to the full page. To list FYI items too, set the repo **variable** `TELEGRAM_INCLUDE_FYI` to `true`.

If the secrets aren't set, the Telegram step is skipped. If sending fails, the run logs a warning and the web digest still publishes.

## Customise

- **Sources:** add any RSS feed or Google News query to `config/sources.yaml`.
- **Topics:** add keywords or a new topic block to `config/topics.yaml`.
- **Schedule:** edit the `cron` line in `.github/workflows/weekly-digest.yml`.

## Roadmap

- [x] Telegram delivery
- [ ] Email or Slack delivery
- [ ] Track deadlines that are mentioned (e.g. "comments close 28 Feb") in a calendar file
- [ ] Classifier evaluation: hand-label 100 items and report precision and recall of the keyword filter
- [ ] Add official sources directly (EUR-Lex, CARB rulemaking pages) through page-change detection

---

*Not legal advice. Always check the primary source before acting on it.*
