# company-briefs

Given a company name and website, produce a short research brief (what they sell, who they sell to, anything notable) in which **every fact carries the sentence from the website that supports it, and the URL**.

## Why the facts can be trusted

The model never writes the evidence. Each page is cleaned and split into numbered sentences; the model returns claims that point at sentence numbers; the code looks the sentences up. A quote therefore cannot be paraphrased or invented, and the "true fact dropped because the quote was reworded" problem does not exist.

A fact is dropped, and counted, when it:

- cites no sentence, or a sentence number that does not exist;
- cites a sentence that is not found in the cleaned text of its page (checked against the page, not against the list);
- states a figure ("1,200 stores", "2019") that its cited sentences do not contain.

What this does not prove: that the claim follows from the quote. The quote is real and on the page; whether "sells to enterprises" is a fair reading of it is what the hand check of a sample is for. Keeping the claim next to its quote makes that check take seconds.

## What it does

1. Fetches the homepage, and the About page when the homepage links to one (`/about`, `/about-us`, `/company`, `/our-story`, `/a-propos`, ...).
2. Falls back to a headless browser (Playwright) when the plain HTML has almost no visible text, or little text plus the empty mount point of a JS app (`id="root"`, `__next`, ...), or when the plain request fails.
3. Removes `<head>`, scripts, menus, footers, forms, buttons, and elements whose class, id or role marks a cookie banner, popup or sidebar.
4. Sends the numbered sentences to the model (Anthropic or OpenAI, chosen in the environment) and validates the reply with Pydantic.
5. Verifies every fact as described above.

Several companies run at once (`--workers`). Network errors, HTTP 429 and 5xx are retried with backoff; API errors are retried by the SDK and then by the module, as is a malformed reply. A company that keeps failing is written with `ok: false` and the reason, and the run continues.

## Run

```bash
pip install -r requirements.txt
playwright install chromium

export ANTHROPIC_API_KEY=...        # or OPENAI_API_KEY
export BRIEFS_PROVIDER=anthropic    # or openai
export BRIEFS_MODEL=...             # the model id
export BRIEFS_PRICE_IN=...          # optional, USD per million tokens
export BRIEFS_PRICE_OUT=...

python briefs.py companies.csv --out results.jsonl --workers 5
```

`companies.csv` has two columns, `company,website`. To see what the model would be given, without calling it:

```bash
python briefs.py companies.example.csv --pages-only
```

## Output

`results.jsonl`, one line per company:

```json
{
  "company": "Acme", "website": "acme.com", "ok": true, "error": null,
  "brief": {
    "company": "Acme", "website": "acme.com",
    "sells": [{"claim": "Acme sells returns software.",
               "evidence": [{"sentence": "Acme makes returns software for online shoe brands.", "url": "https://acme.com"}]}],
    "sells_to": [], "notable": []
  },
  "dropped_facts": 1, "used_browser": false,
  "input_tokens": 2140, "output_tokens": 310, "cost_usd": 0.0061, "seconds": 4.2
}
```

`results.jsonl.summary.json` holds the run totals: success rate, facts kept, facts dropped, pages that needed the browser, tokens, cost, and the reason for each failure. Tokens and cost per company are also logged as the run goes.

The output schema is the four Pydantic classes at the top of `briefs.py` (`Quote`, `Fact`, `Brief`, `Result`); replacing them with another schema touches nothing else.

## Tests

```bash
python -m pytest -q
```

They cover the cleaning, the browser decision, the verification rules, and a full company run with a fake site and a fake model (retry on a malformed reply, a dead site skipped cleanly, token and cost accounting).

## Known limits

- The crawler identifies itself (`company-briefs/0.1`) and does not work around bot protection. A site that refuses it is reported as failed.
- Only the homepage and one About page are read.
- An element that is never closed in broken HTML can hide the rest of a page; such a page usually falls through to the browser, which repairs it.
