# Software Development Framework

**English** · [简体中文](README.zh.md)

**Tell Codex what to change. It finds the code, makes the edit and checks the result.**

Try “The save button stays disabled after a failed request. Fix it and keep my draft.” For a small, local fix, the plugin checks the affected behavior and gets an independent second look. No setup questionnaire, design document or command sequence is required.

For a full design, separate reviews, hidden tests and independent acceptance, use `/dev rigorous`. Automatic mode selects this path for high-risk changes. Project rules still apply.

[Install](#installation) · [Choose a skill](#choose-a-skill) · [Development modes](#development-modes) · [Project maps](#project-maps) · [Documentation](#documentation)

## Describe what you want

Select **Software Development Framework** in Codex and describe the task. The plugin chooses a skill based on your request and the conversation so far. You can also use commands or skill cards.

| You say | What happens |
| --- | --- |
| “Where did we leave off yesterday?” | Checks dated progress and remaining work without changing files. |
| “@Software Development Framework What's still unfinished?” | Shows a [four-column Kanban board](plugins/software-development-framework/skills/software-development-framework/references/progress.md#对话内看板) directly in Codex. Select a card for sources, blockers and checks. Also available as `/status kanban`. |
| “Where would I change this button?” | Locates the file, line and click handler. |
| “Rename just that button to Favorite.” | Uses the previous location, limits the edit to that button and verifies it. |
| “My favorites disappear when I refresh. Find out why. Leave the code alone for now.” | Investigates without editing and reports evidence and possible fixes. |
| “Go ahead and fix that. Leave the database unchanged.” | Picks up the same issue, works within the constraint, and verifies the fix. |
| “Write up the favorites flow before you implement it.” | Reviews the design, saves it, reads it back, then proceeds to implementation and verification. |
| “Check for anything missing from my original request.” | Independently checks the result and lists gaps without changing the implementation. |
| “Can I merge this PR yet?” | Checks merge conditions only. |

“Continue” resumes the one unfinished task you already authorized. If several interpretations are possible, the plugin checks the context and asks for clarification when needed. Routing applies only when you invoke this plugin.

### Design through conversation

Select the plugin once to start. You can refine the same design over several turns.

> **You** — @Software Development Framework I'm building a dictionary. Let's talk through favorites first.
>
> **Codex** — Readers could tap a star on an entry and return to it from Favorites. Should they be able to save entries while signed out?
>
> **You** — Yes, keep them on this device for now. Add a star to search results too.
>
> **Codex** — Both screens will use the same local favorites. Removing a favorite on either screen updates the other. We still need to decide what happens when the reader signs in.

Ask for a summary to see the full proposal in chat. “Save the design” starts review and saving. “Start implementing” authorizes development.

## Change a requirement or resume work

Try “Keep the source file intact if import fails. Leave the export format open.” Later, say “Approve import only. Check that a failed import leaves the file unchanged.” On return, ask “What did we finish, and which results still hold?”

- `/wish` and `/design` share a [revision history](plugins/software-development-framework/skills/software-development-framework/references/intake.md) for corrections, splits, merges, withdrawals, and affected tests.
- `/approve` and `/dev` follow the [approved scope](plugins/software-development-framework/skills/software-development-framework/references/lifecycle.md). The import check must include the original-file constraint. A passing import leaves export undecided.
- `/status` and `/resume` can [read progress](plugins/software-development-framework/skills/software-development-framework/references/progress.md) without running commands again. `/verify` checks current files and [regression gaps](plugins/software-development-framework/skills/software-development-framework/references/verify.md). `/eval` can [reveal turns in order](plugins/software-development-framework/skills/software-development-framework/references/eval.md) to test pauses and corrections.

### Correct just one operation

“Let me pick a target for a new task” and “Open an existing record directly” can both hold. If you then ask to move only the second control, the framework checks the [target, entry point and version](plugins/software-development-framework/skills/software-development-framework/references/intake.md#更正对象与答复). Late replies are checked against intervening decisions. Independent suggestions stay visible without blocking delivery. Open user decisions still count.

One command can [check multiple requirements](plugins/software-development-framework/skills/software-development-framework/references/progress.md#可选开发自测). Progress keeps separate results by behavior and environment. Try the [three multi-turn calibration tasks](benchmarks/turns) to exercise corrections, read-only design and resumption. The evaluator can also pair two plugin versions on the same turns.

## Installation

### Codex CLI

```sh
codex plugin marketplace add Mryan2005/Doppo-Ginkaku --ref main
codex plugin add software-development-framework@mryan2005-framework
```

### Codex desktop

Register the marketplace with the first command above. Open **Plugins** in Codex, search for **Software Development Framework**, and install it. If you already installed it with the CLI, start a new project session.

## Choose a skill

The plugin includes 29 skills. Select a card or ask [`$software-development-framework`](plugins/software-development-framework/skills/software-development-framework/SKILL.md) which skill to use. For example, “Where should I start if I want to add favorites to my dictionary?” A usage question returns suggested commands and expected outputs.

`/` introduces a request to the Framework. `$` identifies a skill.

When taking on a project, the Framework first establishes its purpose, users and scope. It reuses what is already known, so a small fix can still go straight to coding. Testing, independent acceptance, publishing a release and deploying to a specific environment are separate actions.

| Stage | Skill | Example |
| --- | --- | --- |
| Product definition | [`$product`](plugins/software-development-framework/skills/product/SKILL.md) | What is this program for, who uses it, and where does its responsibility end? |
| Business modeling | [`$business-model`](plugins/software-development-framework/skills/business-model/SKILL.md) | Who handles a favorite request and what can go wrong? |
| Requirements analysis | [`$wish`](plugins/software-development-framework/skills/wish/SKILL.md) | Define what must be saved and outline a solution. |
| Analysis and design | [`$design`](plugins/software-development-framework/skills/design/SKILL.md) | Model ownership and state transitions, then specify the API. |
| Coding | [`$dev`](plugins/software-development-framework/skills/dev/SKILL.md) | Implement the selected change. |
| Testing | [`$test`](plugins/software-development-framework/skills/test/SKILL.md) | Run a case, save it on request, or rerun it by ID or name. |
| Deployment | [`$deploy`](plugins/software-development-framework/skills/deploy/SKILL.md) | Check staging readiness without deploying. |

Try “Start with an empty list, save tea twice and check there is one entry.” This is a one-off test. Ask “Save that case as Duplicate favorite” and then “Rerun Duplicate favorite.” Use `/test list` to see IDs and `/test run T001` to rerun one. [Custom cases](plugins/software-development-framework/skills/test/references/custom-cases.md) stay local to the project. `no-save` previews without running or saving.

| Other tasks | Skills |
| --- | --- |
| Set up a project and shared agent rules | [`$init`](plugins/software-development-framework/skills/init/SKILL.md), [`$agent-rules`](plugins/software-development-framework/skills/agent-rules/SKILL.md) |
| Explore code, diagnose defects, and identify improvements | [`$project-map`](plugins/software-development-framework/skills/project-map/SKILL.md), [`$analyze`](plugins/software-development-framework/skills/analyze/SKILL.md) |
| Read a UI mind map or map screens and transitions | [`$page-flow`](plugins/software-development-framework/skills/page-flow/SKILL.md) |
| Approve a revision | [`$approve`](plugins/software-development-framework/skills/approve/SKILL.md) |
| Save a design and implement it in one request | [`$quick-dev`](plugins/software-development-framework/skills/quick-dev/SKILL.md) |
| Set a UI theme and preview existing features | [`$theme-design`](plugins/software-development-framework/skills/theme-design/SKILL.md), [`$preview`](plugins/software-development-framework/skills/preview/SKILL.md) |
| Independently verify and benchmark | [`$verify`](plugins/software-development-framework/skills/verify/SKILL.md), [`$eval`](plugins/software-development-framework/skills/eval/SKILL.md) |
| Generate test cases, datasets or practice questions | [`$test-data`](plugins/software-development-framework/skills/test-data/SKILL.md) |
| Draft or review Chinese graduation assignments, proposals and theses | [`$graduation-docs`](plugins/software-development-framework/skills/graduation-docs/SKILL.md) |
| Check progress, resume a task, and plan a version | [`$status`](plugins/software-development-framework/skills/status/SKILL.md), [`$resume`](plugins/software-development-framework/skills/resume/SKILL.md), [`$version`](plugins/software-development-framework/skills/version/SKILL.md) |
| Review a PR and publish a version | [`$merge`](plugins/software-development-framework/skills/merge/SKILL.md), [`$release`](plugins/software-development-framework/skills/release/SKILL.md) |
| Practice decisions, manage project lessons, and report plugin issues | [`$train`](plugins/software-development-framework/skills/train/SKILL.md), [`$experience`](plugins/software-development-framework/skills/experience/SKILL.md), [`$feedback`](plugins/software-development-framework/skills/feedback/SKILL.md) |

If another plugin has a skill with the same name, select the card under **Software Development Framework**, such as `software-development-framework:wish`. Subcommands stay within their parent skill. `/train wish` practices inference, `/design review` reviews an existing design, and `/merge status` inspects a PR. Add `no-save` to a combined request to keep every stage read-only and see results in chat.

## Working on a project

### Turn a mind map into a page design

Attach a screenshot, a text outline, or a modern XMind file in chat and ask “Turn this map into a page design.” Without an attachment, try “Show how search and favorites open the same entry and where Back takes me.” Use `/page-flow` directly or provide the map to `/design`.

Select a page to inspect its contents, triggers, destinations, and return behavior for each entry point. Applying an edit updates both ends of a transition and the draft. Send changes back to the design conversation when ready. Groups, local actions, and unclear links do not create navigation edges.

When converting an attachment to a design, the plugin transcribes the original hierarchy to Markdown. After review, the **same design document** contains that outline, page details, and a Mermaid flowchart. The source stays intact. Use `no-save` for a reply only. The interactive view uses Node.js 20+. Transcription uses Python 3.10+. You can edit by conversation on hosts without interactive views.

### Generate test cases or practice data

Describe the rules and the examples you need. If you provide a data structure, the skill follows its fields and types.

```text
/test-cases A reader can borrow 1 to 5 books. Cover both endpoints and both out-of-range neighbors.
/dataset Readers may borrow 1 to 5 books. Write 8 practice questions for librarians with a separate answer key in Markdown.
/test-data A quantity of 1 through 5 is valid. Use {"count": 2} as the shape. Generate 4 tests and 6 JSONL samples.
```

The [generator](plugins/software-development-framework/skills/test-data/SKILL.md) produces test pseudocode, JSONL with inputs, expected results and criteria, or separate Markdown exercises and answers. Request JSONL for both outputs to keep test inputs and expected values in machine-readable form. Ask for files to save a new bundle. `no-save` keeps the results in the reply. Generating examples leaves training, test execution and uploads to separate requests.

### Write graduation documents

```text
/graduation-docs no-save Draft a Chinese proposal from the assignment. Keep the sample’s headings and give me plain text for each field.
/graduation-docs Continue the thesis in a separate Word copy. Use the test log for results and flag missing evidence separately.
```

The skill follows the supplied template and keeps planned work separate from observed results. Drafting does not start development or submit a form.

### Find and revise a requirement

Ask “Find the favorites design” or “Show R001 in this task.” A [searchable Markdown index](plugins/software-development-framework/skills/software-development-framework/references/requirement-drafts.md) at `docs/requirements/INDEX.md` links each requirement to its files. Search returns up to three short matches by default. Open the relevant section and follow its dependencies as needed.

`/wish` records requirements analysis followed by preliminary design in `wish.md`. `/design` saves the reviewed model and detailed design in `design.md` beside it in `docs/requirements/<task-UUID>/R001/`. Larger tasks can group requirement folders by module. Corrections update the same files. Give a new design its own ID only when it needs independent treatment. Separate tasks can reuse the same ID safely.

### Reconstruct a design from existing code

Run [`/init`](plugins/software-development-framework/skills/init/SKILL.md) in an existing project. If the project lacks an equivalent design, the plugin reconstructs the product definition and business processes, then the analysis and detailed design for each requirement. It preserves handwritten documents and skips empty projects. Use `/init no-save` to preview.

Existing combined drafts stay intact. Ask to split a specific file to create separate copies. You can also check it, fill gaps, or request a rewrite against the current code. Try `/init rewrite docs/design.md no-save` to preview a separate draft that traces the original requirements and flags differences from the code.

Ask “Who is this product for?” or use `/product` to describe a new idea. Use `/init check product` to inspect an existing project without writing files. The Framework distinguishes documented goals from observed behavior and flags conflicting or missing evidence. A reviewed initialization saves the shared definition once at `docs/requirements/product.md` and links it from the index.

Use `/init check business` for a read-only view of actors, objects, triggers, rules, exceptions, outcomes and source locations. Each process gets its own file such as `docs/requirements/<task-uuid>/B001/business.md`. Multiple requirements can refer to it. Search from either ID to find the other side.

After modeling the business, the plugin infers requirements from observable behavior and checks the implementation against existing documents. Run `/init check wish` for that step alone. It lists source locations, potential duplicates or conflicts, entry points without a matching requirement, and error cases to investigate. Inferred product intent stays open for confirmation.

| Stage and file | Example for dictionary favorites |
| --- | --- |
| `/product` product definition · `product.md` | Readers use the dictionary to look up entries. An external editorial system maintains the source material. |
| `/business-model` business modeling · `business.md` | Trace who saves an entry, how a saved entry becomes visible, and what happens on failure. |
| [`/wish`](plugins/software-development-framework/skills/wish/SKILL.md) requirements analysis · `wish.md` | Who saves an entry? What should they see after a repeated tap or a failed save? |
| `/wish` preliminary design · `wish.md` | Outline the path from the entry page to the favorites list, how the pages and service share the work, and how the user recovers from failure. |
| [`/design`](plugins/software-development-framework/skills/design/SKILL.md) modeling · `design.md` | Relate the user, entry, and saved record. Describe changes in state and what survives a failed save. |
| `/design` detailed design · `design.md` | Specify interfaces, writes, failure paths, pseudocode, code skeletons, and acceptance cases for repeated taps and failures. |

Each section cites the source. The draft separates unverified behavior from confirmed requirements and must pass independent syntax and logic reviews before saving. See the [reconstruction workflow](plugins/software-development-framework/skills/init/references/as-built.md).

### Compare a reference and decide what to build next

```text
/wish Compare offline retries with the old spec and this screenshot. Which gaps matter most?
/design Let people retry without retyping. Keep successful searches unchanged. Show the order of changes and acceptance cases.
```

You can also ask “Compared with this project, what should we improve first?” Both `/wish` and `/design` [show you the gaps and options](plugins/software-development-framework/skills/software-development-framework/references/reference-comparison.md) in chat. Each option identifies where behavior differs, which part to adopt, and the trade-offs. Choose multiple options or just part of one. Try “Take 1 and 3, defer 2, and keep our layout.” Only selected behavior moves into the design. Use `no-save` for a reply only.

### From requirements to implementation

1. Use `/wish` to identify goals, actors, constraints, observable outcomes, and open questions. It then outlines the workflow, module responsibilities, and trade-offs for the selected scope.
2. Use `/design` to model objects, states, and interactions, then specify interfaces, failure handling, pseudocode, skeletons, and acceptance cases. You can start here with clear requirements or ask for just one step, such as modeling.
3. Use `/dev` to implement and run project tests. All stages share a checklist that retains the original answers, restrictions, and exceptions.

A correction such as “change only the timeout to 45 seconds” keeps the other constraints in force. [Revision comparisons](plugins/software-development-framework/skills/software-development-framework/references/intake.md#只读取本轮变化) show just the changes when the previous checklist is available. A detailed design links each acceptance case back to a confirmed requirement. A handoff tied to a task expires when its revision changes, even if the wording later returns to its original form.

When saving is allowed, the plugin records the guided discussion outside the project. With `no-save`, it shows the complete checklist in chat. Requirements and designs use UTF-8 Markdown, with text UML in fenced blocks. The plugin does not generate PDF design documents. If existing requirements have missing or conflicting IDs, it asks whether to update the text, create a separate mapping, or defer the decision.

The [project map](plugins/software-development-framework/skills/software-development-framework/references/project-context.md) supports each stage. `/wish` locates existing features. `/design` links requirements to entry points, reusable components, callers, and regression coverage. `/dev` checks the source revision and actual calls before editing. `/verify` uses the final diff to revisit affected behavior. When allowed, the plugin incrementally indexes Python and SQL by content outside the project. Quick uses a summary. Independent verification rebuilds evidence from current source. You can use this workflow without exporting a 3D map.

The [quality report](plugins/software-development-framework/skills/software-development-framework/references/quality.md) compares duplication, dependency cycles, and complex functions before and after the change. It highlights scope, reuse, and remaining risks. Automated metrics focus on Python. For other languages, supplement them with project tools.

Design review checks requirement coverage, syntax, and logic. Checks require Python 3.10 or later. SQL checks also require the dependencies bundled with the skill. Independent review needs a working Codex CLI that can sign in. See [review and environment requirements](plugins/software-development-framework/skills/software-development-framework/references/syntax-review.md).

Use [`$agent-rules`](plugins/software-development-framework/skills/agent-rules/SKILL.md) to maintain shared rules and their scope. Independent reviewers use dedicated configurations and isolated sessions.

### Review a change

Ask **@Software Development Framework** to “review this diff” or send `/review` to the plugin. The review is read-only. It reports privacy and security separately, cites the evidence without disclosing private values, and flags missing evidence. Design and development reviews use the same checks. A syntax pass alone cannot establish either result.

### Debugging and performance

“Search for A and then B. Sometimes I get A. Fix it.” Codex checks request order and [what the user actually sees](plugins/software-development-framework/skills/software-development-framework/references/runtime.md). The test delays A until B has rendered, then checks the screen again. If only the service can be tested, the interface remains unverified.

“Speed up search without changing the order of the results.” Codex isolates one cause at a time and [compares repeated measurements](plugins/software-development-framework/skills/software-development-framework/references/performance.md) under the same load. The comparison separates improvement, variation and target attainment. A change in results or side effects invalidates the comparison.

### Agile development

Describe the change or invoke [`/agile`](plugins/software-development-framework/skills/dev/SKILL.md). Codex starts work, asks when a decision belongs to you, and continues unaffected work while waiting. Your answer resumes implementation and testing automatically.

```text
/agile If a dictionary search fails, keep the input, show Retry, and refresh the results when retry succeeds.
```

If the reader edits the query before retrying and the project has no rule for that case, Codex asks whether to retry the original query or use the new one. It can still implement input retention and error feedback in the meantime. Your answer becomes a test case.

Agile development normally skips a separate design document. Risk still determines the checks, including stricter checks for database and permission changes. Use `/agile no-save` to preview scope and verification. Choose `/quick-dev` when you want a saved design first.

### Quick development with a saved design

Ask Codex to save the design first and then implement it, or use [`/quick-dev`](plugins/software-development-framework/skills/quick-dev/SKILL.md).

```text
/quick-dev If a dictionary search fails, keep the input, show Retry, and refresh the results when retry succeeds.
```

1. **Confirm the request.** Keep prior decisions and corrections. Ask only about unresolved conditions that affect the result.
2. **Save the design.** Link reuse decisions, pseudocode, code skeletons, and acceptance cases to each requirement. After syntax and logic reviews, save and verify the drafts in their requirement folders and update the index.
3. **Implement and verify.** The developer checks the document and revision before editing. An independent verifier retests the behavior. You receive the document link, code changes, results, and gaps.

You can skip entering `/wish`, `/design`, and `/dev` separately. Project approval rules still apply. Development pauses if the save fails or the document changes. `/quick-dev no-save` shows the draft only. For a small low-risk fix without a document, use `/dev quick`.

### Development modes

Once you invoke `$software-development-framework`, describe the change or use `/dev <task>`. The plugin checks entry points and callers, then chooses a mode based on the scope, risk, and complexity. Requests for analysis, design, or read-only work stay within that scope.

| Mode | Typical use | Workflow |
| --- | --- | --- |
| **Quick** | Copy edits and small, local fixes | Locate → edit → targeted checks and independent review |
| **Standard** | Ordinary features | Requirements → brief design → implementation → independent acceptance |
| **Rigorous** | Core logic, databases, concurrency, and large refactors | Detailed design → independent reviews → implementation → hidden tests → independent acceptance |

```text
/dev quick Fix the button label.
/dev standard Add favorites to the dictionary.
/dev rigorous Refactor the order payment system.
```

Development and final acceptance run in separate sessions. Standard adds a requirements review before acceptance. Rigorous also isolates design review, hidden tests, and source review. The host manages [role assignments](plugins/software-development-framework/skills/software-development-framework/references/engineering-team.md) and reports any missing independent checks. Automatic mode escalates if the scope grows. An explicit mode applies to the current task, subject to project approvals and required checks. See [selection rules and examples](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Development-Modes).

### Token estimates and agent assignments

Ask “Estimate the token use and agent assignments for these tasks without starting development.” The plugin inspects the scope read-only and explains each estimate. During development it estimates internally by default.

Risk sets the scope of checks, complexity sets reasoning effort, and the token estimate guides batching. The effort column below applies to older calls that omit both `--risk` and `--complexity`.

| Estimate | Legacy reasoning effort | Example |
| --- | --- | --- |
| **Less Token** | `high` | When editing a favorites tooltip, check the text and display conditions. Skip unrelated sync tests. |
| **More Token** | `xhigh` | When changing sync logic, test callers in batches and cover conflicts, recovery, and cross-device integration. Avoid repeating equivalent inputs. |

In `/dev` and `/agile`, the current agent keeps its progress and uncommitted changes. If it is building dictionary favorites and you ask it to fix a typo in Settings too, a separate agent handles the typo while work on favorites continues. A follow-up about keeping the scroll position after removing a favorite goes to the original agent.

Only the affected work waits for a dependency, a conflicting edit, or a free agent. Each mode keeps its required checks. Independent acceptance stays separate from every implementer in the batch.

Work stays within the approved design revision and sections. For a task without a design, the agent follows your explicit request and asks about missing decisions that affect the result. A request to change a label in Favorites leaves Settings and the shared theme alone. For UI or cross-module work, the [edit scope check](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#改动范围) compares files with their actual state at the start, including uncommitted edits. Reviewers also check other screens that use the same styles or components. Changes beyond the agreed scope need your confirmation.

Use the strongest suitable model the host supports. Isolated reviews request `gpt-6.3-astra` by default. The coordinator can set `SDF_MODEL` for that invocation. Neither token tier switches to a smaller model or edits global settings. Keep requested settings separate from host observations. [Measure tokens per successful delivery](plugins/software-development-framework/skills/software-development-framework/references/eval.md#用量汇总) only when all sessions, failures, and retries are accounted for.

Trace a requirement to the code that can break it. [Pair a counterexample with a control](plugins/software-development-framework/skills/software-development-framework/references/design-acceptance.md#反例与对照) using existing acceptance cases. For example, check that a late save response preserves new edits and that a current response still succeeds. Development fixes confirmed defects within scope. Independent verification reruns both paths.

[Look up a symbol](plugins/software-development-framework/skills/project-map/references/symbols.md) in Python, TypeScript, or TSX. Inspect the signature and reference hints first, then request the full definition at the same revision. Confirm ambiguous matches and unresolved calls in source. [Page through long logs](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#读取长输出) without discarding the original evidence.

With a known prior revision, `/wish` and `/design` can read just the changes before a complete handoff check. During `/dev`, [`--brief-dir`](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#可执行验收) shows counts and problems first. The full receipt, raw JUnit report and test log stay outside the project for review and verification.

`/dev` [defaults to zero new test files](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#测试脚本取舍). Check a copy edit where the text appears. For duplicate favorites, rerun the existing favorites test and add a retry case there if coverage is missing. Keep one-off probes out of the project. When a new suite is necessary, group related cases by module and runtime.

[Select development tests by impact](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#按影响筛选自测). The map follows Python and SQL dependencies, Java and Kotlin imports and symbols, same-package Go references, relative JS/TS imports and local C/C++ includes. Keep approved cases and required checks. Rigorous and independent acceptance cover all affected paths. Investigate failures and gaps with targeted checks. Reserve repository-wide regression for a fixed candidate when creating a new version.

Without comparable measurements, the plugin gives a category only. With at least two complete records for similar tasks in the same project, it can report the historical range including the main session, subagents, and rework. It flags hosts that cannot change reasoning effort. See [estimation criteria](plugins/software-development-framework/skills/software-development-framework/references/project-context.md#任务-token-预估) and [agent scheduling](plugins/software-development-framework/skills/software-development-framework/references/engineering-team.md#按预计用量安排-agent).

### Verify delivery and measure accuracy

Send these requests to the Framework in Codex.

```text
/verify Check the dictionary requirements one by one. List actions, results, and untested cases.
/eval Compare vanilla Codex and this plugin on the dictionary autocomplete example.
/eval Run a four-way blind benchmark over multiple rounds on three fixed historical changes. Include all subagent and rework tokens.
```

- [`/verify`](plugins/software-development-framework/skills/software-development-framework/references/verify.md) uses an independent verifier to look for counterexamples in the original request and current source. It reruns assertions and affected regression tests. Replaying an old report read-only leaves `delivery_verified` set to `false`. Standalone verification leaves the implementation untouched.
- [`/eval`](plugins/software-development-framework/skills/software-development-framework/references/eval.md) supports [paired comparisons](benchmarks/dictionary) and a [four-way benchmark](benchmarks/calibration). Fix the prompt, versions, model, and budget. Track completion, first-pass acceptance, hidden tests, regressions, duplication, rework, total tokens, and false completion claims. A 20% token reduction at comparable quality is a target awaiting measurement. See [usage and limits](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Verification-and-Evaluation).

## Project maps

### Architecture as text

Run **`/project-map text`** or ask Codex to describe the architecture using the current code and project knowledge. It compares project documents, confirmed designs, and business annotations against one source revision. It cites both sides of any disagreement and keeps unconfirmed proposals separate from implemented behavior.

The command produces three independently maintainable Markdown files. Their filenames are in Chinese.

| File | Contents |
| --- | --- |
| `系统架构图.md` | System architecture, entry points, module relationships, and data flow in text and arrows. |
| `模块职责.md` | Module responsibilities, consumers, dependencies, and source locations. |
| `接口契约.md` | Interface contracts, inputs, outputs, failure behavior, and side effects. |

Files go outside the project by default. Set a directory with `/project-map text --output docs/architecture`. Existing files with different contents are preserved. Use `/project-map text no-save` for chat output only. See [sources, discrepancies, and coverage](plugins/software-development-framework/skills/project-map/references/text-framework.md).

### Interactive offline map

Run **`/project-map`**, **`/project-map html`**, or [`$project-map html`](plugins/software-development-framework/skills/project-map/SKILL.md) in a project session. Codex returns a link to `project-map.html`. The viewer and data are embedded, so you can open it offline without a server.

```text
/project-map
/project-map 2d
/project-map html --view 2d --output docs/project-map.html
/project-map Show ./web, ./api, and ./shared on one map. Show arrows only after I select a project or box.
/project-map Generate HTML with business flowcharts and a Quick Start guide.
```

The default export uses static source evidence. It is stored outside the project, separately from the annotated export, unless you supply `--output`. Ask for explanations to add source-based notes. For a question about callers or impact, you can query the code directly. `no-save` returns the analysis in chat.

**Quick Start** (快速了解) opens a separate page in the same HTML file. Choose a question to see a short answer, a reading path, and relevant code. Append `#quick-start` to open this page directly. A localhost-only live preview is also available. Large maps initially group objects by functional room.

Switch between **3D**, **2D**, and the **dependency table** in the upper-right corner. The default is 3D. The 2D floor plan supports dragging and wheel zoom. Both 2D and the table work without WebGL. Switching views preserves the selection.

| Floor | What to explore |
| --- | --- |
| L4 · Interfaces | APIs and interfaces that external applications call through handles, in separate rooms. |
| L3 · Business logic | Business flows, decisions, actions, and outcomes. |
| L2 · Data access | Tables, fields, and constraints. Copy the formatted `CREATE TABLE` statement from table details. |
| L1 · Infrastructure | Project modules, frameworks, and packages. |

Click a room sign to enter. Select a box to reveal directional links and dim other boxes. **Related code** groups locations by file and shows purpose and line numbers. Copy a location or link an export to a fixed commit in a public GitHub repository to jump directly to source lines.

The handle room appears only with evidence of a window message receiver or a library export accepting an instance handle. Internal resources such as database connections and file streams stay in the business description.

[Multi-project maps](plugins/software-development-framework/skills/project-map/references/multiple-projects.md) keep each project's rooms, namesakes, and source locations distinct. Select a project in the sidebar for cross-project relationships or a box for its direct links. In 3D, railways connect project stations and arrows connect objects inside a building. Double-click a building name to focus, click a track for evidence, or open Data Transfer to animate a verified cross-project path. In 2D, arrows point from consumer to dependency, such as a frontend file calling a backend API. Click empty space or press Esc to hide links. Ambiguous method and path matches stay unlinked until verified.

For [Android maps](plugins/software-development-framework/skills/project-map/references/android-map.md), select an L4 screen to switch between available layouts and locales or enlarge a preview. L3 shows business flows, L2 collects SQLite, JSON, and localization resources, and L1 contains non-UI Java or Kotlin code. Previews use local static resources and explain missing materials.

### Find code and follow a flow

Use the search bar, `/`, or `Ctrl/Cmd + K` to find names, paths, or business terms. Filter by interface, function, class, method, attribute, package, flow, table, or guide. Interface search covers APIs and external handles. Function search includes handlers. Use ↑ and ↓ to select a result and Enter to open it.

Open an L3 business flow and switch between **Overview** (泛流程图) and **Details** (细节流程图). The overview groups sequential actions into stages. Choose a step to inspect its source line, explanation, and related objects. Enlarge the diagram to zoom and trace branches, retries, failures, and joins. Choose **Copy Mermaid** (复制 Mermaid) to copy the current view as a Markdown code block. Designs and `/project-map text` use Mermaid flowcharts. Identical overview and detail diagrams appear only once.

For project-owned packages, inspect a class's purpose, base classes, attributes, and method signatures. Click a member or search for `Class.member`. Methods distinguish direct calls from references such as callbacks. Attributes list reads, writes, and mutations. Follow a caller to another member or select a line number in Related code. Static analysis can miss calls resolved at runtime.

### Trace data transfers

Right-click a box on any floor in 2D or 3D, or a name in the dependency table, and select **Data transfer** (数据传输). Choose an entity, DTO, or data class to see field types and any verified table mapping. Switch business flows when several use the same table.

A typical request follows `API → handler → service → repository → table`. The return value appears below the request path. An ID-only request can also be traced, for example `DELETE /items/{id} → controller → service → repository → table` with a verified `HTTP 204` response and no body.

Select a card for its purpose and adjacent incoming and outgoing transfers. Select an arrow for evidence, direction, and source location. **Locate on map** returns to the box. A definition without a verified transfer still shows known fields, constraints, and source locations, without speculative arrows.

For an L4 API, **Data transfer** is also available next to **API debugging** and inside the debugger. Close the diagram to resume editing.

Automatic detection covers structured Python objects, explicitly bound path parameters and direct argument passing, and JavaScript or TypeScript `fetch` and `axios` calls that match a unique API contract. Use [source annotations](plugins/software-development-framework/skills/project-map/references/object-transfers.md) for other stacks and database operations. The map uses static evidence and collects no runtime traffic.

### Debug an API

Select an endpoint and open **API debugging** (API 调试). Enter the server address at the top. The path updates as parameters change. Edit query parameters and headers on the left, uncheck rows to disable them temporarily, and validate or format JSON request bodies.

Click **Send** or press `Ctrl / ⌘ + Enter`. The right pane shows HTTP status, elapsed time, body, and headers. You can switch to raw output and copy it. **Write requests can change server data.** Cancelling the wait cannot undo a request already sent.

Press Esc or close the window to return to the map. Reopening the same endpoint keeps your draft. Selecting another object clears the debugging session. Exports exclude drafts and responses.

### Map requirements and limitations

Parsing requires Python 3.10+ and the [map dependencies](plugins/software-development-framework/skills/project-map/scripts/requirements-map.txt). The scanner reads local files by default. Explicitly selected public distributions can include PyPI metadata. The general CLI scanner's Java support covers explicit JPA table mappings. Its C/C++ support focuses on handle interfaces. Check exports before sharing because they include code locations and database schemas. See [usage and limitations](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Project-Map).

## Analysis, training, and project knowledge

### Find defects and improvements

> @Software Development Framework What defects can you find in this software? What could we simplify?

Use `/analyze` or [`$analyze`](plugins/software-development-framework/skills/analyze/SKILL.md) on a project, module, diff, or symptom. Try `/analyze Why does the app show success after saving a favorite fails?`

Reports separate **confirmed defects**, **risks to investigate**, and **improvement ideas** by user impact. They identify triggers, evidence, regression checks, expected benefits, costs, and ways to measure results. By default, analysis stays in chat and leaves the target software unmodified and unexecuted. Follow up with `/wish`, `/design`, or `/verify`.

The [read-only scanner](tools/project-map/README.md#软件体检) uses Python syntax trees and local imports, with targeted text matching for C/C++, Rust, and QML. Codex can inspect other languages directly. Check static findings and apparent gaps against actual behavior.

### Fix a reported bug

Try “Saving timed out. Now my draft is gone and Save is disabled. Why?” to inspect the failure without editing. Follow up with “Fix that. Let me retry manually.” Codex reuses the original scenario and checks that the draft survives, Save works again, and the app waits for your next click.

The [repair workflow](plugins/software-development-framework/skills/software-development-framework/references/bug-repair.md) distinguishes an observed failure from a suspected cause. When the project produces JUnit, [compare the two reports](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#核验修复) to check the same failing test before and after the fix. Use `--control` to check that a related behavior still passes on both versions. A skipped test or a setup error cannot establish that the bug was reproduced.

### Practice requirement inference with JitRL

The [bundled case library](plugins/software-development-framework/skills/train/references/cases.md) includes 24 core exercises across eight scenarios. These cover dictionary favorites, taskbar pinning, autocomplete, concurrent reservations, report exports, offshore platforms, collection jobs, and history cleanup. Each scenario has requirements, design, and pre-development exercises, each with a variant and an exception. You can practice offline without selecting a project.

```text
/train cases
/train cases wish
/train case wish-01 no-save
/train case wish-01 variant no-save
/train case wish-01 exception no-save
```

During requirements analysis, design, and development, including Quick, the plugin retrieves up to two relevant installed cases. For example, when a user inserts a newline during an automatic text merge, the program must locate the edit correctly. Reproduce the bug and verify that the newline survives and the edit lands in the right place. Cases help spot omissions. Current requirements and project rules take priority.

Ask to review an exercise after answering to see the reasoning behind the reference answer. Browsing and reviewing cases do not automatically create training records. Local learning requires an identified project, permission to use memory, and feedback on a specific decision.

### Create and contribute cases

```text
/train create wish I want to finish a half-written comment after navigating away and returning.
/train cases local
/train upload
/train upload <draft-id> no-save
```

**Wording preferences stay local to each project.** They never appear in the contribution list and cannot be submitted to GitHub via `/train upload`. Use `/experience` to inspect, correct or forget them.

`/train create` saves the case locally and returns an ID. `/train upload` lists drafts or accepts one or more IDs. Preview the selected drafts and confirm before opening a PR against [Mryan2005/Doppo-Ginkaku](https://github.com/Mryan2005/Doppo-Ginkaku). Upload skips project training records, leaves the current project untouched, and never merges automatically. `no-save` previews only. After review, merge, and a plugin update, the case appears in `/train cases`. See [contributing cases](plugins/software-development-framework/skills/train/references/contribute.md).

### Give feedback on decisions

Use [`$train`](plugins/software-development-framework/skills/train/SKILL.md) to teach the plugin what to suggest, when to ask, and what to leave out.

```text
/train wish I want dictionary favorites. Try inferring the details.
Good suggestion about where to find saved words. Ask me before suggesting that cross-device sync be enabled.
/train wish try I want to save example sentences.
```

The first turn invites an attempt, the second gives feedback, and the third tests a new scenario read-only. In ordinary `/wish` sessions, inferred details stay suggestions or open questions. If you already specified local-only storage, the plugin should respect that decision.

An accepted judgment scores +1, a rejected one −1, and an unrated one receives no score. Inspired by [JitRL](https://arxiv.org/html/2601.18510v1), the plugin adjusts action weights using relative rewards from similar situations. Feedback stays separate by project and stage. Model weights remain unchanged. See the [algorithm and feedback format](plugins/software-development-framework/skills/train/references/training.md).

Use `/train design` for design choices and `/train dev` for pre-development checks. `/train wish list` shows feedback. Use `invalidate` to retire a record, `forget` to delete it, and `no-save` to prevent writes.

### Themes and project experience

Try “Use an existing reading app as a reference for the bookshelf and detail pages. Keep our brand colors.” `/wish` records what to reference, and `/design` maps it to the target screens. Only `/dev` searches [UI Notes](https://uinotes.com/pin) or browses screenshots when implementing a requested reference. `/theme` does not trigger a search.

Use [`$theme-design`](plugins/software-development-framework/skills/theme-design/SKILL.md) to describe colors, typography, spacing, and light or dark modes. `/theme` supports `show`, `preview`, `set`, and `reset`. Preview displays a proposal. Setting a theme changes local preferences. `/wish` keeps the visual goals, `/design` documents the [theme configuration](plugins/software-development-framework/skills/software-development-framework/references/design-theme.md) and component mappings and checks contrast, and `/dev` uses the reviewed version.

The plugin uses [JitRL](https://arxiv.org/html/2601.18510v1) ideas to retrieve similar experiences and rank them by relative reward. For each project it tracks feedback on requirements, design, themes, architecture, coding, debugging, testing, performance, and token use. Each stage can retrieve up to three relevant observations. Quick skips these observations by default. Current requirements and project evidence take precedence.

At the end of development, the coordinator indexes reusable, verified findings in the [project knowledge base](plugins/software-development-framework/skills/software-development-framework/references/knowledge.md). Ask “Which function fixed the newline offset last time?” Requirements, design, and development retrieve up to two summaries by tag or path. Look up an ID for evidence. Changes to linked files stop the recommendation until rechecked.

When changing modules, debugging a new failure, adding tests, or optimizing performance, reuse relevant findings first. Pass `--seen ID@revision` to omit summaries already in context. Recheck the source after edits.

Each [experience record](plugins/software-development-framework/skills/software-development-framework/references/design-experience.md) needs a source, applicable scope, and observed outcome. Performance and token records also need comparable before-and-after measurements and a quality check. Use natural language to inspect, correct, retire, or delete records. Expired and disabled records stay out of recommendations. Older records need supporting evidence before use.

Experience and theme preferences live separately in local Codex state. Independent clones and worktrees keep separate histories. Resetting a theme preserves experience. `no-save` skips project history. Independent reviewers, hidden tests, and benchmarks cannot read or write that history. Scores never count toward acceptance or approval.

## Framework Approvals

Run [`/init`](plugins/software-development-framework/skills/init/SKILL.md) in the project that uses the plugin. Choose personal mode, team mode, or skip integration. Try `/init Set up Framework Approvals in team mode`. An approvals-only request adds missing configuration and a workflow adapted to that project's tests. If the test command is unknown, it creates only the configuration. Add `no-save` to preview.

**Doppo-Ginkaku ships templates only.** Installing the plugin, committing code, or merging plugin changes leaves approval enforcement off. Projects that have not opted in keep their existing merge rules.

After enabling the GitHub App, open **Framework Approvals / Merge Gate** under the PR's **Checks**. In personal mode, changes to public interfaces, migrations, permissions, core architecture, or approval rules require the author to confirm the current revision. Team mode defaults to zero, one, or two eligible reviewers depending on risk. Failed or timed-out required checks and missing evidence block approval. Each new commit triggers a fresh assessment.

| Request | Purpose |
| --- | --- |
| `/merge policy` | Read the policy on the target branch. |
| `/merge check` | Check committed changes, risk, architecture, and reuse locally. |
| `/merge review` | Ask the App to review the latest PR revision. |
| `/merge status` | Show checks, approvals, and blockers for that revision. |
| `/merge` | Merge when authorized under the project's rules. If the gate is required, verify the ruleset binding and current checks. |

[Team template](plugins/software-development-framework/skills/software-development-framework/assets/approvals/team.yml) · [Personal template](plugins/software-development-framework/skills/software-development-framework/assets/approvals/personal.yml) · [GitHub App and Actions deployment](tools/framework-approvals/README.md) · [Command reference](plugins/software-development-framework/skills/software-development-framework/references/merge.md)

The plugin supplies commands and local checks. To enforce the gate on GitHub, deploy the App separately, install the test workflow, and require the check from that App. The development agent cannot approve its own work. Committed `/verify` reports are supporting material only.

## Prerequisites for design work

Before writing or reviewing pseudocode, code skeletons, and acceptance cases, you should be comfortable with these concepts.

- **UML use case diagrams.** Identify actors, use cases, and system boundaries. Read and draw associations, `«include»`, and `«extend»` relationships.
- **C control flow.** Follow labels and `goto` through error handling and resource cleanup.
- **Python.** Read and write indentation-based code with functions, conditionals, loops, exceptions, and `with` statements. The pseudocode follows Python conventions.
- **Java class design.** Define classes, interfaces, object responsibilities, state ownership, method signatures, and dependencies.
- **SQL and relational databases.** Understand keys, constraints, transactions, and cascading updates and deletes. Create tables and write queries, inserts, updates, and deletes.
- **Operating system semaphores.** Understand critical sections and mutual exclusion. Use `P/wait` to acquire a permit and `V/signal` to release it, including on exceptions and early exits.

## Documentation

Many linked guides and skill definitions are in Chinese.

| Guide | Contents |
| --- | --- |
| [Wiki home](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki) | Overview and documentation index. |
| [Getting started](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Getting-Started) | Installation and the path from `/wish` through `/design` to `/dev`. |
| [Large projects](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Large-Project-Workflow) | Incremental indexing, reuse, independent acceptance, and quality comparisons using dictionary favorites. |
| [Framework Approvals](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Framework-Approvals) | Reviews, tests, risk, and approval progress in GitHub Checks. |
| [Verification and evaluation](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Verification-and-Evaluation) | Compare vanilla Codex, the pstack adaptation, and the current and previous Framework versions. |
| [Development experience](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Development-Experience) | Reuse nine categories of feedback, trace outcomes, and retire outdated records. |
| [Project maps](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Project-Map) | Three Markdown documents and an offline HTML viewer with 2D, 3D, and dependency views. |
| [Examples](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Examples) | Commands, UI designs with corresponding acceptance cases, and agent rules. |
| [Design language](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Design-Language) | Natural-language pseudocode, Chinese HTML syntax, SQL, semaphores, and tests. |
| [Statement reference](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Statement-Reference) | Syntax, examples, and checks for individual statements, including P/V and SQL operations. |
| [Independent review and agent rules](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Review-and-Agent-Rules) | Pre-save checks, session isolation, and project rule configuration. |

For a local copy matching this checkout, see the [wiki submodule](#wiki-submodule).

### Wiki submodule

[`wiki/`](wiki) is a Git submodule of the [project wiki](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki). The main repository pins a specific wiki commit.

To clone the repository with its documentation, run

```sh
git clone --recurse-submodules https://github.com/Mryan2005/Doppo-Ginkaku.git
```

For an existing clone, run this from the repository root.

```sh
git submodule update --init wiki
```

To advance the pinned documentation, run `git submodule update --remote wiki`, review the changes, and commit the updated `wiki` reference.

## Feedback

Ask Codex to draft a Software Development Framework issue for you to review and edit. The exact Chinese trigger is `报告SoftwareDevelopmentFramework插件问题`. You can also use the [GitHub issue forms](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/issues/new/choose) to report a bug or suggest a feature.

## License

This repository uses the **GNU Affero General Public License v3.0 only** (SPDX `AGPL-3.0-only`). See [LICENSE](LICENSE) for the full terms. The 3D viewer bundles Three.js with its [MIT notice](plugins/software-development-framework/skills/project-map/assets/three.min.js). Use the [build script](tools/project-map/build.sh) to rebuild it.

The license covers the skills and their derivative works under copyright law. Independent projects developed with these skills retain their own licenses.
