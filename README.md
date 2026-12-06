# Climate Regulations Radar

**A weekly, automated briefing on emissions accounting, decarbonisation and climate policy, drawn only from reputable sources and summarised by AI.**

It runs on GitHub Actions every Monday. It reads specialist climate outlets, standard setters and major news organisations, discards anything from unapproved publishers, sorts stories into five practitioner categories, removes duplicates, and has Claude write a summary and a "why it matters" note for each one. The result is a filterable web page (and an optional Telegram post).

| Category | Covers |
|---|---|
| **Emissions accounting** | GHG Protocol, Scope 1/2/3 methods, emission factors, product footprints, financed emissions |
| **Decarbonisation** | Targets and SBTi, transition plans, clean power procurement, electrification, low-carbon technology |
| **Reporting & disclosure** | CSRD/ESRS, ISSB (IFRS S1/S2), California SB 253/261, assurance |
| **Carbon markets & pricing** | EU ETS, CBAM, carbon taxes, voluntary carbon credits |
| **National policy & reports** | NDCs, national GHG inventories, climate laws, COP negotiations, government and agency reports |

Each story is also tagged by country or region (EU, UK, US, China, India, …) and rated **High impact**, **Watch** or **FYI**.

**On the website** the week's editor's note leads beside its key figures, followed by one section per category (High impact stories first, with a "Show more" button for long sections). Dropdowns let visitors pick a **year**, a **week**, a **region**, a **country** and an **impact rating** (with a short explainer of what each rating means), and every past week stays available, so the site builds into a searchable archive over time. A filtered view can be shared as a link (e.g. `…/#year=2026&week=all&region=Europe&country=EU&impact=high`).

> 🔗 **Live site:** https://rachexplores07.github.io/climate-reg-repo/

![Screenshot of the digest page (sample data)](assets/screenshot.png)
<sub>Screenshot rendered from the test fixtures: the headlines and summaries are illustrative placeholders, not real news.</sub>

---

## Why I built this

In sustainability consulting, a lot of time goes into keeping up with fast-moving disclosure rules, which are often revised, delayed and re-scoped. Clients ask "does this change affect our Scope 3 inventory or our reporting date?" well before formal guidance comes out. This tool automates the first pass of that horizon scanning, so the analyst's time goes on interpretation, not on reading feeds.

## How it works

```
 RSS / Google News ──► fetch ──► approved-publisher ──► categorise & score ──► de-duplicate ──► drop already-reported
                                  filter                (topics.yaml)          (fuzzy titles)    (seen.json)
                                                                     │
                     GitHub Pages ◄── render (HTML/MD/JSON) ◄── summarise (Claude, optional)
                                              │
                                              └──► Telegram channel (optional)
```

| Stage | What it does | Where |
|---|---|---|
| **Fetch** | Pulls each source in `config/sources.yaml` over the last *N* days. A source that fails is logged and skipped, so one broken feed never stops the digest. | `src/radar/fetch.py` |
| **Source check** | Direct feeds are hand-picked outlets (Carbon Brief, Climate Home News, Canary Media, ESG Today, XBRL International). Stories found through Google News are kept only if the publisher's domain is in `config/publishers.yaml` (wire services, major newspapers, specialist climate press, standard setters and governments). Every rejected domain is logged. | `fetch.is_reputable` |
| **Quality screen** | Removes vendor marketing (product launches, webinars, hires, awards) and opinion pieces using headline and URL patterns in `config/topics.yaml → exclude`. Announcements by regulators and standard setters are never caught by these patterns. With an AI key, Claude also labels every story's type and drops **opinion**, **vendor marketing** and **routine company announcements** (individual loans, funds or deals with no wider significance). Everything removed is listed, with the reason, in that week's JSON file. | `classify.exclusion`, `summarise.py` |
| **Categorise** | Scores each story against the five categories in `config/topics.yaml` and assigns the highest-scoring one. Keywords match whole words only (so "CARB" isn't found in "carbonate"), and capitalised keywords match only in capitals (so "us" isn't read as the US). Broad political words only count when the story is also about climate. Each category is capped so none crowds out the others. | `src/radar/classify.py` |
| **Impact rating** | Flags **High** (adopted, delayed, final rule, court ruling), **Watch** (consultation, exposure draft, guidance) or **FYI**. | `config/topics.yaml → impact_signals` |
| **De-duplicate** | Collapses the same story reported by several outlets and keeps the most authoritative source. | `classify.dedupe` |
| **AI summaries** | With an `ANTHROPIC_API_KEY`, Claude writes for every story a 25–45 word summary and a *"why it matters for an emissions/decarbonisation/disclosure team"* note, double-checks the category and impact rating (it may only pick a category that exists), adds a one-line theme for each category, and writes an editor's note for the week. It's told to use only the headline and description it's given and not to add outside facts. Without a key, the feed's own text is used, so it still runs for free. | `src/radar/summarise.py` |
| **Publish** | Writes a Markdown digest and a JSON file per week, then rebuilds `docs/index.html` (GitHub Pages) from every week's data, so the year/week/country dropdowns cover the full archive. A second run in the same week adds to that week instead of replacing it. It also rebuilds the Carbon Concepts 101 tab from `content/explainers/`. | `src/radar/render.py`, `src/radar/explainers.py` |
| **Notify** | Posts High-impact and Watch items to Telegram, grouped by category, split to fit Telegram's message-size limit. | `src/radar/notify.py` |

### Design choices

- **Reputable sources only.** An allowlist, not a blocklist: an unknown publisher is excluded until someone decides to add it.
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

1. Push this folder to a new **public** GitHub repo.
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

- **Sources:** add an RSS feed or Google News query to `config/sources.yaml`.
- **Approved publishers:** add or remove domains in `config/publishers.yaml`.
- **Categories:** edit keywords, or add a new category block, in `config/topics.yaml`. The AI picks up new categories automatically from their `label` and `description`.
- **Schedule:** edit the `cron` line in `.github/workflows/weekly-digest.yml`.
- **Carbon Concepts 101:** each plain-language guide on that tab is one Markdown file in `content/explainers/`, with an optional diagram (see below).
- **Emissions game:** the company, activities, emission factors and cut-the-footprint options for the emissions accounting game are all in `content/game/scope-game.yaml` (see below).

### Add or edit a Carbon Concepts 101 guide

The site has four tabs: **Weekly briefing** (`docs/index.html`), **Carbon Concepts 101** (`docs/explainers.html`), the **Emissions game** (`docs/scope-game.html`) and **Carbon prices** (`docs/carbon-prices.html`). To add a guide,
create a file such as `content/explainers/net-zero.md` (the file name becomes its link, `explainers.html#net-zero`):

```markdown
---
title: Net zero
short: One sentence that answers the question on its own.
group: Targets                    # small label above the title (optional)
order: 60                         # lower numbers come first (optional)
updated: 2026-12-05               # shown as "Updated 5 December 2026"; change it when you edit (optional)
facts:                            # "At a glance" rows (optional)
  - [Set by, Companies and governments]
  - [Example, "UK: net zero by 2050"]   # quote text that contains a colon
related: [carbon-offsets, scope-emissions]   # other explainers, by file name (optional)
sources:                          # further reading (optional)
  - [Net Zero Tracker, https://zerotracker.net/]
figure: Caption under the diagram (optional)
---
## How it works

Plain paragraphs, `## ` subheadings, `- ` or `1. ` lists, **bold**, *italic* and [links](https://example.org).
```

To add a diagram, save an SVG as `content/explainers/diagrams/net-zero.svg` (same name as the guide). It is placed
under the guide's one-line answer and can use the page's colours through classes such as `f-acc` and `s-ink`: copy
one of the starter diagrams as a template so it also works in dark mode. The four-step "big picture" strip at the top
of the page are set in `content/explainers/_overview.yaml`: one for how climate rules reach a company, one for the global rules
(COPs, Paris, the SDGs). Add the new guide's file name to a step's `links`, and it appears under that strip.

You can do all of this straight in GitHub's web editor. When the change reaches `main`, the *Carbon Concepts 101 page* workflow
rebuilds the page within a minute or two (the weekly digest also rebuilds it). Files whose name starts with `_` are
treated as drafts and left out. To preview locally: `PYTHONPATH=src python -m radar.explainers && open docs/explainers.html`.

### Grounds for Change: the emissions accounting game

The **Emissions game** tab (`docs/scope-game.html`) lets visitors try corporate emissions accounting as the new Head of
Sustainability at a fictional coffee company, in three rounds:

1. **Sort the inventory:** put 12 activities into Scope 1, 2 or 3, with instant feedback and the GHG Protocol category.
2. **Do the maths:** work out tonnes for one activity per scope (activity data × emission factor ÷ 1,000), then guess Scope 3's share.
3. **Cut the footprint:** spend a budget on projects to hit a 20% target, learning along the way that some choices move
   emissions between scopes, that certificates change only market-based Scope 2, and that carbon credits never reduce the inventory.

It scores out of 100 and links back to the guides. Every number is illustrative, and the page says so. To change the company,
factors, costs or options, edit `content/game/scope-game.yaml`; the comments at its top explain each field, and
`tests/test_game.py` checks that the 20% target is still reachable. The game is plain HTML and JavaScript (`src/radar/scope_game.js`)
with no outside requests. To preview locally: `PYTHONPATH=src python -m radar.game && open docs/scope-game.html`.

### Carbon prices: the carbon tax and ETS tracker

The **Carbon prices** tab (`docs/carbon-prices.html`) lists every carbon tax and emissions trading system (ETS) on the
[World Bank Carbon Pricing Dashboard](https://carbonpricingdashboard.worldbank.org/compliance/price): its price in US$ per tonne,
the price in local currency, the share of the jurisdiction's emissions it covers, and a small chart of its price over time.
Visitors can search and filter by type and region, and show instruments that have ended. It links to the ETS and carbon tax
guides and to the official sources.

It is built separately from the news code, by `src/radar/carbon_prices.py`, from one data file, `data/carbon_prices.json`.

How fresh it is: the World Bank updates the dashboard in full each May, with its
[State and Trends of Carbon Pricing](https://www.worldbank.org/en/publication/state-and-trends-of-carbon-pricing) report, and at irregular
times in between. Prices are as of 1 April each year, not daily market prices. The *Carbon prices page* workflow checks for new
data on the 1st of each month (or when you press "Run workflow"). It changes the page's "Updated" date only when the figures change.

The dashboard has bot protection, so the monthly check may be turned away. When that happens, the saved data is kept and the workflow
log says so. To refresh by hand:

1. Open the [compliance price page](https://carbonpricingdashboard.worldbank.org/compliance/price) in a browser and save it
   (File > Save Page As, "Webpage, HTML only").
2. Run `PYTHONPATH=src python -m radar.carbon_prices --from-html ~/Downloads/price.html --release "May 2027"`, naming the release shown on
   the dashboard's [About page](https://carbonpricingdashboard.worldbank.org/about-us#download-data).
3. Commit `data/carbon_prices.json` and `docs/carbon-prices.html`.

To preview locally: `PYTHONPATH=src python -m radar.carbon_prices && open docs/carbon-prices.html`.

## Roadmap

- [x] Telegram delivery
- [ ] Email or Slack delivery
- [ ] Track deadlines that are mentioned (e.g. "comments close 28 Feb") in a calendar file
- [ ] Classifier evaluation: hand-label 100 items and report precision and recall of the keyword filter
- [ ] Add official sources directly (EUR-Lex, CARB rulemaking pages) through page-change detection
- [ ] Email newsletter version of the weekly digest
- [ ] Live tracker of carbon tax and ETS prices, using the World Bank Carbon Pricing Dashboard
- [x] An explainer section on carbon policy concepts in plain language

---

*Not legal advice. Always check the primary source before acting on it.*
