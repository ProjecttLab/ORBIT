# ORBIT 1.2.0 response tests

Seven of nine sample requests used local tools in v1.2.0. All seven finished within 0.30 seconds in each of three runs. Two writing tasks used Qwen and sometimes exceeded the test deadline. Treat these timings as examples for these prompts. They do not predict response times for arbitrary questions.

## Seconds to a complete answer

| Task | v1.2 answer source | v1.1.0 | v1.2.0 run 1 | Run 2 | Run 3 |
|---|---|---:|---:|---:|---:|
| Greeting | quick | 0.02 | 0.24 | 0.24 | 0.09 |
| Australian capital | geography | 24.74 | 0.24 | 0.02 | 0.03 |
| List vs tuple | study | Timed out | 0.30 | 0.01 | 0.12 |
| Percentage increase | calculator | Timed out | 0.03 | 0.03 | 0.23 |
| Binary search | study | Timed out | 0.02 | 0.03 | 0.06 |
| Recursion | study | Timed out | 0.02 | 0.05 | 0.04 |
| Extension request | qwen3:1.7b | 14.58 | Timed out | Timed out | 8.01 |
| Time budget | calculator | 15.01 | 0.06 | 0.07 | 0.03 |
| Compiler definition | qwen3:1.7b | 8.00 | Timed out | 13.03 | 11.67 |

Five of nine finished in v1.1.0. The three v1.2.0 runs completed seven, eight and nine. In the last run Qwen started streaming after 1.92 seconds for the letter and 0.16 seconds for the compiler. The third run benefited from a loaded model and cached context. The initial run overlapped other tests. Ollama logs showed model loading was interrupted at the deadline. CPU load differed substantially between runs.

## What changed and what was checked

- The old build answered “Canal” for Australia's capital. An intermediate change to the prompt and direct routing produced “Canberra” in 4.65 seconds. The release uses a local GeoNames lookup on supported requests.
- In that intermediate run the Python comparison and recursion example began streaming, but still missed 45 seconds. Both final answers use introductory study notes. The comparison covers mutability and the recursion example includes a base case and a sum of 6.
- The correct increase from 80 to 100 is 25%. The binary search checks indices 3 and 5, finding 11 at index 5. Twelve days at 75 minutes per day is 15 hours. The local tools compute those results from the inputs.
- The last run produced a polite request for a two-day extension in fewer than 40 words and a two-sentence compiler definition. The definition described a common machine-code target. Compilers can also target other representations.
- There is no measured general improvement in Qwen throughput. An earlier run took 8 seconds for the compiler question on v1.1.0. Custom instructions and questions outside the supported patterns still depend on the selected model.

## Method and reproduction

These are development checks selected while tuning ORBIT. They include topics covered by the new local answers and are unsuitable as a general AI accuracy score or a comparison with ChatGPT.

The test used the Linux backend with a two-CPU quota, Ollama 0.40.24, Qwen3 1.7B, Auto mode, a fresh temporary conversation profile per case and cross-chat recall off. The same nine prompts were used throughout. The test counts time from submitting the question until the backend finishes, polling about every 50 ms. After 45 seconds the harness asks ORBIT to stop and discards partial output. The deadline is a test setting. Times exclude Windows startup, voice recognition and screen rendering. The tests do not simulate typing and do not invoke the new draft-triggered model preload.

With Ollama running and the model installed, run this from the repository root.

~~~sh
python tests/evaluate.py --timeout 45 --cases tests/response_cases.json
~~~

Each JSON line includes the question, selected model, actual answer source, first visible text, completion time and result. Run the same command again to measure variation. For the older build, supply the same [case file](../tests/response_cases.json) by absolute path. Its evaluator lacks the answer-source field.
