# Review to PRD agent

It reads an app's public reviews, groups the complaints, ranks them, and drafts a one-page product requirements document (PRD). Every figure in the draft can be traced to the reviews it was counted from.

**[See the result](https://vkn5712.github.io/review-prd-agent/)** · [the draft PRD](out/PRD.md) · [how it ranks](#how-it-ranks) · [limits](#limits)

## What it found

I ran it on 137,907 Google Play reviews of Paytm from July to November 2021. 14,170 of them are complaints: one to three stars and at least five words.

- **The most common complaint is not the most important one.** Missing cashback is 19% of the complaints that name a problem. Money that left and never arrived is 16%, and ranks first because it hurts more.
- **Fast replies are not help.** Paytm answered 88% of the missing-money reviews in public, in a median of 26 minutes. 99% of those answers open with a stock sentence.
- **Something happened in early October 2021.** Missing-money reviews went from about 15 to 27 per 1,000 in the week of 4 October. Reviews cannot say why, so the draft does not either.

One report takes 1.6 minutes and $0.40 of Claude at list prices.

## Hours saved

**About 38 minutes per report. This is an estimate: nobody has been timed yet.**

| | |
|---|---|
| By hand: read and tag a random sample of 385 complaints | 48 min |
| With the agent: a person checks the draft and its sources (my assumption) | 10 min |

The 48 minutes come from published speeds: 23 words per review at 238 words a minute (Brysbaert, 2019), plus one decision and one key press (keystroke-level model; Card, Moran and Newell, 1980). Choosing among 13 themes probably takes longer. Counting, ranking and writing by hand are not included.

To replace the estimate with a measurement, a person tags 60 random reviews against the clock without seeing the agent's answers, then reads and corrects the draft. The [timed session](https://vkn5712.github.io/review-prd-agent/time.html) does this in the browser and saves a file. `python -m reviewagent time session.json` turns the file into hours saved, and into how often the person and the agent agree. Every run adds a line to [`out/hours.csv`](out/hours.csv), marked as an estimate or timed.

## How it works

1. **Clean.** Names and pictures are dropped. Phone numbers, emails, UPI IDs and links are masked before anything else sees the text.
2. **Group.** Claude sorts a random sample of 1,500 complaints into 13 themes ([`themes.toml`](themes.toml)). A small free model learns from those and sorts the rest.
3. **Rank.** See below.
4. **Investigate.** The agent picks its own next step from seven tools, up to six times: read reviews, count words, check amounts, waiting times, trends, the rival, or the company's replies.
5. **Write and check.** Claude writes `[[F16]]` instead of a figure, and code fills in the value. A draft goes back if it contains a digit, points to a fact that does not exist, has no quote, or runs over a page. A second pass then looks for a source for each sentence about what happened. An early draft said "some people pay again", which no review it had read supported, so I added that pass.

## How it ranks

Priority = reach × harm × talk of leaving × gap to the rival.

- **Reach** is the share of complaints. The small model agrees with Claude only 64% of the time, so counting its answers would be wrong. The random sample is used to correct the counts and gives a 95% interval (prediction-powered inference).
- **Harm** is a judgement from 1 to 3, set in [`themes.toml`](themes.toml): 3 for missing money, 2 for being unable to use the app, 1 for annoyance. You can change it on the page and watch the order move.
- **Talk of leaving** can only raise a theme, at most to double. The **gap to PhonePe** can halve it or double it at most.

Because harm is a judgement, I redrew every input at random 5,000 times. Missing money stayed first in 83% of them and in the top three in 99%.

## Run it

```
pip install -r requirements.txt
python -m reviewagent run --no-ai      # downloads the reviews, ranks them, leaves gaps in the draft for you
python -m reviewagent site             # builds the page into site/
python -m pytest
```

For the full draft, give it access to Claude:

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python -m reviewagent run --budget 2
```

It stops at the budget. It uses `claude-opus-5-6`, which needs 30-day data retention on your account. If Claude declines a request, the API retries it on a fallback model.

For your own app, export the reviews from Play Console (Download reports > Reviews):

```
python -m reviewagent csv reviews.csv --app "My app"
```

Claude then labels 300 of your own complaints first. Results go to `out-own/`, which git ignores.

## Limits

- **The reviews are from late 2021.** They show what was wrong then, not now.
- **The labels come from Claude, not a person.** Asked again in another order, it agreed with itself on 96% of 300 reviews. That shows it is steady, not that it is right. The timed session will test that against a person.
- **People who write reviews are not all customers.** Sixteen percent of complaints is not sixteen percent of payments. That is why the draft's main metric is measured on payments.
- **PhonePe's reviews cover only nine days.** Google Pay's are shown but not scored, because that file is not in date order.
- **The second pass is also a model.** It can miss an unsupported claim. A person has to approve the draft.
- **I did not scrape anything.** Google Play's robots.txt does not allow automated reading of reviews, so I used an open dataset. A team would use its own Play Console export.

## Data

[UPI Payment Apps review](https://www.kaggle.com/datasets/komalkhetlani/upi-payment-apps-review-google-play-store) by Komal Khetlani, CC0 (public domain). The font is [Hanken Grotesk](web/hanken-LICENSE.txt), under the SIL Open Font License. The code is under the [MIT License](LICENSE).

A portfolio project. It has nothing to do with Paytm, PhonePe or Google.
