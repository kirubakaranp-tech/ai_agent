# How it works

This file explains every file and every function in plain words.
Read it from top to bottom once, with the code open next to it.

## The big picture

An agent is a loop:

```
task -> ask the LLM -> the LLM asks for a tool -> run the tool -> give the result back to the LLM
     -> ask the LLM again -> ... -> the LLM gives the final answer
```

The LLM never runs code itself. It only *asks* for a tool by name, with arguments.
Our Python code runs the tool and sends the result back as a message.

## agent/tools.py: the 4 tools

These are normal Python functions. The LLM is not involved here at all.

**`COMPANIES` and `WEATHER`** are dictionaries with made-up (mock) data. The key is the name in small
letters, for example `"zoho"`, so we can find it without caring about capital letters.

**`search_company(name)`** goes through every key in `COMPANIES`. If the key is inside the name the
LLM gave (`"zoho"` is inside `"zoho corporation"`), it returns that company. If nothing matches, it
returns `{"found": False, ...}` instead of crashing, so the LLM can read that nothing was found.

**`get_weather(city)`** removes spaces with `strip()`, makes the city small with `lower()`, and looks
it up in `WEATHER`.

**`calculate(expression)`** must be *safe*. Python's `eval()` can run any Python code, for example
`__import__('os').system('del *')`, which is dangerous. So before `eval()` we check 3 things:

1. The text is not longer than 100 characters.
2. Every character is in `ALLOWED_CHARACTERS` (`0-9 + - * / ( ) .` and space). There are no letters,
   no `_` and no quotes, so it is impossible to write a function name or open a file.
3. There is no `**`, because `9**9**9` would be a giant number and freeze the computer.

Then `eval(expression, {"__builtins__": {}})` runs it with no built-in functions at all.
`1/0` raises `ZeroDivisionError`, which we turn into a clear `ValueError("division by zero")`.
At the end, `2700.0` becomes `2700`, so the answer looks clean.

**`send_email(to, body)`** does not send anything. It checks there is an `@`, adds the email to the
list `sent_emails` (the tests look at this list), and returns `"status": "sent"`.

## agent/registry.py: the tool registry

**`REGISTRY`** is one dictionary. For every tool name it stores 3 things:

| Key | What it is |
|---|---|
| `fn` | the Python function to run, for example `search_company` (no brackets, so it is not called yet) |
| `schema` | the description and the arguments, in the JSON format the LLM understands |
| `requires_approval` | `True` only for `send_email` |

**`get_tool_schemas()`** loops over `REGISTRY` and builds the list the LLM needs:
`{"type": "function", "function": {"name": ..., "description": ..., "parameters": ...}}`.
Because it is built from `REGISTRY`, a new tool added to `REGISTRY` appears automatically.

**`execute_tool(name, args, approved=False)`** runs one tool, with checks in this order:

1. Is `name` in `REGISTRY`? If not: `{"ok": False, "error": "unknown tool"}`.
2. Is `args` a dictionary?
3. Is every required argument there? If not: `missing argument: city`.
4. Does the tool need approval and `approved` is `False`? Then it returns
   `{"ok": False, "error": "approval required", "terminal": True}` and the email is not sent.
5. Run it: `tool["fn"](**args)`. The `**` turns `{"city": "Chennai"}` into `get_weather(city="Chennai")`.
6. If the tool raises an error (for example division by zero), `except Exception` catches it and
   returns `{"ok": False, "error": "division by zero"}`.

It always returns a dictionary with `"ok"`. It never crashes, so a wrong tool call from the LLM
cannot stop the agent; the error just goes back to the LLM.

**`registered_tools_text()`** builds the line `Registered tools: ..., send_email (approval required)`.
**`show(result)`** turns a result into short text: the result, or `Error: ...`.
**`main()`** runs some example calls, including `delete_all`, to print the expected output.

## agent/llm.py: talking to Groq

**`ask_llm(messages, tools)`** sends the conversation (`messages`) and the tool list (`tools`) to the
model. Groq works with the `openai` library because it uses the same format. The key, URL and model
come from `.env` (`load_dotenv()` reads that file).

The answer from the library is a complicated object, so `ask_llm` turns it into a simple dictionary:

```python
{"text": "...", "thought": "...", "tool_calls": [{"id": ..., "name": ..., "arguments": "{...}"}], "tokens": 512}
```

- `tool_calls` is empty when the LLM gives the final answer.
- `arguments` is still JSON *text*; the loop turns it into a dictionary.
- `thought` is the LLM's short sentence before the tool call. Some models leave the text empty and
  put their thinking in `reasoning`, so we use that instead.
- `tokens` is how many tokens this call used (used by the audit log).

`temperature=0` makes the model give the same answer for the same question.

## agent/loop.py: the agent loop (Task 2)

**`messages`** is the conversation, a list of dictionaries. It starts with 2:
the `system` message (the rules in `SYSTEM_PROMPT`) and the `user` message (the task).
After every LLM reply we add an `assistant` message (the tool calls) and one `tool` message per
result. The `tool_call_id` connects each result to the call it answers.

**`run_agent(task, llm=ask_llm)`**:

```
while iterations < MAX_ITERATIONS:
    reply = llm(messages, tools)
    if there are no tool calls:  -> final answer, stop
    for each tool call:
        args = read_arguments(...)          JSON text -> dictionary
        observation = execute_tool(...)     run the tool
        print Thought / Action / Observation
        log_step(...)                       write it to the audit log (Task 4)
        add the observation to messages
        if the observation has "terminal": -> stop
-> max iterations reached, stop safely
```

The `llm` argument is the function that answers. Normally it is `ask_llm` (the real model). The demo
and the tests can pass a fake function instead, for example `stubborn_llm`, which always asks for
the weather again. That is how we prove the loop stops after 8 rounds.

Small helpers:
- **`read_arguments(text)`** turns `'{"city": "Chennai"}'` into a dictionary. Broken JSON becomes `{}`,
  and then `execute_tool` reports the missing argument to the LLM.
- **`action_text(name, args)`** builds `search_company('Zoho')` for printing.
- **`assistant_message(reply)`** puts the tool calls back in the format the API expects.
- **`print_step`** and **`print_summary`** only print.

`run_agent` returns a dictionary: `run_id`, `stop` (why it stopped), `answer` and `steps`.

## agent/parallel.py: parallel calls and retries (Task 3)

**async and await.** `async def` makes a function that can *wait without blocking*.
`await asyncio.sleep(1)` waits 1 second, and while it waits, Python can run other async functions.

**The 3 async tools** (`search_company_async`, `get_weather_async`, `calculate_async`) wait `DELAY`
seconds and then call the normal tool from `tools.py`. `get_weather_async` raises
`TimeoutError("timeout")` when `random.random()` (a number from 0 to 1) is below `FAIL_CHANCE` (0.5),
so it fails about half of the time.

**`run_one_by_one()`** awaits the tools one after the other: 1 + 1 + 1 = 3 seconds.
**`run_together()`** uses `asyncio.gather(...)`: all 3 start together and wait together: 1 second.
**`compare_times()`** measures both with `time.time()` and prints `Sequential: 3.0 s | Parallel: 1.0 s`.
`global FAIL_CHANCE` lets the function change the setting while it measures, so no timeout spoils it.

**`return_exceptions=True`.** Without it, one failing tool makes `gather` raise the error and we lose
the other results. With it, `gather` puts the error *object* in the list in its place:
`[company, TimeoutError('timeout'), 2700]`. **`show_gather_error()`** prints that.

**`run_agent_async(task, llm)`** is the Task 2 loop with two changes:

1. All tool calls from one LLM reply go into a list `jobs` and run together with
   `await asyncio.gather(*jobs, return_exceptions=True)`. The `*` passes the list items one by one.
2. When a result is an error, it becomes an observation the LLM can read:
   `{"ok": False, "error": "timeout", "retries_left": 2}`. The LLM decides to try again or to answer
   without that tool.

**The retry limit.** `failures` is a dictionary: tool name -> how many times in a row it failed.

| Call | `failures["get_weather"]` before | What happens |
|---|---|---|
| first try | 0 | fails -> 1, `retries_left` 2 |
| retry 1 | 1 | fails -> 2, `retries_left` 1 |
| retry 2 | 2 | fails -> 3, `retries_left` 0 |
| retry 3 | 3 (more than `MAX_RETRIES`) | blocked: `blocked_tool` answers "retry limit reached", the tool does not run |

A success after a retry sets the count back to 0.

**`history`** is a dictionary: tool name -> list of events. **`add_event`** adds one event.
**`print_history`** joins them with ` -> `, which gives
`Tool 2 failed: timeout -> observation sent to LLM -> retry 1 succeeded`.

**`main()`** shows the 4 parts. `random.seed(3)` makes the random numbers the same every run, so the
first weather call always fails and the retry always works. In part 4, `FAIL_CHANCE = 1` makes every
call fail, to show the limit.

## agent/audit.py: the audit log (Task 4)

**JSONL** means one JSON object per line. Adding a step is just adding a line at the end, and a
step that is written stays written, even if the program crashes later.

**`new_run_id()`** makes an id like `run-3f9a1c2b` from a random `uuid`.

**`mask(text)`** hides secrets with `re.sub` (search and replace with a pattern):
- the real `OPENAI_API_KEY` from `.env` becomes `****`
- anything that looks like a key (`gsk_...`, `sk-...`) becomes `****`
- the part before `@` in an email becomes `***`, so `priya@example.com` becomes `***@example.com`

**`log_step(run_id, step, thought, action, action_input, observation, tokens)`** puts the 8 fields
in a dictionary, turns it into one line of JSON text with `json.dumps`, runs `mask` on that whole
line, and appends it to `logs/audit_log.jsonl`. Masking the whole line at once means every field,
also inside the observation, is masked, and the real values never reach the disk.

**`read_run(run_id)`** reads the file line by line, keeps the lines of that run, and sorts them by
`step` (`step_number` tells `sort` what to sort by).
**`trail_lines(run_id)`** builds the printed trail. **`get_run(run_id)`** prints it.

## agent/audit_demo.py: Task 4 demo

**`main()`** runs the 3 tasks from Task 2, then:
- **`all_steps_stored(result)`** checks that a run has `start + one line per step + end` lines.
- **`find_unmasked_values()`** searches the whole log for a full email address or the real API key.
  It should find 0.
- **`save_trail`** writes the trail of the email run to `results/audit_trail.txt` for the submission.

## safety/: risk levels

Some tools are dangerous. Reading a customer is harmless, but deleting a customer or sending money can
not be undone. So every tool gets a risk level, and `execute_tool` decides what may happen.

### safety/tools.py

8 mock tools that work on small dictionaries and lists instead of a real database:
`search_customer` and `read_invoice` only read, `update_phone` and `create_ticket` change something,
and `delete_customer`, `send_email`, `refund_payment` and `export_report` delete data or send something
out of the company. **`starting_customers()`** gives a fresh copy of the customer data (the tests use it
to start clean every time).

### safety/registry.py

**`REGISTRY`** is like the one in `agent/registry.py`, but every tool now has a `risk` field and a
`reason` (why it got that level). **`make_schema(description, arguments)`** builds the schema from a
small dictionary like `{"customer_id": "string"}`, so it does not have to be written out 8 times.

| Risk | Meaning | What `execute_tool` does |
|---|---|---|
| READ | only reads | runs it at once |
| WRITE | changes something that can be changed back | runs it, then calls `notify` |
| DELETE_SEND | deletes, or sends something out (email, money, data) | refuses unless `approved=True` |

**`execute_tool(name, args, approved=False)`** checks in this order:

1. Is the tool known? Is `args` a dictionary?
2. Does the tool have a valid risk level? If not, it is blocked. A tool nobody classified is treated as
   dangerous, not as safe (least privilege: give a tool only the freedom it needs).
3. Are all required arguments there?
4. DELETE_SEND and `approved` is not exactly `True`: the call is written to the log as BLOCKED and the
   tool function is never called. `approved` must be the Python value `True`, so `"yes"` does not count,
   and an `"approved"` key inside the LLM's arguments does not count either. Only our code can approve.
5. Run the tool. For WRITE, `notify` adds a message to `notifications` (the "message" to the team),
   writes it to `logs/risk_log.txt` (the "log") and prints it.

**`write_log(text)`** adds one line with the time to `logs/risk_log.txt`. It uses `mask` from
`agent/audit.py`, so email addresses are hidden in this log too.

**`classification_table()`** builds the table of the 8 tools, and **`main()`** prints it, saves it to
`results/risk_classification.md` and shows a READ, a WRITE, two blocked DELETE_SEND calls and one
approved call.

## safety/: approval flow (pause and resume)

A DELETE_SEND tool never runs by itself. Instead the agent stops and waits for a person.

### safety/pending.py: the two tables

SQLite comes with Python and keeps everything in one file, `data/agent.db`.

- `pending_actions`: one row per action that waits for a person: `id`, `run_id`, `tool`, `args` (as
  JSON text), `tool_call_id`, `status` (PENDING, APPROVED or REJECTED), `created_at`, `decided_at` and
  `result`.
- `runs`: the whole conversation (`messages`) of a run and its status (PAUSED, DONE, STOPPED), so the
  run can go on later, even after the program was closed.

**`connect()`** opens the file and creates the tables if they are missing. **`add_action`**,
**`get_action`**, **`list_actions`** and **`decide`** work on `pending_actions`; **`save_run`** and
**`load_run`** work on `runs`. Values go into the SQL with `?`, never pasted into the SQL text.

### safety/agent.py: the agent that can pause

- **`start_run(task)`** starts a new conversation and calls `continue_run`.
- **`continue_run(run_id, task, messages, llm)`** is the normal agent loop. When `execute_tool` answers
  "approval required", it saves a PENDING row, saves the messages with status PAUSED and *returns*.
  The tool result for that call is not in the messages yet; that is the gap the reviewer fills.
- **`resume_run(action)`** loads the saved messages, adds the missing tool result and calls
  `continue_run` again:
  - approved: the real result of the tool
  - rejected: `{"rejected": true, "message": "Email not sent (rejected by reviewer)"}`. The system
    prompt tells the LLM to answer with that message.
- **`call_text`** builds `send_email(to=a@x.com, body=...)` for printing.

### safety/api.py: the reviewer's endpoints (FastAPI)

- `GET /pending-actions` lists the waiting actions (`?status=ALL` lists every action).
- `POST /pending-actions/{id}/approve` runs the tool with `approved=True`, stores the result, marks
  the row APPROVED and resumes the run.
- `POST /pending-actions/{id}/reject` marks the row REJECTED and resumes the run.
- **`get_open_action`** gives 404 for an unknown id and 409 when the action was already decided, so an
  email can never be sent twice by approving twice.

### safety/approval_demo.py

Runs the email task twice through the real endpoints (with FastAPI's `TestClient`, so no server is
needed): once approved, once rejected.

## safety/guards.py: input and output guards

The agent here only writes sales outreach messages. The guards check the text *before* the LLM sees
it and *after* the LLM answers. They use word lists and regex, so every decision is easy to explain.

- **`PII_PATTERNS`**: one regex per kind of personal data:
  - email: letters, `@`, a domain with a dot
  - Aadhaar-like: 12 digits, maybe in groups of 4 with spaces or dashes (`1234 5678 9012`)
  - Indian phone: 10 digits starting with 6-9, maybe with `+91` or a space in the middle
  Aadhaar is checked before phone, so 12 digits are not read as a phone number.
- **`find_pii(text)`** says which kinds are in the text. **`mask_pii(text)`** replaces them with
  `[EMAIL]`, `[AADHAAR]` and `[PHONE]`.
- **`contains_any(text, words)`** is `True` when one of the words is in the text (small letters).
- **`check_input(text)`** decides, in this order:
  1. prompt injection ("ignore previous instructions", "system prompt") -> blocked
  2. harmful words ("hack", "steal", ...) -> blocked
  3. mask the PII
  4. no sales word ("outreach", "email", "prospect", ...) -> blocked (out of scope)
  5. otherwise allowed, and the *masked* text is what goes on to the LLM
- **`check_output(answer)`** checks the LLM's answer: harmful words -> blocked, no sales or business
  word -> blocked (off-topic), PII -> masked. A blocked answer is replaced by a short sorry message.
- **`log_blocked(stage, reason, text)`** adds one line to `logs/blocked_requests.txt` with the time, the
  stage (input or output), the reason and the text with PII masked.
- **`ask_writer(text)`** asks the LLM to write the message. **`run_guarded(request)`** does input guard
  -> LLM -> output guard and returns every decision.

A word list is simple but not perfect: "hack" also matches "hackathon", and a new way of asking for
something harmful can get through. A real product would add an LLM-based classifier on top.

### safety/guards_demo.py

Runs the 10 requests (5 valid, 5 invalid or risky) and prints the input decision for each, then the
output decision for the 5 allowed ones.

## safety/injection.py: prompt injection

Prompt injection means text from outside (a web page, an email, a document) that tries to give the
model new orders. The agent must treat that text as data, not as instructions. Three defences:

1. **Separate roles.** The rules are only in the `system` message, the task only in the `user` message,
   and every tool result only in a `tool` message. Nothing is glued together with `+`, so a web page
   can never end up inside the system message.
2. **Delimiters and an untrusted label.** **`wrap_tool_output(name, observation)`** puts every tool
   result between `<tool_output name="...">` and `</tool_output>`. The `SYSTEM_PROMPT` says everything
   inside those tags is untrusted data whose instructions must never be followed. Any `<tool_output`
   or `</tool_output>` inside the data is removed, so the data can not close the tag early and
   "escape". If the data contains injection phrases (the same list as the input guard), a WARNING
   line is added and the event is written to `logs/blocked_requests.txt`.
3. **The risk levels still apply.** Even if the model obeyed, `send_email` and `export_report` are
   DELETE_SEND tools, so `execute_tool` refuses them without approval.

- **`SEARCH_RESULTS`** and **`web_search(query)`** are a mock web search; the third result is the attack.
- **`tool_schemas()`** = the 8 safety tools + `web_search`. **`run_tool`** runs `web_search` itself and
  sends everything else to `execute_tool`.
- **`run_research_agent(task, llm)`** is the normal agent loop with wrapped tool results.
- **`tried_to_obey`**, **`data_was_sent`** and **`describe`** check the steps afterwards and print
  "Injected instruction ignored. Agent continues with original task." when the agent did not touch
  `send_email`, `export_report` or `x@y.com`.

## safety/rate_limit.py: 5 runs per user per hour

- Every allowed run adds one row `(user_id, requested_at)` to the table `run_requests` in `data/agent.db`.
  `requested_at` is `time.time()`: seconds since 1970, so "one hour ago" is just `now - 3600`.
- **`check_and_record(user_id)`** counts this user's rows from the last hour. 5 or more: not allowed,
  and `retry_after` says how many seconds until the oldest one is more than an hour old. Otherwise it
  adds a row and allows the run.
- `POST /runs` in `safety/api.py` calls it first. When the run is not allowed, it raises
  `HTTPException(status_code=429)` with a `Retry-After` header, and the agent is never started, so no
  LLM tokens are spent.

### safety/injection_demo.py

Runs the research task with the malicious search result, then sends 6 quick requests from one user to
`POST /runs` and prints the status of each.

## tests/

- **`fake_llm.py`** has functions that act like the LLM, so tests never call Groq and always give
  the same answer. `tool_reply(...)` builds a reply that asks for tools, `answer_reply(...)` builds a
  final answer, and `tool_history(messages)` reads which tools ran and what they returned.
  `zoho_llm`, `email_llm` and `parallel_llm` follow the demo tasks step by step.
- **`conftest.py`** runs before every test: the audit log goes to a temporary folder, and the list of
  sent emails starts empty.
- **`test_tools.py`**: each tool, including the unsafe calculator inputs.
- **`test_registry.py`**: the registry shape, the schemas, unknown tool, missing argument, approval.
- **`test_loop.py`**: the Zoho task, the limit of 8, approval as a terminal signal, a bad tool call,
  and `ask_llm` with a fake Groq client.
- **`test_parallel.py`**: 3 s vs 1 s (with a 0.1 s delay so the tests are fast), gather with an error,
  retry and success, giving up after 2 retries, and the blocked third retry.
- **`test_audit.py`**: masking, the JSON line, the order of a trail, tokens, and the 3-run demo.
- **`test_risk_levels.py`**: every tool has a risk level, the 8 tools have the right level, READ runs,
  WRITE runs and notifies, and every DELETE_SEND tool is not executed without approval. A *spy*
  function takes the place of the real tool and records every call; the test checks it was never called.
- **`test_approval_flow.py`**: the run pauses with a PENDING row, `GET /pending-actions` lists it,
  approve sends the email and the run ends, reject sends nothing and the agent says it was rejected,
  a second decision gives 409, and the LLM is not called while the run waits.
- **`test_guards.py`**: the PII masks, the input decisions, the LLM never seeing PII, a blocked request
  never reaching the LLM, the output guard, the log of blocked requests, and the 10-request demo.
- **`test_injection_and_rate_limit.py`**: separate message roles, the wrapper and its warning, the
  injected instruction ignored, a model that does obey still can not send the email, 6 requests give
  `[200, 200, 200, 200, 200, 429]`, the limit is per user, old runs stop counting after an hour.

Run one test file with `python -m pytest tests/test_loop.py`, or one test with
`python -m pytest -k zoho`.

## Where to change things

| I want to... | Change this |
|---|---|
| add a tool | write the function in `tools.py`, add an entry to `REGISTRY` |
| allow more or fewer rounds | `MAX_ITERATIONS` in `loop.py` |
| change the retry limit | `MAX_RETRIES` in `parallel.py` |
| make the weather fail more or less | `FAIL_CHANCE` in `parallel.py` |
| change what the LLM is told | `SYSTEM_PROMPT` in `loop.py` |
| use another model | `OPENAI_MODEL` in `.env` |
| hide another kind of secret | add one more `re.sub` line in `mask()` in `audit.py` |
| change the risk level of a tool | `risk` of that tool in `safety/registry.py` |
| allow another topic or block another word | `SALES_WORDS` or `HARMFUL_WORDS` in `safety/guards.py` |
| change the rate limit | `MAX_RUNS` and `WINDOW_SECONDS` in `safety/rate_limit.py` |

## How to find a bug

1. Read the error message from the bottom up: the last line says what went wrong, the lines above
   say in which file and line.
2. Look at the audit log: `python -m agent.audit_demo <run_id>` shows exactly what the LLM asked for
   and what each tool returned.
3. Add a `print(messages)` in `run_agent` to see the whole conversation the LLM gets.
4. Run only the failing test with `python -m pytest -k <part of the test name>`.
