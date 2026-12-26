import briefs

HOME = """<html><head><title>Acme | Home page title</title></head><body class="has-cookie-banner">
<nav><a href="/pricing">Pricing</a><a href="/about-us">About</a></nav>
<div id="cookie-consent"><div>We use cookies to improve your experience on this site.</div></div>
<div class="notice"><p>We\u2019d like to use cookies to understand our ads.</p><button>Yes, that is fine</button></div>
<main><h1>Acme makes returns software for online shoe brands.</h1>
<p>More than 1,200 stores use Acme every day. We are hiring two engineers in Lyon.</p></main>
<footer>Copyright Acme. All rights reserved worldwide.</footer>
</body></html>"""

ABOUT = "<html><body><main><p>Acme was founded in 2019 by two former shoe retailers.</p>" + "<p>Filler text. </p>" * 60 + "</main></body></html>"


def test_clean_removes_menu_banner_footer_and_keeps_links():
    text, links = briefs.clean(HOME)
    assert "returns software" in text and "1,200 stores" in text
    assert "cookies" not in text and "Pricing" not in text and "Copyright" not in text
    assert "Home page title" not in text and "that is fine" not in text
    assert "/about-us" in links


def test_needs_browser_on_empty_js_shell():
    shell = '<html><body><div id="root"></div><script src="app.js"></script></body></html>'
    assert briefs.needs_browser(shell, briefs.clean(shell)[0])
    assert not briefs.needs_browser(ABOUT, briefs.clean(ABOUT)[0])


def test_parse_raw_accepts_fenced_json():
    raw = briefs.parse_raw('Here you go:\n```json\n{"sells": [{"claim": "x", "ids": [1]}]}\n```')
    assert raw.sells[0].ids == [1]


def test_verify_drops_unsupported_facts():
    numbered = [("u", "More than 1,200 stores use Acme every day."), ("u", "We are hiring two engineers in Lyon.")]
    raw = briefs._RawBrief.model_validate(
        {
            "sells": [{"claim": "Acme is used by 1,200 stores.", "ids": [1]}],
            "sells_to": [
                {"claim": "Acme serves 5,000 stores.", "ids": [1]},  # figure not in the sentence
                {"claim": "Acme sells to banks.", "ids": [9]},  # sentence number does not exist
                {"claim": "Acme sells to hospitals.", "ids": []},  # no evidence
            ],
            "notable": [{"claim": "Acme is hiring engineers.", "ids": [2]}],
        }
    )
    kept, dropped = briefs.verify(raw, numbered, {"u": " ".join(s for _, s in numbered)})
    assert dropped == 3 and kept["sells_to"] == []
    assert kept["sells"][0].evidence[0].sentence == numbered[0][1]
    assert kept["notable"][0].evidence[0].url == "u"
    # a cited sentence that is not on the page is dropped too
    assert briefs.verify(raw, numbered, {"u": "another page entirely"})[1] == 5


def _fake_site(monkeypatch):
    pages = {"https://acme.test": HOME + "<p>pad</p>" * 80, "https://acme.test/about-us": ABOUT}

    def fake_fetch(url, tries=3):
        if url not in pages:
            raise OSError("connection refused")
        return pages[url], url

    monkeypatch.setattr(briefs, "fetch", fake_fetch)
    monkeypatch.setattr(briefs, "render", lambda url: None)
    monkeypatch.setattr(briefs.time, "sleep", lambda s: None)


def test_research_end_to_end_with_retry(monkeypatch):
    _fake_site(monkeypatch)
    calls = []

    def llm(system, user):
        calls.append(user)
        if len(calls) == 1:
            return "sorry, not JSON", 100, 5
        n = next(i for i, line in enumerate(user.splitlines()[2:], 1) if "founded in 2019" in line)
        return json_reply(n), 100, 40

    def json_reply(n):
        return '{"sells": [{"claim": "Acme sells returns software.", "ids": [1]}], "notable": [{"claim": "Founded in 2019.", "ids": [%d]}, {"claim": "Raised $40M.", "ids": [1]}]}' % n

    res = briefs.research("Acme", "acme.test", llm, price_in=1.0, price_out=5.0)
    assert res.ok and len(calls) == 2
    assert res.brief.notable[0].evidence[0].url == "https://acme.test/about-us"
    assert res.dropped_facts == 1  # the invented funding round
    assert (res.input_tokens, res.output_tokens) == (200, 45)
    assert res.cost_usd == round((200 * 1.0 + 45 * 5.0) / 1e6, 6)


def test_research_skips_a_dead_site_cleanly(monkeypatch):
    _fake_site(monkeypatch)
    res = briefs.research("Ghost", "https://ghost.test", lambda s, u: ("{}", 0, 0))
    assert not res.ok and "connection refused" in res.error and res.brief is None
    assert briefs.summarize([res])["success_rate"] == 0.0
