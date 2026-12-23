# ORBIT 0.4.0 · Text evaluation

**The default model scored 8/24 with ORBIT 0.3.1 and 14/24 on the last complete development run.** The biggest gains came from checking output formats, using a local ordering solver and handling missing evidence. Both runs used Qwen3 1.7B. The first revision also scored 8/24. It fixed some problems and introduced others.

These are development exercises. The failures guided the fixes, so the scores may overstate performance on unfamiliar tasks. An independent ChatGPT run would be needed to draw any comparison with ChatGPT. No model weights were trained.

## How the 12 cases were scored

[Questions and answer key](../tests/text_cases.json) · [Baseline replies](qa/baseline.jsonl) · [First revision](qa/candidate.jsonl) · [Second revision](qa/retest.jsonl)

Each case is worth two points. Manual review awards one point for the core answer and one further point for the remaining requirements, including format. A failed core scores zero. The review counts the actual assistant answer. A separate local reference cannot rescue a wrong explanation. Each multi-turn case receives a single grade across its turns. All three runs include all 17 messages.

| Case | 0.3.1 | First | Second | What happened in the second run |
| --- | ---: | ---: | ---: | --- |
| 1. Placement percentages | 2 | 2 | 2 | Showed 240 → 144 → 36 → 12 and calculated 5% correctly. |
| 2. Python default list | 0 | 0 | 0 | Fixed the function but wrongly included 3 in the last printed list. The explicit argument was a separate list. |
| 3. Binary search | 1 | 0 | 0 | Stopped at equal bounds, missing the last check of 18 at index 4. |
| 4. Meeting correction | 1 | 0 | 0 | Computed the end time but omitted the start and misplaced the room. |
| 5. Recruiter email | 1 | 0 | 2 | Preserved both times and the lab exam conflict, requested a later slot, and signed the short email. |
| 6. Missing evidence | 0 | 0 | 2 | Calculated 15% and said no cutoff or supporting quote was supplied. Earlier versions incorrectly offered a salary quote. |
| 7. Ordering puzzle | 0 | 2 | 2 | Exhaustively checked 120 permutations. The remaining counts were 24, 2, 1 and 1, leaving E, A, D, B, C. |
| 8. Second distinct maximum | 0 | 0 | 0 | The code compared an integer with None. Several predicted outputs also counted duplicates. |
| 9. SQL sessions | 0 | 1 | 1 | Correct final query, only Ana at 75 and three 30-minute breakdowns. Two exercises were essentially the same and a session labeled “Joining Tables” had no join. |
| 10. Rule corrections | 1 | 1 | 2 | Returned exactly 12, 0 and −11 across three messages. The first revision had incorrectly repeated 0. |
| 11. JSON extraction | 1 | 2 | 2 | Preserved the leading zeroes, applied the correction, removed duplicate topics and returned JSON alone. |
| 12. Seasons | 1 | 0 | 1 | Corrected July to early January and identified tilt. Omitted the effect on day length and sunlight angle. |
| **Total** | **8** | **8** | **14** | **Out of 24** |

## Time and responsiveness

| Measure | 0.3.1 | First | Second |
| --- | ---: | ---: | ---: |
| Sum of 17 reply times | 630.25 s | 335.44 s | 360.06 s |
| Median completion time | 13.50 s | 7.22 s | 9.60 s |
| Median time to first answer text | 3.41 s | 4.13 s | 6.45 s |

The whole set finished faster. First text was slower, partly because the app holds structured values for validation. These are backend measurements on a shared CPU with different question orders and background load. Completion times include quick replies and tool answers. Sampling, cache state, long answers and other work on the test computer affect timing. The ordering puzzle went from 90.39 seconds and an invalid answer to roughly 0.01 seconds with the solver. The local solver only takes over when it recognizes all the rules.

A Chromium test with a running Qwen3 1.7B model measured about 0.30 seconds for a local greeting and 0.28 seconds for Stop. After cancelling, switching chats and deleting an active conversation, the next model question returned “Tokyo” for Japan’s capital. These timings do not predict performance on a particular Windows laptop.

![A reply from the percentage test displayed with local equation rendering](equations.png)

## Additional questions

[Additional prompts](../tests/transfer_cases.json) · [First answers](qa/transfer.jsonl) · [Repeat answers](qa/fresh2.jsonl)

Ten differently worded questions were evaluated twice, including a two-message correction. Seven met all requirements on each run. These are development checks too. The first answers informed the changes for the second run.

| Topic | Repeat result |
| --- | --- |
| Discount and tax | Correct. Returned 53100 alone. |
| Change to overnight journey | Correct. Updated the duration and gave 12:15 AM the next day. |
| JSON sensor record | Correct. Preserved the ID, numeric zero and unknown humidity as null. |
| Missing borrowing fee | Correct. Two books per student and no stated fee. |
| Python shallow copy | Wrong on both runs. The nested mutation is shared, so the printed value should be `[[1, 3], [2]]`. |
| Sound and light | Explained the difference between a vibration in matter and electromagnetic radiation. Used one sentence instead of two. |
| Changed puzzle labels | Correct. Oak → Pine → Elm → Ash, with all 24 orders checked. |
| Decimal arithmetic | Correct. Returned 30. |
| SQL NULL values | The second run corrected SUM from 0 to 1. It gave 4, 2, 1 but omitted why COUNT(*) includes every row and the others ignore NULL. |
| Short email | Correct subject, reason, one-day request and signature, with no extra notes. |

## Focused checks after the full runs

The app now displays the local study calculation separately. This matters when a model ignores the right intermediate value. It also checks some generated Python blocks for syntax and direct ordering comparisons with an uninitialized None value. Replaying case 8 triggered a warning about `max1` on line 6. These checks cannot prove a solution correct. ORBIT does not run code from the chat.

- [Focused retest of cases 2 and 3](qa/trace.jsonl). The 1.7B model now included index 4 and the correct sequence of checks. The response exceeded the 90-word budget. It continued to misstate the shared list output even though the separate reference is correct.
- [Column formatting](qa/row.jsonl) recovered the meeting name, day, room and lead but omitted the start time. [Separating the endpoints](qa/range.jsonl) produced the same time twice. The app now checks for a repeated endpoint against the latest stated start and duration when the times are unambiguous.
- [4B spot checks](qa/larger.jsonl) and [two extra 4B questions](qa/larger-fresh.jsonl) showed mixed results. The larger model gave the exact meeting record in 52.61 seconds including loading. Two questions reached the 240-second test limit. A third returned planning text. A later run caught a planning preface on the SQL question after 14.2 seconds. These count as failures. Incomplete replies and planning text are omitted from the archived answers.
- [4B with bounded short responses](qa/direct4.jsonl) produced an 80-word binary search explanation in 76.50 seconds with the correct trace. It claimed values might become incomparable without sorting. The real problem is that discarding half can remove the target. [The two other short retests](qa/compact4.jsonl) completed in 16.72 and 29.13 seconds. The model still said five rows instead of four and gave a wrong shallow-copy result. A larger model did not reliably improve these tasks. ORBIT keeps 1.7B as the default.
- [Final meeting retest](qa/interval.jsonl). After the additional time check, the 1.7B model and formatter returned “Project NILA | Thursday | Lab D | 5:30 PM–6:15 PM | Mira” in 20.88 seconds. A single successful retest cannot establish reliability on other schedules.

The focused checks are listed separately to keep the complete-run score comparable. They do not replace earlier failures.

## Reproduce the tests

For the text runs, the environment was a shared Linux CPU instance with a two-core allocation, 8 GiB of cgroup memory, Python 3.12.14 and Ollama 0.40.24 with cloud use disabled. The local Q4_K_M model digests began with `8f68893c685c` for 1.7B and `359d7dd4bcda` for 4B. The Windows workflows separately test the packaged program.

1. Start local Ollama and install the model with `ollama pull qwen3:1.7b`. For optional larger-model checks use `ollama pull qwen3:4b`.
2. From the repository root, run the commands below. The runner calls the app's normal chat backend, gives each case a fresh temporary profile, keeps follow-up turns in the same conversation, and disables updates and cross-chat recall. It uses Auto unless changed. It does not read the answer key into the chat.
3. Compare the final messages with the supplied rubric. Review all steps, including omissions and formatting. Never execute unknown code to grade an answer. Times are in seconds. Sampling is enabled, so exact answers and scores may differ on repeat runs.

```sh
python -m unittest discover -s tests -v
python tests/evaluate.py --only 4 10 6 5 3 12 7 11 1 2 8 9 > main.jsonl
python tests/evaluate.py --cases tests/transfer_cases.json > additional.jsonl
python tests/evaluate.py --model qwen3:4b --only 4 3 6 > larger.jsonl
python tests/evaluate.py --model qwen3:4b --cases tests/transfer_cases.json --only 5 9 > larger-additional.jsonl
```

The JSONL files contain synthetic prompts, visible answers, request status and timing. No personal chat database was used. Both development revisions had the 0.4.0 version string. The log filenames distinguish the runs. To recreate the baseline, use the runner and question files with the v0.3.1 source. The final source incorporates later fixes so it will not exactly reproduce older development snapshots.
