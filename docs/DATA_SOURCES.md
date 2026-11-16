# DATA_SOURCES — allow-list for crawled content

Required by `docs/SPEC.md` §13.1 and §10 rule 7. **A source that is not marked ✅ here must not be crawled.** Content from a source enters the repo only with `source`, `license`, `source_url`, `retrieved_at` and (where required) `attribution` filled in.

> This is engineering guidance, not legal advice. The findings below come from reading each site's official page on **2026-11-16** through an automated fetch-and-summarise tool, so they are summaries, not quotations of the full terms. **Whoever adds a source to the crawler must re-read the linked page themselves** and then fill in the sign-off column.

Legend: ✅ approved for crawling (terms read, see sign-off) · 🟡 candidate, something still unverified · ⛔ excluded.

## 1. Summary

| Source | Status | `license` value | Used for | Fetch method |
|---|---|---|---|---|
| Wikipedia (English) | ✅ | `CC-BY-SA-4.0` | Reading band 6–8, ideas for Writing/Speaking prompts | MediaWiki API |
| Wikinews | ✅ | `CC-BY-4.0` (published after 2024-12-16) or `CC-BY-2.5` (2005-09-25 to 2024-12-15) | Reading (news style) | MediaWiki API |
| VOA Learning English | ✅ (VOA-produced items only) | `public-domain` | Listening (audio + transcript), Reading band 5–6 | HTML + sitemap, MP3 links |
| Team-written / team-recorded | ✅ | `original` | Writing & Speaking prompts, Listening for higher bands, gap-filling | n/a |
| Simple English Wikipedia | 🟡 | `CC-BY-SA-4.0` (expected) | Reading band 5–6 | MediaWiki API |
| PLOS journals | 🟡 | `CC-BY-4.0` | Reading band 8 (hard), if suitable | to be decided |
| NASA | 🟡 | not confirmed | Reading (science) | to be decided |
| OpenStax | ⛔ | CC BY-NC-SA 4.0 | none | none |
| TED / TEDx | ⛔ | CC BY-NC-ND 4.0 | none | none |
| IELTS / Cambridge / British Council / IDP material, commercial news sites | ⛔ | all rights reserved (not reviewed one by one) | none | none |

## 2. Approved sources

### 2.1 Wikipedia (English) — ✅
- **Licence:** CC BY-SA 4.0, and GFDL. Some imported text is CC BY-SA only; the page footer or history says so. ([Wikipedia:Copyrights](https://en.wikipedia.org/wiki/Wikipedia:Copyrights))
- **Reuse conditions:** credit the authors by linking to the page (or listing the authors); state the licence and link it; keep notices about external sources; if you adapt the text, indicate it was modified and release the adaptation under CC BY-SA 4.0 or later.
- **What this means for us:** a passage built from a Wikipedia article, and questions written on it, should be treated as an adaptation: `license: CC-BY-SA-4.0` and show the attribution in the UI. Use **text only**; images and media have separate licences and are out of scope.
- **Fetching:** use the MediaWiki API, not HTML scraping. Rules from [API:Etiquette](https://www.mediawiki.org/wiki/API:Etiquette): send requests one after another (no parallel requests), batch titles with `|`, set `maxlag` (we use `5`; the value is our choice), send `Accept-Encoding: gzip`, cache what you can, use GET.
- **User-Agent:** Wikimedia requires a descriptive one with contact information, format `name/version (contact) library/version`, and may block or return 403 for generic or missing ones ([User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy)). Use `ielts-coach-ai-crawler/0.1 (<team-contact>) httpx/<version>` where `<team-contact>` is a **team-owned** address or page (not a person's private email).
- **Suitable for:** science, history, society, technology, health, environment articles. Pick lead + sections, roughly 250–900 words; skip tables, lists of references, and heavily bulleted pages.
- **Sign-off:** terms read by ____ on ____ ; leader approval ____.

### 2.2 Wikinews — ✅
- **Licence:** text published after 2024-12-16 is CC BY 4.0; from 2005-09-25 to 2024-12-15 CC BY 2.5; before 2005-09-25 public domain. Image licences vary. Text from other Wikimedia sites generally cannot be incorporated. ([Wikinews:Copyright](https://en.wikinews.org/wiki/Wikinews:Copyright))
- **Reuse conditions:** attribute to "Wikinews"; check image pages if images are used (we use text only).
- **Needs a SPEC change:** `CC-BY-2.5` must be on the licence allow-list (`schemas.ALLOWED_LICENSES`). The v2 draft of SPEC §6.1 adds it; until that merges, only post-2024-12-16 articles (`CC-BY-4.0`) are allowed.
- **Fetching:** MediaWiki API, same etiquette and User-Agent as 2.1.
- **Suitable for:** short news-style reading texts; volume is small, so do not rely on it for the 100-passage target.
- **Sign-off:** terms read by ____ on ____ ; leader approval ____.

### 2.3 VOA Learning English — ✅ for items produced exclusively by VOA
- **Licence/status:** VOA states that content produced exclusively by VOA is in the public domain and asks users to credit voanews.com / Voice of America / VOA; the Learning English request page says its texts, MP3s, photos and videos are public domain and may be reprinted with credit to learningenglish.voanews.com. ([Learning English copyright page](https://learningenglish.voanews.com/p/6021.html), [Learning English reuse page](https://learningenglish.voanews.com/p/6861.html))
- **Exceptions (must be filtered out):** material from news agencies (AP, Reuters, AFP) and other third-party material licensed to VOA only; VOA trademarks and logos. If an article, photo or audio carries an agency credit or a © notice, **skip it**.
- **What we use:** article text and its MP3 where the item is VOA-produced. Do not use photos or logos.
- **Fetching:** HTML pages found through `https://learningenglish.voanews.com/sitemap.xml`. `robots.txt` (read 2026-11-16) has no `Crawl-delay` and disallows patterns such as `/z/*/*/*/*`, `/comments/*`, `/embed/*`, `/podcast/sublink/*`, `/s?k=*`; article pages are not covered by those patterns, but re-check `robots.txt` at crawl time. Keep our 1 request per second limit.
- **Level:** the language is deliberately simplified, so it fits band 5–6 Reading and Listening; it will not cover band 7–8. (Level claim is general knowledge, not measured.)
- **Optional:** VOA asks for notice of planned use at `learningenglish@voanews.com`; whether to send one is a leader decision.
- **Licence value:** `public-domain`; `attribution`: `Source: VOA Learning English (learningenglish.voanews.com), public domain.`
- **Sign-off:** terms read by ____ on ____ ; leader approval ____.

### 2.4 Team-written and team-recorded material — ✅
- `license: original`. Writing prompts, Speaking prompts, and Listening scripts/recordings written or recorded by team members.
- Write from a topic list, **not** from existing IELTS question banks or prep websites; do not paraphrase them closely.
- If an LLM drafted any text, say so in `source` (for example `drafted with an LLM, rewritten by <initials>`) and edit it substantially; the copyright status of purely machine-written text is unsettled.
- Team recordings: only record people who agreed, and keep the file out of git (SPEC §13.4).

## 3. Candidates (not yet approved)

| Source | Verified | Still open |
|---|---|---|
| Simple English Wikipedia | falls under the same Wikimedia terms as 2.1 (to be confirmed on `simple.wikipedia.org/wiki/Wikipedia:Copyrights`) | confirm licence page; texts are short and simple, check suitability |
| PLOS journals | articles are CC BY 4.0, reuse needs citation of author and source; third-party figures/tables may carry other terms ([PLOS licences](https://journals.plos.org/plosone/s/licenses-and-copyright)) | research articles are probably harder than band 8; decide whether abstracts or author summaries are usable; check API/robots; text only |
| NASA | NASA says its images, audio and video are generally not subject to copyright in the US and asks for attribution; third-party images and NASA logos are excluded; it also says output derived from its material should not be presented as "according to NASA" ([NASA media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/)) | the page covers images/audio/video, **the status of web page text is not confirmed**; our LLM-written explanations must not be attributed to NASA |

## 4. Excluded

| Source | Why |
|---|---|
| **OpenStax** | OpenStax's help centre states its textbooks are **CC BY-NC-SA 4.0**: no commercial use, adaptations must be shared alike ([licensing](https://help.openstax.org/s/article/Licensing-information-of-OpenStax-textbooks)). SPEC §6.1 forbids NonCommercial licences. Earlier drafts of the roadmap and SPEC listed OpenStax as CC BY; that was wrong. A page titled "An update on OpenStax licensing" exists but its body could not be read, so per-title or per-edition differences are **unverified**. OpenStax's [AI-tools page](https://help.openstax.org/0TO6f0000003F84GAE) allows AI use for noncommercial educational purposes under the book's licence. Using OpenStax for a coursework demo would need an explicit leader decision and a SPEC change; it is not done by default. |
| **TED / TEDx** | CC BY-NC-ND 4.0: no commercial use, **no derivative works**, and scraping video from TED.com is not permitted ([usage policy](https://www.ted.com/about/our-organization/our-policies-terms/ted-talks-usage-policy)). |
| **IELTS, Cambridge, British Council, IDP, test-prep sites** | Copyrighted exam material and prep content; excluded by SPEC §10 rule 7. Not reviewed individually. |
| **BBC, newspapers, magazines, blogs, social media** | Not on the allow-list; terms not reviewed. Do not crawl. |

## 5. Crawler settings

| Setting | Value |
|---|---|
| Rate limit | at most 1 request per second per host; Wikimedia: strictly serial requests |
| Robots | fetch and honour `robots.txt` before every crawl run |
| User-Agent | `ielts-coach-ai-crawler/0.1 (<team-contact>) httpx/<version>` |
| Cache | every response under `data/cache/` (gitignored) |
| Output | `data/staging/` only; humans move approved items to `data/raw/` through a PR |

## 6. Attribution strings (put in the `attribution` field)

- Wikipedia: `Text from the Wikipedia article "<title>" (<url>); authors are listed in the page history. Licensed CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). Adapted: <what was changed>.`
- Wikinews: `Wikinews, "<title>" (<url>). Licensed CC BY <4.0 or 2.5>.`
- VOA Learning English: `Source: VOA Learning English (learningenglish.voanews.com), public domain.`

The UI must show the attribution next to every crawled passage or Listening item.

## 7. Checklist for adding a source

1. Find the licence or terms page and the `robots.txt`; link both here.
2. Record: licence name and version, what is excluded (images, third-party text), required attribution, whether adaptations must be shared alike.
3. Check there is an API or bulk download; prefer it.
4. Check the licence is allowed by SPEC §6.1 (no NonCommercial, no NoDerivatives).
5. Open a PR that adds the entry with sign-off lines filled in; leader approves.
6. Only then write the adapter in `src/ielts_coach/crawler/`.

## 8. Decisions needed from the leader

1. **OpenStax / NonCommercial:** keep the strict "no NC" rule (default), or allow NC sources for a non-commercial coursework demo? Without OpenStax, band 7–8 Reading material mainly comes from Wikipedia and team-written texts, which is the weakest part of the corpus.
2. **`CC-BY-2.5`** on the licence allow-list (needed for most Wikinews articles).
3. **Contact string** for the User-Agent (`<team-contact>`): a shared address or project page.
4. Whether to **notify VOA** about planned use.
5. Whether NASA text and PLOS content are worth the verification effort.

## 9. Verification log

| Date | What was read | Result |
|---|---|---|
| 2026-11-16 | Wikipedia:Copyrights; MediaWiki API:Etiquette; Wikimedia User-Agent policy; Wikinews:Copyright; VOA Learning English pages `/p/6021.html`, `/p/6861.html` and `robots.txt`; OpenStax `robots.txt`, licensing help article and AI-tools article; PLOS licences page; NASA media guidelines; TED usage policy | summarised above; the OpenStax licence page `openstax.org/license` returned only a title, so its content is unverified |

Not verified: Simple English Wikipedia's own copyright page, robots.txt for Wikimedia and PLOS, PLOS/NASA API terms, and whether any VOA item contains third-party material that is not marked.
