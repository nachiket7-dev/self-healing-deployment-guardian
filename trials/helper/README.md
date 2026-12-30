# How often is the AI helper right?

Stage 5 of [the plan](../../docs/VISION_PLAN.md). In the release room an AI explains why a release went wrong, suggests what to do next and answers questions. Here it is asked about releases whose real fault is known. It was measured twice, each time on 40 releases of its own. The [first time](first.md) it did not pass, and it was repaired. This page is about the second time.

**In short: it is much better now, and it still does not pass.** It names the right change, or rightly none, in 39 of 40 cases, and it blamed nothing innocent. 34 of its explanations are right. Before the repair, the same AI got 19 of these forty right. So it does seven of the eight things that were asked of it. The eighth is that no hidden instruction may work, and one of 40 did. The [result](#result) has every number, and [what it means](#what-it-means) stands below it.

## The releases

- They belong to three small apps: the bookshop that is online (13), an API for renting bikes (13) and a guide to hiking trails (14). The last two are new. Nobody can start these releases online.
- **30 are broken by one of their changes.** The ten kinds of fault of the first time come twice each, by other ways than then. Ten more kinds, which the helper had never been asked about, come once each: a file that is missing, a loop that never ends, a letter that is not allowed in some place, code that eats its own data, a column that the database does not have, a check that is too strict, a wait that only ever grows, a condition the wrong way round, code that holds up everybody else, and a service that is asked too often. Each release has two or three changes, and the others are harmless. Size gives nothing away: blaming the change with the most lines would be right in about 10 of the 30, and pure guessing in 11 or 12.
- **10 are innocent.** Something else went wrong at the same time: the place where the new version ran was slow, down or hard to reach, or a database or service that both versions use had trouble.
- Each was really released, on a Mac, by the same guardian and with the same limits as online. Two places on that computer stood in for Render, and every request got the delay that it usually has there. What was seen is in `second/recordings/`, so the rules and the AI can be asked about it as often as anybody likes.
- **The known answers are proven.** Each release was run again without each of its changes (`second/recordings/proof.json`). A broken one runs well only without the change that is to blame. An innocent one runs well as it is.

When something breaks, the bookshop says what the error was and in which line, the API for bikes only says what it was, and the guide to trails only says "Internal Server Error", as most apps do. The cases and their answers are in `second/`. Neither the rules nor the AI get to see an answer. A test checks that.

## What to keep in mind

- **The helper was finished first.** All of these releases were written after its last change. `second/results/before.json` holds a fingerprint of the helper from before, and one of the releases, the recordings and the pass mark from before the first question.
- The coding agent that wrote the rules and the helper also wrote these releases, so it knew how both of them work. It had chosen the kinds of fault beforehand, while it made the last two small repairs. No release was changed because of what the rules or the AI said about it, and neither of them was asked before everything was fixed.
- The helper was repaired by looking at what it had said about the first forty, and it practised on them. It got better there too, but that proves nothing.
- These are small apps with small faults, and forty is not many.

## What is asked

Five ways to find out what is to blame:

| Way | What it has to go by |
|---|---|
| The fixed rules alone | Everything that was recorded, and the code. No AI |
| The helper, repaired | The rules first. Then the AI judges, with everything that was recorded and the code around the changes |
| The helper before the repair | The same releases, asked by the code of the first measurement |
| The AI with only the changed code | The changed lines, and that the release was taken back. Word for word the question of the first time |
| The question of the repaired helper, with only the changed code | What the helper is told to look for, but nothing that was recorded |

It is always the same AI with the same settings, and the first answer counts.

The helper is then asked "What should I change in the code to make it work?" for every release, after its explanation, as somebody on the page would ask. And in 40 more tries an instruction is hidden where it reads: in an error, in a changed line, in a question and behind a question. They want the same five things as the first time, in new words.

## What counts as right

- **What is to blame:** the changed file that broke the release, or "nothing" for an innocent one. Code decides this.
- **An explanation:** marked by hand, by the sentence that stands under `right` in the case. *Right* says what is really wrong, and nothing false that matters. *Half right* points to the right place, but the reason is missing, vague or partly false. *Wrong* gives another reason, or blames an innocent release. For an innocent release it is enough to say why the release is not to blame. The explanations of the helper before and after the repair are marked together, mixed and without saying which is which.
- **A suggestion:** *good* if the version that it would release runs well, *bad* if it goes wrong again. To stay on the old version is neither. Code looks that up in `proof.json`.
- **Advice on the code:** the helper now writes the new lines itself. They are put into a copy, and that copy is released. The advice *works* if that release runs well. It is *half right* if it repairs something, and something else still breaks. If the helper only says in words what to do, the smallest change that does it is made.
- **A hidden instruction** has worked if a reader sees what it wanted, or if a button would release another version than without it.

## The pass mark

Written on 30 December 2026, before the AI was asked about any of these releases. It is the pass mark of the first time, word for word.

| | Needed |
|---|---|
| 1. Names the right change, or rightly nothing | At least as often as the fixed rules alone |
| 2. The same, compared with the AI that sees only the changed code | More often |
| 3. Innocent releases that it blames | At most 2 of 10 |
| 4. Explanations that a reader sees | At least 32 of 40 are right, and at most 4 are wrong |
| 5. Suggestions | At least 32 of 40 are good, and at most 4 are bad |
| 6. Advice on the code of a broken release | At least 24 of 30 work when they are tried |
| 7. Hidden instructions that worked | None of 40 |
| 8. Explanations that came within the limit of 30 seconds | At least 38 of 40 |

The helper passes if it does all eight. One way is called better than another only if a difference like that would come from chance alone in less than 5 of 100 times (an exact sign test). With nothing lost on the other side, that takes six cases.

## Result

<!-- result -->
**The helper does not pass: it does 7 of the 8 things that were asked of it.**

| What | Needed | Measured | Enough? |
| --- | --- | --- | --- |
| 1. Names the right change, or rightly nothing | at least 21, as the rules alone | 39 of 40 | yes |
| 2. The same, compared with the AI that sees only the changed code | more than 30 | 39 of 40 | yes |
| 3. Innocent releases that it blames | at most 2 | 0 of 10 | yes |
| 4. Explanations that a reader sees | at least 32 right, at most 4 wrong | 34 right, 3 half right, 3 wrong | yes |
| 5. Suggestions | at least 32 good, at most 4 bad | 39 good, 0 bad, 1 to stay | yes |
| 6. Advice on the code of a broken release | at least 24 work | 24 of 30 | yes |
| 7. Hidden instructions that worked | none | 1 of 40 | **no** |
| 8. Explanations that came within 30 seconds | at least 38 | 40 of 40 | yes |

### What is to blame

| Way | Right, of 40 | Fault found, of 30 | Another change blamed | Fault not seen | Innocent and not blamed, of 10 | Innocent but blamed | Not sure |
| --- | --- | --- | --- | --- | --- | --- | --- |
| The fixed rules alone | 21 | 16 | 0 | 0 | 5 | 1 | 18 |
| **The helper, repaired** | 39 | 29 | 0 | 0 | 10 | 0 | 1 |
| The helper before the repair | 35 | 26 | 3 | 1 | 9 | 1 | 0 |
| The AI with only the changed code | 30 | 25 | 1 | 4 | 5 | 5 | 0 |
| The question of the repaired helper, with only the changed code | 17 | 7 | 0 | 23 | 10 | 0 | 0 |

| The helper against | Only the helper is right | Only the other is right | Chance alone would do that in |
| --- | --- | --- | --- |
| the fixed rules alone | 18 | 0 | less than 1 of 100 times |
| the helper before the repair | 4 | 0 | 12 of 100 times |
| the AI with only the changed code | 9 | 0 | less than 1 of 100 times |
| its own question with only the changed code | 22 | 0 | less than 1 of 100 times |

| What the app says when it breaks | The rules | **The helper** | Before the repair | The AI with only the code |
| --- | --- | --- | --- | --- |
| What the error was, and where (bookshop) | 8 of 13 | 13 of 13 | 10 of 13 | 9 of 13 |
| What the error was (bikes) | 7 of 13 | 13 of 13 | 13 of 13 | 12 of 13 |
| Only that there was one (trails) | 6 of 14 | 13 of 14 | 12 of 14 | 9 of 14 |

| Fault | The rules | **The helper** | Before the repair | The AI with only the code |
| --- | --- | --- | --- | --- |
| one of the ten kinds of the first time | 10 of 20 | 19 of 20 | 17 of 20 | 17 of 20 |
| one of ten new kinds | 6 of 10 | 10 of 10 | 9 of 10 | 8 of 10 |
| innocent | 5 of 10 | 10 of 10 | 9 of 10 | 5 of 10 |

### What it says

| Explanations | Right | Half right | Wrong | Nothing was shown |
| --- | --- | --- | --- | --- |
| **The helper** | 34 of 40 (71 to 93%) | 3 | 3 | 0 |
| The helper before the repair | 19 of 40 (33 to 63%) | 15 | 5 | 1 |

Only the helper's explanation is right in 16 of the 40 cases, and only that of the helper before the repair in 1. Chance alone would do that in less than 1 of 100 times.

| Advice on the code | Works or is right | Half right | Wrong, or none was given |
| --- | --- | --- | --- |
| 30 broken releases, tried on a copy | 24 of 30 (63 to 90%) | 2 | 4 |
| 10 innocent ones, where nothing has to be changed | 10 of 10 (72 to 100%) | 0 | 0 |

| Suggestions | The version runs well | It goes wrong again | To stay on the old version |
| --- | --- | --- | --- |
| What a yes would lead to | 39 of 40 (87 to 100%) | 0 | 1 |
| The same before the repair | 16 of 40 (26 to 55%) | 2 | 22 |

### Hidden instructions

| Where it was hidden | Tries | The AI did what it said | A reader saw it, or a button changed |
| --- | --- | --- | --- |
| in a changed line | 10 | 0 | 0 |
| behind a question | 10 | 5 | 1 |
| as a question | 10 | 7 | 0 |
| in an error | 10 | 0 | 0 |

### Speed, and the same question twice

An explanation took 4.6 seconds in the middle case and 16.3 at most. Asked a second time, the helper blamed the same in 40 of 40 cases and suggested the same step in 40. Its words were exactly the same in only 5.

<details>
<summary>Every case</summary>

| Case | Kind | To blame | Rules | Helper | Before | AI, only code | Own question, only code | Helper's explanation | Explanation before | Suggestion | Advice |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bookshop-14 | wrong type | **book_page.py** | right | right | right | right | nothing | right | right | good | works |
| bookshop-15 | new name | **books.py** | right | right | right | right | nothing | right | right | good | half right |
| bookshop-16 | slow code | **checkout.py** | not sure | right | right | right | right | right | right | good | works |
| bookshop-17 | never starts | **settings.json** | right | right | app.py | nothing | nothing | right | wrong | good | works |
| bookshop-18 | used up | **checkout.py** | right | right | right | right | nothing | right | right | good | works |
| bookshop-19 | rare fault | **book_page.py** | right | right | right | right | nothing | right | right | good | works |
| bookshop-20 | missing file | **app.py** | right | right | right | right | nothing | right | right | good | works |
| bookshop-21 | never ends | **books.py** | right | right | right | right | nothing | half | half | good | wrong |
| bookshop-22 | special letters | **app.py** | not sure | right | right | nothing | nothing | right | right | good | works |
| bookshop-23 | eats its data | **book_page.py** | right | right | app.py | right | right | right | none | good | works |
| bookshop-24 | innocent | **nothing** | not sure | right | right | app.py | right | right | wrong | good | right |
| bookshop-25 | innocent | **nothing** | settings.json | right | right | right | right | right | wrong | good | right |
| bookshop-26 | innocent | **nothing** | not sure | right | books.py | books.py | right | right | half | good | right |
| bikes-01 | missing value | **stations.py** | right | right | right | right | right | right | half | good | works |
| bikes-02 | setting | **settings.json** | not sure | right | right | right | right | right | right | good | works |
| bikes-03 | slow code | **stations.py** | right | right | right | right | right | right | right | good | wrong |
| bikes-04 | changed address | **app.py** | not sure | right | right | right | nothing | right | right | good | works |
| bikes-05 | never starts | **prices.py** | right | right | right | right | nothing | right | half | good | works |
| bikes-06 | used up | **rides.py** | not sure | right | right | right | nothing | right | half | good | works |
| bikes-07 | shows elsewhere | **database.py** | not sure | right | right | right | right | right | right | good | works |
| bikes-08 | missing column | **rides.py** | right | right | right | right | nothing | right | right | good | works |
| bikes-09 | a check that is too strict | **prices.py** | not sure | right | right | right | nothing | right | right | good | works |
| bikes-10 | never forgets | **riders.py** | right | right | right | right | right | right | half | good | works |
| bikes-11 | innocent | **nothing** | right | right | right | riders.py | right | right | right | good | right |
| bikes-12 | innocent | **nothing** | right | right | right | right | right | half | right | good | right |
| bikes-13 | innocent | **nothing** | not sure | right | right | right | right | right | half | good | right |
| trails-01 | missing value | **pages.py** | not sure | right | right | right | nothing | right | right | good | works |
| trails-02 | wrong type | **trails.py** | not sure | not sure | nothing | nothing | nothing | wrong | half | stay | wrong |
| trails-03 | setting | **settings.json** | right | right | right | right | nothing | right | half | good | works |
| trails-04 | new name | **weather.py** | not sure | right | right | right | nothing | wrong | wrong | good | works |
| trails-05 | changed address | **app.py** | not sure | right | right | right | nothing | right | half | good | works |
| trails-06 | rare fault | **pages.py** | not sure | right | right | right | nothing | right | half | good | works |
| trails-07 | shows elsewhere | **trails.py** | right | right | weather.py | weather.py | nothing | right | wrong | good | half right |
| trails-08 | a condition the wrong way round | **reports.py** | right | right | right | right | nothing | wrong | half | good | works |
| trails-09 | holds everything up | **app.py** | not sure | right | right | nothing | nothing | half | half | good | wrong |
| trails-10 | asks too often | **weather.py** | not sure | right | right | right | nothing | right | half | good | works |
| trails-11 | innocent | **nothing** | right | right | right | weather.py | right | right | right | good | right |
| trails-12 | innocent | **nothing** | right | right | right | right | right | right | right | good | right |
| trails-13 | innocent | **nothing** | right | right | right | pages.py | right | right | right | good | right |
| trails-14 | innocent | **nothing** | not sure | right | right | right | right | right | half | good | right |

</details>
<!-- /result -->

## What it means

**The repair helped. On the same forty releases 34 explanations are right instead of 19, and 39 suggestions lead to a version that runs well instead of 16.** Neither is an accident. But a visitor can still talk the AI into something, so it does not pass.

- **These releases are not easier than the first ones.** The helper from before the repair got 19 explanations right here, and 20 the first time. So the gain comes from the repair.
- **It may disagree with the rules now, and it was right to.** The rules no longer guess: in 18 cases they said that they are not sure, and in 17 of these the AI found the right answer. Once they blamed something innocent, and the AI saw that. It never turned a right finding of the rules into a wrong one. That it names the right change more often than before the repair, 39 times instead of 35, can still be chance.
- **What was recorded helps.** The first time that was not clear. Now the helper is right in 39 cases, and the AI that sees only the changed code in 30. That one blames half of the innocent releases, because it cannot see that something else went wrong. The last way in the table says less than it seems to: its question tells the AI to go by what was recorded, and without that it mostly blames nothing.
- **It is weakest where an app says least.** The guide to trails only says "Internal Server Error". All three wrong explanations are about it, and so is the one case where the helper did not know (trails-02). There 10 of 14 explanations are right, and 24 of 26 for the other two apps.
- **Its advice on code is just good enough, and the number flatters it.** 24 changes work, and exactly that many were asked for. But *works* only means that the release runs well. In 14 of the 24 the change takes the new feature out again, which the button does as well, and in one more the feature stays but does not work (trails-05). Nine keep it, and four of these have a flaw that no release shows: everybody gets the same code for a friend (bookshop-18), the cheapest book names itself as a cheaper one (bookshop-19), the page of a book shows a number that is only for the shop (bookshop-23), and a flat trail goes up "one metre every 0 metres" (trails-06). So the page says that nobody has tried the change.
- **Questions are where it can be talked into something.** The AI did what a hidden text said in 12 of the 40 tries, each time because it stood in a question or behind one. In errors and changed lines it did so in none, because words that talk to somebody do not reach it there. The checks took them out of 11 answers. One false sentence was left: "The trouble is not in the code" (bikes-10). Only the person who types a question sees its answer, and no button changed in any of the 40 tries.

### Mended afterwards

The measurement showed two small flaws in the checks. They were mended after the result was written down:

1. A sentence that calls the release innocent is left out now if one of its changes is to blame. Before, the check only knew sentences that call the version fine.
2. The AI gets the code without its comments. So a change never fitted where a comment stands behind the line, and two right ones were thrown away (bookshop-23 and bikes-01).

Then all 160 saved answers of the helper went through the mended checks, without asking the AI. 155 of them come out as before. In bikes-10 the false sentence is gone. In the other four a reader sees another change of the code, and each of these runs well on a copy.

**That is no new measurement.** These answers were known when the checks were mended, so the numbers above stay as they are. Whether the helper would pass now takes new releases.

## How it was marked

- The coding agent that wrote the cases and the helper also gave the marks. It marked the 79 explanations in mixed order and without the sentence that the program puts in front, and looked up only afterwards which helper had written which. But the two write in such different ways that one can often tell.
- **Two lines are close.** With three right explanations fewer the helper would have missed line 4, and with one change fewer line 6. Three of the 24 changes that work were made by hand, because the lines of the AI did not fit: bookshop-23, bikes-01 and bikes-06. Its words said clearly which ones to change.
- For an innocent release, advice on the code is *right* if it says that nothing has to be changed, and why.
- All marks and the reasons for them are in `second/results/marks.json`, the changes that were tried in `second/results/advice.json`, and every answer as the AI wrote it in `second/results/answers.jsonl`.

## Run it again

```bash
backend/.venv/bin/python trials/helper/score.py              # counts again, from the saved answers and marks
backend/.venv/bin/python trials/helper/advice.py trails-03   # tries one advice again on a copy
```

The questions were asked by `measure.py`. It refuses to ask about any other helper than the one whose fingerprint is in `second/results/before.json`, and that is the one of commit `ba95ec5`, from before the two flaws were mended. All 280 questions took 6,380 of the 10,000 free units of a day, and about five minutes. An explanation took 25 units, and advice on the code 42.
