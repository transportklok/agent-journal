# Changelog

What each release of agent-journal version 4 brought, newest first.

## 4.69.23

- A transcript the viewer polls is read by one poll at a time, in reads of at most 4 MB from where the last ended, and holds its newest 1000 turns. Before, each poll dropped the stored read before parsing, so polls that overlapped each parsed the whole transcript from its start, and every turn was kept.

## 4.69.22

- A plan's card counts its done tasks from the server's `done_count`, which the plans list and a plan read by number both carry. Before, the count came from the tasks the viewer held, open ones and the newest page alone, so a plan whose finished tasks were older read 0 of its tasks done on the Plans page.

## 4.69.21

- The setting `workers.kept_paths` names folders git ignores that a worker hands in, such as `.workspaces/review/`: they are copied from its worktree into the checkout when its work is merged and again before its worktree is removed. Before, a retired worker's worktree was removed with them, since git status never lists ignored files, and a review page made by a worker was lost an hour after its hand-in.

## 4.69.20

- `journal carry settle <commit> --reason "<why>"` records a carry-only commit as superseded, its reason kept as a git note under refs/notes/journal/settled. A settled commit never keeps the carry ref from origin: the ref moves to origin's tip without it instead of taking origin in over it. Before, a carry commit whose task origin never named clashed with every worker's merge until it was removed by hand.

## 4.69.19

- A secret's field names are never masked. Before, another secret whose value was the same word rewrote the field name on save, so `journal secret run <n> --stdin '{password}'` failed with 'has no field password'; the rewritten names are restored from their variables.
- A stored hidden value that is a common word or shorter than eight characters is shown once as a warning card, naming its variable, so it can be replaced.

## 4.69.18

- The two settings that remind of blocks with no wait have labels of their own: after completed tasks, and after minutes.
- The refusal of task pause reads 'tasks are blocked, never paused', and the refusal for a new team server names the setup URL in its log again.

## 4.69.17

- A command run in the foreground whose card had shown in the chat turns that card to how it ended. Before, the card kept its spinner after the run finished, since ending a foreground run unwatches it and the card listener then passed it by.

## 4.69.16

- A subagent may read the chat thread with journal message list and journal message recent, so a reviewer can check the work against what was agreed in the chat. journal message read stays refused, since it marks the user's messages read.

## 4.69.15

- A task is no longer paused: blocked is the one state for waiting. A started task can be blocked, with a reason and optionally --on task:N or --until a check, and taking it up again unblocks it. journal task pause is refused and points to journal task block.
- Every paused task becomes blocked, keeping its reason and its waits, and the pause columns are dropped.
- Starting a task while another is in hand blocks the one in hand until the new one closes, then takes it up again.
- A blocked task with nothing to end it is named to the agent every 5 completed tasks or every 30 minutes, whichever comes first, even when idle, asking whether it can be unblocked or else to make it wait on a task or a check. Both numbers are settings.
- The viewer drops the paused state: its filter, badge and group.

## 4.69.14

- A plan handed whole to a worker shows its proved tasks on the plan card as To check, as journal plan show does. Before, the card counted only the task the worker held at that moment, so it read 0 tasks done with nothing to check.
- A worker may run a journal alias, such as journal sins, like any other journal command. Before, an alias was refused as a program the worker may not run.

## 4.69.13

- Workers may run any program by default, including one the journal does not know, such as the code-commandments judge or a binary the worker just built. Before, an unknown program was always refused, whatever the setting said. A user who leaves "unknown" out of Commands workers may run still refuses them.

## 4.69.12

- A task whose every point its worker has proved counts in the plan before it is checked and merged: journal plan show marks it proved, finished by its worker and waiting for your check, and the plan card shows how many wait for your check beside the tasks done, with their part of the bar.

## 4.69.11

- A plan handed whole to a worker that is then released comes back paused to the agent, instead of staying marked as with a worker.

## 4.69.10

- Workers may run every kind of command by default: reading, searching, editing, packages, the network, checks, programs, test runs and builds. A setting that was changed by hand is kept.

## 4.69.9

- On upgrade, a document's or report's card left docked but long scrolled out of the chat is taken down, so the docked list shows what was shown before 4.69.8 (migration 84).

## 4.69.8

- A docked document shows above the chat however old its card is: the list of docked cards now holds every docked card, not only those of running commands.

## 4.69.7

- A row docked again after its card was taken down shows again; docking clears the old time it was taken down.

## 4.69.6

- A collection can be deleted with journal collection delete; the rows in it stay.

## 4.69.5

- A supervisor stopped without closing its connection is named once in the chat, since your messages then reach the agent only at its next step.
- An answer to a question the agent asked is told to it even when the agent worked past its wait first, so a stopped agent is woken by it.
- The viewer refuses an answer it cannot read as JSON, so a list it polls keeps its last rows instead of breaking the page.

## 4.69.4

- A plan's card counts its tasks without the cancelled ones, so a plan with a cancelled phase can show as done.

## 4.69.3

- The Team page's connect form sends what you type: its text boxes carried nothing back to the form, so every connect was refused as empty.

## 4.69.2

- A new team server is claimed only with its setup code: the server makes it at its first start, the install prints it once with the line that claims it, `journal team connect "<url>/setup?code=<code>"`, and `python -m sync_server setup-code` reads it again on the server's own machine while it has no admin.
- The Developer features switch turns off again: a setting stored twice, as this switch was after its rename, keeps only its last change. The agent bar's hook and request timings show only while performance monitoring is on.

## 4.69.1

- A background command whose shell is killed from outside no longer stays running for ever: its heartbeat asks the shell process itself whether it still runs, never its process number, which a killed shell can still answer to. So it no longer counts as running and holds up an update's restart.

## 4.69.0

- A worker clocks out once, when its whole queue is done: proving the last point of a task hands it the next, and its tests run and its report reaches you only at the end. The report choice and `--report` are gone.
- A worker's shell runs only reads, searches, file edits and journal commands. A test or a build it runs itself is refused with the line to queue it: `journal tests turn` for single named tests, `journal build` for the project's build, run for it one at a time. A subagent only reads. Which kinds of command workers may run is set from the workers dropdown's new settings view; the How workers test setting is gone.
- A worker whose work waits for its check and merge takes no new task.
- A subagent is shown by the name its dispatch gives it, with its current job beside it.
- `journal output stop <n>` ends a running output whose command hangs or whose process is gone, and any wait on it.
- Several teams per project: the Team page lists each connected team, and library commands take `--team`.
- The skills are reorganised around a short journal map.
- The Plans window shows open plans only, each plan being worked on as a card with its state, phase, workers and progress.
- Under tests at each phase end, a finished task waits in testing while the next starts.
- A run of chosen tests is split across the shards like the whole suite, so it is no longer slower than the suite.
- The avatars' ears are detached at load, Homie's headphones travel with the headset, and the phone call is redone standing and seated.
- Fixes: a worker before clock-in may run a journal command after a change of folder; a test run whose stored output was cleared out no longer blocks a clock-out; a journal reaches a team server before it joins one; the developer switch is named Developer features.

## 4.68.6

- Each hook waits its own time for the journal's answer instead of two seconds for all: a tool 5 seconds, your prompt 8, a stop 10, a session start 15, so a busy machine no longer lets hooks go through unchecked.
- A worktree worker's repositories are stored before its run starts, so it can always clock out with its inner repositories.
- The Home page has a Plans window, and the plan bars moved into it from the top bar.
- A message can carry buttons that open an address or post a form.
- Triggers can fire on a schedule: once, every so many minutes or on a cron line.
- The developer settings are grouped under one switch, each group with its own.
- Panning a flowchart never selects text, and a blocked task opens what its reason names.

## 4.68.5

- In auto mode the agent may stop with tasks open only by waiting or by saying it is stuck, and a stuck agent now stops with its tasks left open. A stop held only for the closing words after a reply no longer counts towards the five in a row that stop a looping agent.
- A task set aside with edits no test run has checked asks whether it only waits for its tests, and how to move it to testing.
- A web address in a chat bubble is a link that opens it.
- The chat keeps following the newest bubble unless you scroll up yourself; typing, clicking or scrolling inside a code block no longer stops it.
- A question the agent asks can name its recommended choice, which comes first and is marked as the agent's recommendation.
- `journal plan add --phase` files a task under its phase at once, and the plan building steps use it.
- While the agent writes a plan itself, the plan building cannot be paused to edit files; `journal sequence delegate` hands the writing to subagents and lets edits through meanwhile.
- In the task list, an open task of a plan shows under Planned, never under Open, whether or not the plan is started.
- The viewer tests and the whole suite show their progress on their cards.

## 4.68.4

- When every reviewer of a plan is back, the agent is told to put their findings in and then mark the plan ready with what the round changed; the plan no longer sits in review because nothing named that step.
- "Ask for a critique" is a button of its own on the plan card again, beside Approve; the Approve menu keeps only the ways to approve.
- A task waiting in testing no longer breaks the task list: it offers Finish.
- A plan paused because another plan was started is never asked about returning to, so two paused plans no longer ask in turn without end.

## 4.68.3

- The journal's hooks for Claude Code are written into this machine's own settings, .claude/settings.local.json, which the setup keeps out of git, and taken out of the shared .claude/settings.json. A settings file one machine committed named its own paths, so on every other machine the hooks did nothing and the journal never heard the agent: it could not wake a stopped agent with a message.
- Every start brings the templates and sequences the journal ships to exactly the current set: one it ships no more is taken away, an older copy of a shipped one you never changed is taken away, and the current ones are written fresh. Your own are never touched.
- The launch menu asks whether to set the project's other hooks aside every time, also when you carry on an earlier conversation.

## 4.68.2

- "Update, then start" in the launch menu asks once: the launcher waits until the running journal has installed the new version, saying it installs, before it starts again on it. It started again at once on the old code and offered the same update a second time.

## 4.68.1

- A launcher, a journal command, a shell line or a hook that finds another project's journal on its port no longer uses it: every request names its project, a journal refuses one that names another, and the launcher and the command treat that journal as none, so a launch never resumes another project's session.
- The Attachments list on the Documents page shows every file attached to a message again; it only looked at the newest hundred messages.
- An update waiting for running commands names them on the update cover, and the chat no longer logs errors while the cover is up.
- The Slow requests section of the Developer tab has its own switch, off by default.
- The sidebar's Plans item counts the open plans.
- A stop with a started plan and a task in hand is held as it should be; it was let through.
- A memory's weight may rise at a context mark, never fall, and the fade mark counts the memories it removed, one line each.
- The paused task line during a wait comes once per task in hand instead of at every wait.
- A mode change says the new mode and the command that shows what it asks.
- A plugin's answer is read even when the journal holds more than a thousand open files.
- A Codex worker's job is the first message of its chat, and a third await sent back is accepted with its reason.

## 4.68.0

- The journal decides which of its work must come before a hook or a command answers: only what refuses, speaks or writes a row the agent's next step reads runs first; the rest, its measurements, logs and most marks, runs just after the answer, so hooks answer sooner.
- Every line the journal says to the agent is an instruction or a remark. A remark asks for nothing now, such as the etiquette lines, and rides on the agent's next hook that can carry a line, a stop, a prompt or a session start included, so none is lost when a turn ends first. Closing words written after a reply sent by command are named back to the agent at the stop.
- A search shows in the chat as one mark naming its words and how many results it found; opened, each result is a line that opens its row, at most ten, the last opening the search page with them all.
- A weighed memory's mark reads "weight set to", and the memory panel shows the weight as a number alone.
- Each hook can show its duration in the terminal (faults.terminal_hook_times), for Claude and Codex.
- A docked run awaited by the agent stays docked while it runs; the docked cards the viewer reads are only those of running commands.
- Codex sessions drive the context marks from their own status, show their own status after a takeover, and run their shell lines through the journal's runner.
- A plugin update installs only when Install is pressed in its dialog.
- The suite prints its twenty slowest tests at its end.
- The chat keeps following the newest bubble while you sit at the bottom: only your own scroll up, by wheel, touch, scrollbar or a scroll key, or a jump you ask for, lets go of the bottom; a row or a dock shrinking under you no longer does.
- Two commands started at the same moment no longer leave one of them shown as running with nothing behind it, which could hold a restart.
- The Developer tab lists the records each request read only while load counting is on.
- Faster lookups for the docked cards, the hook path's entries and every scoped read, from three new indexes.
- A team refusal reaches the join, sign-in and member checks as itself, and the next task is started and the plan moved on before a closing command answers.

## 4.67.6

- An environment has one agent, whichever provider starts its session: a new Claude or Codex session takes over the environment's agent, with its stack and its task in hand, instead of making a second agent beside it. The earlier session takes the agent back when it is continued.
- The launcher warns when the environment you pick already has an agent, and offers to continue anyway or pick another environment; a launch stops the earlier launch of the same environment it replaces.
- A mode button's tooltip closes when the button is pressed, so it no longer covers the confirmation.

## 4.67.5

- After reading a message the agent is told to reply with `journal message send --reply-to N` and then go on. Told to reply with a tag, an agent wrote its reply as closing text, which ended its turn before the work it had promised. The skill no longer teaches the tags.

## 4.67.4

- A task started outside a plan is worked on top of the plan: once it ends, the plan carries on where it was.
- A plan you pause stays paused: with auto mode on, finishing another task no longer starts a task of the paused plan and so restarts it.

## 4.67.3

- A task started outside a plan stays the work in hand when the plan is paused or cancelled: the agent is told to carry on at a stop instead of being left idle with nothing telling it to start.
- A line entry written without a tool use count no longer fails the clock's tick.

## 4.67.2

- Every journal leaves the team servers it joined at its next start, keeping every local row, and starts no sync service: the team servers are no longer used.
- One install runs in a project at a time: when several journals of one project ask for the same update, the first takes it and the others leave it to that one, so no server keeps running the old code on a database the new code has migrated.

## 4.67.1

- A line too long for its budget is cut in its middle, so the instruction at its end stays, and a cut line repeats on its normal schedule instead of at every tool use; command values in lines are capped so they cannot crowd the instruction out.
- An await sent back to other work twice is accepted the third time with its reason, said back to the agent; a third look in a row at one running output is sent to await.

## 4.67.0

- A journal far behind now updates through proven steps: the newest release's install script walks the releases the update matrix proved, one after another, each installed by its own install script so its own migrations run, and stops at the last good one if a step fails. Older journals benefit too, since their updater already starts the newest release's install script. One update card follows the whole path; `journal update retry` and `journal update close` answer a failed step.
- The update matrix tests each release only from the releases of the five minor versions before it (Settings, Updates: Minor versions one update may cross), and each release publishes update_steps.json beside install.sh, naming it as a step or as no step.
- Every line the journal sends the agent was rewritten short: 210 of 283 changed, all but the few that carry the user's own words at most 120 characters, and a report lists each before and after. A line is cut to its longest when sent, a value from outside is capped in its template, a tool use's answer takes at most three lines and queues the rest for the next one, and a test fails any line over the budget of how often it is sent, measured by the simulator's long runs (frequent 80, normal 120, rare declared with a reason). Inline refusals are 120 at most too.
- A watched run speaks only its progress, output N: 19/210, again only after a tenth more, and its end is only output N: completed or failed.
- The agent's status bar has a dropdown of the latest lines the journal sent it.
- Starting a task pauses the task in hand and says so, instead of refusing.
- Subagents write documents, reports and plans themselves with the journal commands (a document takes --body now), and the mark of what a subagent made names it in the chat of the agent that sent it.
- A paused task whose wait has not come never holds a stop; a merge leaves a worker on the task it went on to.
- A memory taken out says only taken out, or which task or plan ended.
- An agent carrying on after a compaction reads busy, not idle, and a plugin's health check counts no miss while the machine is busy or a test suite runs.
- Cards and marks in the chat say what happens, never ids, hashes, commands or internals; the update card says Updating the journal to the latest version.
- A builder's plan whose work went to workers is delegated and paused again when its last worker task closes; a stopped worker's checked work can be merged, and a sent-back task stays with its worker.
- A worker's clock-out runs the tests of the area it touched; a test run whose code changed under it is marked invalid; the suite runs fast under load.
- Flowcharts lay out without overlap and zoom, pan and fit; a message that says flowchart calls for the flowcharts skill.
- A chained run's card is titled by its long-running part, and different runs sharing one title are asked for their own; a run at 100% that keeps running is named.
- A setting that only works behind a switch is hidden while the switch is off; tables holding row names keep their shape; lines under a message grow in.
- The avatar stands on the chat that is shown and rides a docked bar up instead of bouncing.

## 4.66.2

- The overview after a compaction no longer fails on a memory that names a message, document, report, question or rule: only tasks, plans and workers are asked whether they closed.
- Lines typed to the agent come through again after a compaction whose start failed: the terminal is switched back on the moment the compaction state leaves the stack, so a later fault in the same answer cannot leave it off.
- A plugin may declare a health block: each of its services gets a short socket of its own, is asked every minute and must answer within 200 ms; a miss starts its services again, five in a row mark the plugin broken with a red bar at the top of the viewer, and `journal plugin health` checks at once. Plugin services start fresh whenever the journal starts.
- A memory can end by itself with `--valid-until`, when the task or plan it names closes or a moment passes.
- Fields, columns and API keys named kind are type names now (entry_type, link_type and the rest); a database and a team journal on the old names are migrated.
- Every journal command a line names is written whole, as the console parses it; a check updates its row once per run; a hidden tab stops polling and a returning tab jumps to the newest; the agent grid counts each worker's queue, finished tasks and pace; a check's card reads its title, a colon and how it went; the memories mark opens into two folded groups, still shown and removed; a stopped check run shows the stop mark, never the tick; a paused plan whose remaining tasks are all blocked is blocked too, and opens again when one opens.
- The suite's count no longer drops when a test prints a line in the middle of a shard's line of dots.

## 4.66.1

- A viewer tab whose remembered environment is gone, or that remembers none, opens on the environment whose agent was active last, or the first, and no longer stays stuck asking for rows of an environment that does not exist.
- A worker sent a job with no task is refused, naming --task; a watched test run with no total is told once to give one; the update matrix runs in five processes at a release tag and remembers the release pairs that passed.
- Merged worker work: the undock line inside the docked card, the avatar on returning Home, run titles with flags or paths, task creation and edit marks, the flowchart, worker cell facts, why a worker stopped, and the memory inspector's times.

## 4.66.0

- After a compaction a memory that names a task or plan now closed, a worker stopped or released, or a row not found says so, so the agent checks it before trusting it; the overview and the start block show it from one place.
- After a compaction one line names every skill still to read and the overview, and nothing goes through until both are done; the start after a compaction reaches the agent once.
- The memories mark of a compaction keeps its round and opens to it: the memories still shown with their weights, those faded out, and those removed since the last round.
- Reading a message brings its reply line once, from the read itself; a hook answer says each line once; a stopped agent's lines wait five seconds from the first and are typed as one message.
- A run's end, a silent worker, a reader report raised or refuted, a run that prints nothing, a message naming rows wrongly and a viewer error are each told once, from their own event.
- A main agent's test run shows as a card with its reader, a quick one too, and a run no reader reads gets the starting test-run reader.
- A plan that tests at its phase ends holds every command classified as a test run in the middle of a phase, not only the listed ones.
- Folded marks read "Tasks: 3 updates"; the paused list names task numbers with the command that reads each; a task created with --from after a reply is linked to the message it names.
- The verifier button leaves the status bar; verifiers still check dismissed reader reports.
- Coming back to Home plays the avatar's entry again.

## 4.65.2

- A chat whose newest page folds into a bubble too short to scroll, such as one group of many check marks, loads its older messages the moment it is ready, at most five pages.
- Lines a journal recorded before lines kept their values no longer raise a fault at every tool use.

## 4.65.1

- An update is installed by the new release itself: the running journal only downloads that release's install script, the one the README gives, and starts it as a process of its own that outlives the old journal; the script swaps the release in and restarts the journal on it, so no step of an update runs the old code.
- While the agent waits on a worker and no task is open, the journal names a task the agent paused, with its resume line.
- The suite says what it still waits on once every test has finished.
- More fields named kind take plain names: a command's classification type, an option's, an actor's, a hook's, an operation's, a column's and a response's content type.

## 4.65.0

- Commands the journal understands: a command table ships with the journal and classifies every shell command once, by its program, subcommands, options, wrappers, redirects and inner commands, and every recorded call carries its classification; the old wrapper lists, redirect patterns and activity verbs are gone, and a project may add a table of its own.
- The reader suggester: a run moved to the background starts from the reader of its kind (a test run, a build, an install or a long process), filled from its own output, or joins a project reader that already reads it well; the six reader lines are one, said at a run's real end, capped per session; a new reader is checked against the runs it was written for. Every reader a project wrote is removed once, at the first boot of this release, so readers start fresh.
- The splitter splits every line of a 320,000-command corpus right, Codex's commands included, frozen against a generated fixture that holds no private value.
- Memories are each agent's own: a worker's and a subagent's memories are theirs alone, shown when a worker is reused, faded by its own compactions.
- Workers take a queue of tasks by default and report once; a worker whose journal stops answering is held and then ended; a worker's processes stay within a memory budget.
- The chat: a running process is stopped from its mark or dock; docked groups clear finished runs and undock when done; marks of one family fold into a group; a refused command shows as refused in the terminal; the user closes a question without a reason; a memory opens an inspector.
- Settings are project-wide, a Services tab lists every process the supervisor runs, and one Developer switch, off by default, turns off every developer feature.
- A stored agent row written by an older journal reads at boot, its load's old key names mapped to the new ones.
- Fixes: the time source reads to the microsecond in one place; the supervisor raises the open file limit a terminal starts it with; a stop of an output whose files are gone and a weigh without a weight are refused, not crashed.

## 4.64.0

- Facts are memories: a memory has a weight from 1 to 10 that every compaction lowers by one, and at nought it is no longer shown. `journal memory add`, `weigh`, `list`, `remove` and `skip`; every fact became a memory of weight 5 and the facts table is gone, its cards opening the memories made of them.
- The context marks are 50, 80 and 90 percent and fire again in every window. At a mark the agent weighs its memories in the state WeighingMemories: writes and stops wait until it weighs, adds or removes one, or skips.
- After a compaction the overview opens with the memories by weight, a fixed part that the look commands cannot remove.
- The viewer lists memories with their weights; the user adds, weighs and removes one; each change is a card in the chat.
- A reminder may repeat with `--every-minutes` or `--every-tool-uses` while it holds.
- A line an alias runs, typed by hand, refuses the tool use with the alias; so does an alias run a more specific alias covers. A reader of the project never reads a plugin's alias, and one that does is deleted when the alias runs.
- A work mode's state brings conduct of its own to every state above it, and the read side asks the state what it waits on, its task, its question and its reason.

- Each state names the task assigner the journal asks for the agent's next task, and only the assigners pick a task or read auto mode: at a stop or when its task closes, the builder is started on its own paused task, then its plan's next task or an approved plan, then the first open task by priority; an await keeps the assigner beneath it.
- The orchestrator is never started on a task: it asks for the next ones with `journal task next --quantity <n>`, which names them in round robin over the running plans, the same names until each is delegated or started.
- A stop no longer names open tasks or an approved plan, since the next task is already started; the builder's stop names paused tasks and broken waits, and a blocked task is neither started nor named at it; the orchestrator's stop asks about the blocked tasks it can move, then names the tasks to dispatch.
- A commit that closes a task names the task started next for its agent.
- A custom code-commandments rule flags a read of auto mode or a pick of the next task outside the assigners.

## 4.63.4

- A plugin may name skills it publishes that the agent must read, with `require_skills` in its answer: the journal holds the agent's tools until it reads each, a skill already read or already owed changes nothing, an id the plugin does not publish is written once as a plugin warning, and a skill gone with its plugin is no longer owed.
- A run's end, a watched run and a dismissal judge a reader on the parts of a chain it reads, so a merge reader is never reported for a push gate's progress.
- The plan card stays open while the pointer is on it, with no console error.
- The plan card above the chat has a close button: the plan stays in the plans list, approvable from its page, and the card shows the next plan waiting, one at a time; `journal plan card <n>` brings a closed plan back.
- With the plans folded, the counts of the other plans sit at the right end of the strip, not on a line below it.

## 4.63.3

- A chain is known by the command doing its work: a branch switch in front of it counts as setup, like cd, so a release chain is read as its merge and push, never as a git checkout that owes a reader.
- A reader being added is tried on the output of the parts it reads, not on every part of a chain.
- The reader a moved command owes is named by the command doing the work of its line, its lines read as one chain.

## 4.63.2

- A one-word command Claude Code evals unquoted, such as `./scripts/test.sh`, goes through the journal's runner, so it becomes an output with its card when it runs long; before, it ran in the shell unseen.
- A shell call Claude Code would run in its own background runs in the foreground through the journal instead, which moves it to the background with its output number and card.
- A reader whose pattern selects every line is refused, and a test run's reader is refused unless it selects the runner's summary and failures and shows progress.
- A reader is tried only on runs that ended, never on the start of one still going, such as its image build.
- Figures that pass their total or each name a total of their own, such as card numbers in product names, are no count of a total: no report asks for progress from them, and a `--progress` that reads them is refused.
- A test run watched through a reader that misses its progress, failures or summary still owes a reader.
- While a watched run goes on, its reader is judged again on what the run prints: a card of nearly every line, a reader that fitted the start of the run and selects nothing now, and a count the reader does not show each raise a report, and a dismissal the run disproves is opened again.
- A second dismissal of the same finding for the same command waits until the first is judged sound.
- A verifier's verdict is kept and its reply reaches it: its process is no longer stopped under the reply, so it no longer retries and reports its verdict as refused. A verifier takes its next judgement once its process has ended, and a waiting judgement whose report was judged meanwhile is dropped.
- With auto mode off a stop is handed no task.
- The plan card's name opens the list of the plans waiting for approval, outside the card.
- A new file a shell line wrote counts its lines in the folder the command ran in, no longer 0.
- `$?` in a part of a chained line is the status of the part before it, as in the shell, and a plain `wait` no longer waits on the runner's own watcher.

## 4.63.1

- A paused agent may still run every journal command, its words reach the chat, and no demand is put over the pause, so the resume always reaches it; only the work itself waits.
- A message the agent answered with a face no longer waits in the message load.
- The status bar shows two values, the fitness and one load, the work and the messages added; its tooltip names each part.
- The fitness switch shows off unless it was turned on, at the top of the fitness dropdown.
- A chat mark keeps its width while it opens and closes, its title on one line, and shows its contents only once it has its size.
- A plugin's last fault is shown with its time, and one kept without a time is no longer shown as if current.
- The half-hour idle line is sent only when there is a task to go on with.
- A message names its chat by a thread field of its own, so the agents' roles name agents only.
- An answer that spends 300 points or more is written with what it read to runtime/costly-answers.log.
- A running command writes a heartbeat every ten seconds while its shell lives, so a command that computes for an hour without printing still counts as running, and one whose process vanished is ended 30 seconds after its last beat and never holds a restart.
- A subagent resumed by a message to review a plan counts as the plan's reviewer until it ends, so the plan is not held for its readying while it reads.
- A journal that stored agent loads with the minutes the fitness once counted reads them again after an upgrade.
- Starting a task of an approved plan that is paused or not started yet starts its plan with it, so the plan is followed; a task of an unapproved plan is still refused.
- A commit in the environment's own worktree closes the tasks its trailer names at the commit, and the merge that lands it closes nothing again.
- The last open task of a plan's phase may run the tests its brief asks for, in a plan that tests at each phase end.
- A worker that ended without clocking out leaves journal worker open once it is completed.
- A worker's clock-out names files its repositories could not commit apart from folders outside its task's repositories.
- The status bar shows the load's value alone; the word Load stays in its tooltip.
- The project's tests are judged by test commandments of their own as part of journal suite: a test that writes a setting's row instead of running settings set fails the run.
- Blocking a task that waits in a worker's queue takes it out of the queue by itself, so it is offered again once it opens; pausing a worker's task in hand is refused unless you add --force, which takes it off the worker, tells the worker to go on with its queue and leaves its commits on its branch.

## 4.63.0

- The hooks and shell commands that went around a journal that did not answer are named once in the chat, in one red mark that counts each kind and lists each with its time and command, at the journal's next answer; what it named is cleared from runtime/bypass.log.
- Colleagues' environments are no longer shown unless their chat is shared.
- Every helper rests on an empty state until the journal gives it its job, and one file per helper decides what reaches it: a worker, a reviewer, a verifier and a Claude Code subagent each hear only the features, listeners and command verbs their file names, and a plugin reaches a helper only when its manifest names that helper's role (workers, reviewers, verifiers, subagents).
- The fitness warnings switch ships off: the measures are kept and shown, and nothing of them reaches the agent until you switch it on.
- The builder, the orchestrator and solo each have their own measures and one line for each, naming one action: the builder writes the task itself, takes in the oldest worker or merges one before handing out more; the orchestrator clears the oldest worker, checks one that waited, hands out the next task or queues a worker more; every mode is measured on how long your oldest message waits. The old lines are gone: the fitness low and fall lines, the handover budget and alignment lines, the open-tasks, free-place, load and check reminders, and the quick-report and tiny-job point drops.
- The fitness score is worked out from the measures of your work mode, each kept on the agent with its value and whether it is failing, once the mode has been measured for 30 minutes (Minutes measured before a score). The fitness chart marks where the new scoring begins.
- The builder and the orchestrator each have a pressure band on the worker queue, low, normal or high, that changes only past a margin and stays at least ten minutes, and leaves high once no worker item has waited five minutes; solo has none. Its levels are settings.
- The load is measured as two queues: the workers' items and your messages. Worker places open and close on the worker queue alone, so a flood of messages no longer opens places; an idle place is no longer an item of the queue.
- A Claude Code subagent has its own row in the journal: the hook script now also sends a subagent's PostToolUse, so its tool uses are answered and recorded as its own, never the main agent's. The hook script ships with this release, so projects pick it up with the upgrade.

## 4.60.0

- A reader's progress pattern that matches a line with no number no longer crashes the journal server at startup: such a line is simply no progress.
- The line the journal prints in place of a command it holds is never recorded as a run, judged, or answered with a reader report, so an agent is no longer asked for readers on the journal's own words in a loop; a reader of a journal command's output is refused, and any kept one is removed at the next start.
- When Claude Code stops on "Context limit reached", the journal types /compact into its terminal once by itself, counting the notice only on the screen's last lines while the agent is not working.
- Claude Code's Switch model? menu is confirmed in a narrow terminal too, known by its Yes, switch to option.
- A report's, a document's and a plan's page shows how many comments are under it from the start, and reads the comments themselves only when the comment sidebar opens, every one of them however old.
- A running check can be force stopped with `journal check stop` or the Stop button in the viewer.
- The avatar's body is drawn as before the smoothing, so its clothing keeps its colours, with only its screen supersampled and crisp; its rope swing goes toward the camera and away.

## 4.59.1

- A plugin the journal switched off for a fault is named to the agent once, and again only when its fault changes, it is switched on or upgraded, or a day has passed, never at every turn.

## 4.59.0

- **Worktree launches as dependable as version 3.** `journal claude --worktree <name>` works in `.claude/worktrees/<name>` on the branch `worktree-<name>`; a bare `--worktree` makes up a two-word name that no folder, branch, kept tip or environment of the team holds yet.
- Nothing removes a launch worktree but you: deleting its environment, a worker's clean-up, a boot or a session's end leave it, its work and its branch alone. `journal worktree remove <name>`, or Remove worktree in Settings, Environments, removes one, refused while a session works in it or it holds uncommitted work; its branch and last commit stay, and a launch of its name makes it again from there.
- `journal worktree list` and Settings, Environments name the worktrees whose environment is gone.
- Two launches share one journal: the second takes over the moment the first ends, hooks from each worktree land in its own environment, and a launch from inside a worktree uses the main checkout's journal.
- A launch beside a live session of the same name takes name-2; a crashed session holds nothing. A relaunch reopens the same folder and branch, a lost folder made again from its last real commit, however the environment is launched.
- A worktree's hooks are read through one link to a file the main checkout's journal writes, so its git status stays clean; Claude Code and Codex start in it without a new trust question.
- A launch worktree works in a folder of several git repositories too, holding a worktree of each on its branch. Every worktree failure at a launch is one plain line naming its cause and what to do.
- The upgrade moves an old `main` worktree to a made-up name of its own, so main always works in the project's own checkout, takes the journal's hooks out of worktree settings, clears skip-worktree marks, and names any folders an older version moved aside, never deleting them.

## 4.35.0

- In Settings, Team, a person changes their team password, and an admin resets a member's from the people list, getting a new one to pass on.
- An invitation is taken up only with the email it was made for; the join fills in git's email.

## 4.34.0

- The shared journal opens from your own journal: Settings, Team has an Open the shared journal button that asks the team server for a one-time link and opens it signed in, with no password typed in the browser. The team image's proxy forbids every browser request that has no session.
- The top bar shows a Team button with a dot for how the sync stands, opening the Team tab; the sync line by the pause button is gone.

## 4.33.0

- No two running environments work on one branch: an environment is not started on the branch another running environment works on, and a git checkout or switch onto such a branch is refused, naming the environment running there.
- A member's journal that its team is already ahead of installs the team's version without first trying to send its changes, which the team would refuse, and sends them once it runs that version.

## 4.32.1

- After an update, a joined journal pulls what is new before it uploads its migrated copy, and a refusal from the team server is retried in the background instead of crashing the journal at every start.
- A journal taking the team's full copy does it in one transaction, so nothing reading it meanwhile finds rows missing.
- The team image's proxy turns away a team server path that comes without the journal's protocol header.

## 4.32.0

- The worker and subagent inspector, as designed: a worker's points each with its proof and whether it is checked or sent back, its own to-do list, its state, brief, report and moves, and a transcript that says what each step did.
- The figure pushes each finished code parcel onto a pile at the right of the floor; a commit sends a UFO whose beam lifts the whole pile, while the figure shades its eyes, steps back and watches it go. Standing on a docked card with a progress bar, it watches the bar fill.
- A worker's merge that clashes only in folders built from the sources (Settings: Folders built from the sources) takes the project's side and builds them again, instead of stopping.
- A reaction's emoji is called emoji throughout.

## 4.31.5

- The chat orders messages by when they were written, so a teammate's or the hosted page's message lands at the bottom instead of far up the history, and the hosted page no longer shows its own message as waiting.
- A join keeps the Team chat a journal already holds instead of making a second one, and a journal holding two keeps the first, owned by no one.

## 4.31.4

- A check's runs stay on the machine that ran them and a team's hosted journal runs no checks, so two journals no longer overwrite each other's check results every minute and the chat is no longer flooded with marks about it; a change that carries nothing but its stamps is no longer sent.

## 4.31.3

- A hosted journal's sign-in page answers with its own form again, instead of the viewer's page, which sent the browser round in a loop back to the sign-in.

## 4.31.2

- A journal behind its team updates from an Update button on Settings, Team, instead of a command to copy, and the status bar says plainly that it is not syncing and its changes wait until it is updated.

## 4.31.1

- A machine's own settings, and a person's, never travel through the team: the first upload leaves them out, and a journal that downloads the team's copy keeps its own. A team's hosted journal no longer takes a member's update settings at its join.

## 4.31.0

- A plan can follow a testing template: Never run tests, Tests at each phase end, Scoped tests after each task, or Test throughout. The agent is told it in one line when the plan starts and after each of its tasks. The plan page's Testing button picks it, journal plan testing <n> "<title>" sets it, and Settings names the one new plans start with.
- A journal that joins a team lets go of the row numbers it held from an earlier team, so its new rows are never numbered from an old team's blocks.

## 4.30.1

- The team image's proxy passes a new team server's first connection through to the team server, and a refusal that is not the team server's own is shown as the text it came with.

## 4.30.0

- One team URL joins. A new team server's URL makes the first journal to connect its admin, with no setup step and no code; after that an admin hands out an invitation URL from Settings, Team (or journal team invite), which carries the code and the certificate. The join asks only for the URL, your email, filled in from git, and a password, which a Generate button can make.
- The team server refuses a weak password: at least 12 characters mixing three of lower case, upper case, digits and symbols, or 20 characters or more, never holding your email's name.
- The figure hammers the code parcel for ten seconds on the compose box; the parcel pops in, and once the work is committed a UFO beams it up. The waiting figure keeps both arms down.
- The Waiting badge on the compose box is gone; the waiting line above it opens the waiting list.

## 4.29.5

- Joining a team that already holds a journal is refused when this journal has tasks or messages of its own, since the join would put the team's journal in its place; journal team join --replace-mine takes the team's on purpose, this one kept in a backup.
- A command cut off by a journal restart, in the foreground as well as in the background, is marked ended when the journal starts again, so no later restart or update waits on it.

## 4.29.4

- A row's number in parentheses after its word, as in "the joining task (1463)", is a link to the row in the chat, as "task 1463" is.

## 4.29.3

- A journal that comes back on the version it updated to takes the update's mark off even under the same process number, as a hosted journal in a container does, so its next update is never refused as one under way.

## 4.29.2

- A team's hosted journal restarts on the new version after it updates itself, instead of waiting on a restart that never came.

## 4.29.1

- A journal that has left its team, or was never in one, runs every worker it holds again; a worker started while it was joined is no longer refused as another machine's.

## 4.29.0

- The journal checks for a new release as often as you set it to, on the Settings page beside the auto-update switch, every 60 minutes by default.
- A team's hosted journal installs each new release on its own and moves the team to it, checking every minute; every member's status bar then asks to install it.

## 4.28.1

- A hosted journal's sign-in page loads its scripts and styles before anyone signs in, so its browser console is clean.

## 4.28.0

- Joining a team never renames an environment on your machine. Each environment has a random key, made with it and never changed, and that key is how your machine and the team server match it. Its name stays your own; the team knows it under your name before it, as jesse-main. A colleague's environment arrives under that team name.
- A journal that runs out of row numbers from the team server asks it for more there and then, and if the server cannot be reached it no longer holds every tool call.

## 4.27.1

- Merging a worker's work finishes its task before letting the worker go, so the task is never told as open again on the way to done.

## 4.27.0

- A journal can be shared with a team. A team server, one Docker image with HTTPS, keeps the team's accounts, devices and an ordered log of changes; every shared row syncs between the team's machines, each field settled on the later edit, and an edit that lost is named in a card.
- Settings > Team connects a journal to a team server by its address and join code, and shows the sync, the people, the devices, invites and the Team chat. Colleagues' environments open from the Team page, not the sidebar.
- Every environment has an owner. A colleague's chat opens live and read-only with a comment box, and a comment reaches its agent as a colleague's words, never its user's. People can talk beside a chat in a side thread no agent reads.
- The Team chat is one shared environment whose agent one person claims at a time, hearing everyone by name.
- The team holds one pinned version the admin moves with journal team upgrade; syncing needs that exact version unless the admin allows others, and an upgrade migrates the team's copy under a lock.
- The team server's address opens the team's journal in a browser, signed in with a team account; that hosted journal never starts an agent.

## 4.26.0

- Once every reviewer of a plan in review is back, the agent is told to put what they found into the plan and ready it; after ten more tool uses (the setting Ready a reviewed plan within), every write but plan and task commands waits until the plan is readied.

## 4.25.1

- A worker's chat marks say each moment once, in plain words: started, sent its next job, finished and ready to check, stopped before it finished, stopped, merged, released. Its clock-in adds no mark of its own, since its dispatch or next job already says it started.

## 4.25.0

- Update reports are back. After a commit the agent is offered, at most once an hour (the setting Offer to write an update at most every), to write you an update, never while one you have not read waits.
- `journal report changes` lists what an update covers since the last one you read, by section: what waits on you, what got done, what is under way, the plans under way, the commits and what else was written. `journal report recap "<summary>"` writes it, docked at the bottom of the chat with its counts; `item`, `note` and `drop` change it.
- Open update on its card shows the update over the chat, by section; each row opens from it, and opening it marks it read.

## 4.24.1

- A brief's points written on one line after the word Points, 1. ... 2. ... 3. ..., are read as that many points, so a worker proves each of them; points one to a line read as before.

## 4.24.0

- Every row that can be docked, a document, a report, a task, a plan and the rest, has a Dock button in its inspector, which reads Undock once the row is docked above the chat.

## 4.23.2

- The shipped pytest reader picks pytest's summary when no test ran, no tests ran or N deselected, so such a run's card says how it ended.

## 4.23.1

- A docked run's card is outlined in green once the run passed and in red once it failed; a running card keeps its plain outline.

## 4.23.0

- A test run's card counts its dots: while it runs it shows the tests passed and failed so far beside its progress, such as Running tests 64% · 812 passed, 1 failed, and a run that ends without printing a summary ends its card on those counts.
- When a watched run ended printing no summary, the agent is told once how to make it print one, such as taking a doubled -q out of the command and the project's pytest settings.

## 4.22.0

- The sequences that write a plan, an update or a report open by telling the agent to write in your own language in plain words, plain English or plain Dutch as you speak, never in the voice.
- Every 50th edit the agent makes to a code file brings a reminder that names and text in code are plain words; edits of documents and other files are not counted. The number is the setting Remind to write code in plain words every.

## 4.21.1

- A restart that goes at once clears a restart left waiting, so the journal is not restarted a second time.

## 4.21.0

- A restart of the journal, by journal install, journal setup restart or an update, waits while any of the environment's commands still runs, so none is cut off: the command asking for it says which outputs it waits for, to check each and end any that is stuck, and the restart starts by itself once the last ends. With none running it goes at once.

## 4.20.0

- A cd that would leave the agent's shell in another folder for every command after it is refused, naming the subshell form, ( cd src/web && … ), or a command given the folder, as git -C, npm --prefix or an absolute path; a subshell and a cd to the environment's own folder go through.
- A subagent's end card carries the last thing it said, whichever event shows the card first.
- A task handed to a worker no longer shows as a task started in the chat: delegation is a move of its own.

## 4.19.2

- The magnifying glass is held by the middle of its handle, inside the fist, where its handle stood beside the fist before; it is held the way every other prop is, and the book's edges sit in the fingers rather than at the wrists.

## 4.19.1

- While a command runs, the figure swings a hammer it holds, one blow at a time, so its right arm no longer pumps up and down with an empty hand.

## 4.19.0

- Every card in the chat is a moment card or a process card, chosen where it is made. A moment card shows a moment as it was, such as a task moved, a skill loaded or a worker clocked out, and is never changed. A process card follows one process, such as a running command, a dispatch, an open question or a slow route, and is updated in place. While the process runs, the chat asks it once a second for what it shows now, through one endpoint for every kind of card, where only running commands were asked before.
- The shipped pytest reader picks a run's summary only where the line starts with it, so a test's source quoted in a failure no longer ends up on the run's card.

## 4.18.0

- A task handed to a worker is delegated, a state of its own: it never counts as the dispatching agent's task in hand, so the agent is free to start another; merging the worker's work finishes it, releasing the worker opens it again, and sending the worker back keeps it delegated. The task list, inspector and badges show it as With a worker, in a tone of its own. Tasks workers hold today are moved to it.
- A session start counts every fact, rule and reminder as in the agent's context before it replies, so one made right after the start is still named when its keyword comes up; and it closes only the restart notices pinned before it began.

## 4.17.0

- A reminder can be set for a moment: `journal reminder create "<text>" --at "2026-10-24 09:30"` stays quiet until then, is told to the environment's agent once at the first moment after it (or at the next session start when no agent ran), and is struck. The list and its card in the chat show its moment; the session start lists only the standing reminders.
- The state machine only answers events; typing into the terminal, the remarks and the queue are a part of their own, so nothing the agent sees changes.

## 4.16.6

- Writing a reader anew with `journal reader add` keeps each setting the command leaves out, its commands, step, topic, label, progress and finished and failed patterns among them; an empty value takes one away. A rewrite of the pattern alone had dropped the rest.

## 4.16.5

- A watched command whose card has shown nothing for 30 seconds, no line and no progress, is named to the agent once, after a tool use or while it waits, with what to do: print the command's steps, run it unbuffered, or give its reader a progress pattern.

## 4.16.4

- A message to an agent that has stopped is typed into its terminal at once; the window that gathers lines into one waits only while the agent works.

## 4.16.3

- The chat's output dialog shows the output it was opened for; it had been asking for none and showing an error.

## 4.16.2

- Only the task in hand takes the agent's log line: a log on a task not started is refused, since nobody would read it, and `journal task edit <n> --title "<title>" --brief "<brief>"` writes either anew instead.
- A watched output's card shows what its script reader prints; watching through a script reader, or adding one while an output was watched, failed.

## 4.16.1

- The avatar falls the moment the ground under it moves: every frame its feet are measured against the ground, and more than five pixels down it falls from where it stood, more than five up it is launched; within five it is carried.
- A falling avatar is drawn falling again, instead of standing in the air and then appearing on the ground below.

## 4.16.0

- Each emoji the agent puts on your message plays the avatar's own animation for it, once: the butler tips his hat for 🎩, peers through a monocle for 🧐 and raises a glass for 🥂, and every voice's three faces have theirs. Every voice can now put all of its own faces on a message.
- An open plan shows each phase and task the moment it is added, without a reload.
- A wait or watch through a reader is no longer refused for a run started through an alias such as journal suite.

## 4.15.4

- The File edits view no longer flickers to No edits yet while a worker works: it follows the main agent alone and shows only its edits.

## 4.15.3

- The avatar snaps onto a floor only at the top of a jump, within 5 pixels, after waiting three frames to see the floor is still there; it no longer catches edges it is passing.

## 4.15.2

- Waiting on or watching an output through a reader is refused when that reader does not read the output's command, so a wrong output number fails at once instead of docking a card over the wrong command.
- `journal output undock N` takes an output's card down.

## 4.15.1

- A subagent's report no longer makes the agent owe skills by the words in it; only your own words do.
- Subagents cut off by the usage limit end as failed instead of showing as running.

## 4.15.0

- A new document or report docks itself at the bottom of the chat, so you can open it whenever.
- A docked document's description line is as small as a running command's line and starts in the same place.

## 4.14.0

- A chat etiquette skill holds the rules of the chat and of the voice in one place: say you, never the user; a journal line is an instruction; no talk of the journal's mechanics; plain words in code, documents and plans.
- The Skills page's toggles work: Session start and After compaction choose the skills an agent must read at each, the journal and etiquette skills by default. Until it has read them, every tool but the read waits.

## 4.13.0

- Release messages are kept until an agent reads them. Every message an update crosses is kept for the project, however the update came and however many updates came before an agent opened. The first agent is pointed at them and reads them with `journal update messages`; once read they never come up again, in any environment.
- This release carries the worktree settings message again, so every project's agent sets them up.

## 4.12.0

- An agent that hits its usage limit is held: the journal types nothing into its terminal while the limit holds, your messages are typed at once, and every 15 minutes (setting usage.check_minutes) one turn is tried to see whether the limit is over. The top bar shows it waiting, with the reset time Claude Code gave.

## 4.11.0

- A worker dispatch names how its worker tests: `--tests "No tests"`, `"Scoped tests"`, `"Full suite"` or a project's own test template (`journal template create "<title>" --purpose testing --brief "..."`). The template's text goes into the worker's brief.
- The shipped pytest reader shows only the summary once a run ended, never each failed test's path.
- The command line on a docked run's card is smaller.

## 4.10.0

- A reader may pick other lines once a run finished or failed: `journal reader add <name> --pattern ... --finished '<its summary>' --failed '<its failures>'`. The card, the watch lines and a read through the reader show those lines once the run ended. A script reader finds the stage in `JOURNAL_OUTPUT_STAGE`. The shipped pytest, dotnet test and phpunit readers carry both.
- A test run that no counting reader reads is offered one, as a suggestion, on its first run and every fiftieth after.

## 4.9.0

- The overview's commands are written in full, `journal task list`, and any other command may stand there: a line that is not a journal command runs in the project's folder, its output under its heading. Lines saved in the short form are written in full once.
- The avatar no longer falls off the docked bars when a row arrives in the chat: the bars and the line under them stay put together.
- A paused task's chat mark is teal, as paused is in the task inspector.

## 4.8.5

- What the agent waits on is shown in its own words. A wait longer than 80 characters was shortened as if it were a shell command, so the top bar and its list read only its first word, such as "The".

## 4.8.4

- A journal command of the main agent is no longer refused as a subagent's while a subagent runs. A subagent's shell line was matched to the command by its words alone, so a read that mentioned `resume` and a task number claimed the main agent's `journal task resume`; now only a part that runs that exact journal command does.

## 4.8.3

- The avatar's body moves smoothly on every frame. Its clips were drawn at 6 to 20 frames a second while its movement across the screen ran at the full rate, so anything it did in place stuttered. The eyes keep their stepped blink.

## 4.8.2

- The status line above the chat leaves out a cd or an export at the start of a line, so it shows the command doing the work rather than the project's path.

## 4.8.1

- The task inspector shows the task's state in a line under its title. A blocked task says beneath it what it waits on and why, a paused one why it is paused, and the moves sit docked at the bottom.

## 4.8.0

- `journal worker dispatch` requires `--changes`, naming what the worker changes. A dispatch that changes nothing is refused: a job that only reads goes to a subagent.
- A suggestion's description is shown whole, never cut to a line.

## 4.7.3

- A background subagent that ends on an API error, such as a usage limit, turns its mark red with the error. One whose report says it could not do the job turns it orange with its own words.

## 4.7.2

- The avatar is carried with its card while it waits for its clip to end before setting off, so it no longer sinks into a live card and jumps back up.
- A worker's dispatch mark stays as it went out, turning red only when the dispatch could not start; each later standing of the worker is a new mark at the bottom of the chat.

## 4.7.1

- Rows are chosen in their repositories: about fifty places that filtered rows after fetching them now ask a repository method named for the rows they want. Two detectors in the project's code-commandments rules catch it from now on.

## 4.7.0

- A task of a plan the user has not approved is never started or handed to a worker. It is not counted as open work either, so no agent is nudged or held for it. The tasks repository's `open_tasks()` and `blocked_tasks()` are the one place open and blocked tasks are read.
- Plugins hear a worker's merge:
  - `worker_merging` comes just before the branch is merged, and a plugin that holds it refuses the merge with its reason.
  - `worker_merge_result` comes once the merge landed.

## 4.6.0

- A worker's worktree can be set up the project's way:
  - `workers.preparation_commands` run in the project just before the worktree is made.
  - `workers.completion_commands` run inside it once it is made.
  - Switching `workers.worktree_step` off leaves the making to those commands.

  Each command is told the worktree, its branch, the project, the inner repositories and the library folders. A failing command refuses the dispatch and leaves nothing behind.
- `journal settings list`, `show` and `set` read and change settings from the command line. An agent may set only the settings left to it, such as the worktree commands.
- A release can carry a message for the agent, told once after the journal is updated to it. This one tells the agent about the worktree commands and asks it to set up the project's own, such as `make env`.

## 4.5.42

- A task that has started can only be paused, never blocked; pausing takes `--on` and `--until` as a block does, and the agent is told when what a paused task waits on comes.
- Paused work comes first. A closed task names a paused one before any open one, and the checks of blocked tasks name paused ones too.
- A stop is a round, for any agent:
  1. Paused tasks are named.
  2. Then the blocked ones, to check that each is still truly blocked.
  3. Then, in auto mode, the open ones.

  After that, stops stay held, and `journal stuck` is the way out. Working again starts the round over.

## 4.5.41

- A worktree dispatch names its library folders:
  - `--libraries node_modules,.venv` links the main checkout's folders.
  - `--copies vendor` gives the worker copies of its own, as disk clones. Composer's vendor must be copied, since through a link its autoloader would load the main checkout's classes.
  - `--no-libraries` gives none.

  Each folder reaches the project's worktree and every inner repository's worktree whose checkout holds it, and is kept out of git there.
- The avatar stands on a moving chat card instead of sinking into it and jumping back up.

## 4.5.40

- Multi-repository worktrees are sturdier:
  - A worker's inner repositories are recorded on its row; a new job naming another repository gets its worktree, and a resumed worker gets every one back.
  - Repositories are named by whole words in any case, and only folders the project ignores count as inner repositories.
  - A merge checks and rebases every repository before any is merged, and a refusal names any repository already merged.
  - A dispatch that cannot make a worktree removes what it made.
  - Clock-out reads git status as porcelain, so the user's git settings cannot confuse it, and counts files written into a repository folder the worker has no worktree of.
- A task unblocked and a paused task resumed each leave a chat mark, as started, paused, blocked and finished ones do.

## 4.5.39

- `journal worker wait` answers at once for workers already clocked out, naming the task to check, and waits only on the ones still out, folding into a wait already in hand.
- A worker that clocks out again after a point came back short is told as ready to check, as the first clock-out was; the reminder of unchecked work repeats every three minutes once it has waited that long.
- Chat marks draw the rows their words name as plain text, without chips; a click on the mark opens its row.
- Worker and subagent marks are light blue while they work, green when they come back, and orange when stopped; they are no longer yellow.

## 4.5.38

- A worker in a project that holds repositories of its own inside it, a workspace of repositories, gets a worktree of each inner repository its task's brief names, all of them when it names none, each on the worker's branch at the same place. Its commits merge into each repository's own branch with the same checks, clock-out counts uncommitted files in all of them, and cleanup removes them all. A single repository works as before.

## 4.5.37

- The waiting avatar holds its watch up for over five seconds at a time, a bigger watch that reads as one, then puts it away and whistles idly, swaying, before it looks again; it took the watch out and put it back in a quick loop.

## 4.5.36

- The orchestrator's blocked lines name only the task numbers and send it to read each one, instead of writing every blocked task out in full at each stop.
- The stats bar's usage chip shows the account's newest plan limits when a session has not reported its own yet, such as a worker's, instead of a bare usage.

## 4.5.35

- A worker whose work is all journal rows, a document, a report or read-only checks, is merged by closing its task once its proofs are checked; since 4.5.16 a worktree with no commit was refused, so such a task could not be closed without releasing the worker.
- The orchestrator's list of blocked tasks names what each waits on: the task, the question or the reason.

## 4.5.34

- When a worker's work is merged, or it is retired or stopped, an orchestrator with tasks open is told at once that a worker place is free, with the open tasks: send that worker its next job, or dispatch another.

## 4.5.33

- An orchestrator at work with tasks open and no worker on them is reminded on its tool use, every two minutes, to dispatch workers on them before its own piece, unless the workers-out limit is reached.
- The avatar is carried along when a docked card grows or shrinks by a line or two; only a whole bar docking or going throws it up or lets it fall, so it no longer falls and is snapped back each time a live card updates.

## 4.5.32

- The Slow requests tools, which are for developing the journal itself, start switched off in every project; a project that switched them on keeps them.

## 4.5.31

- The stats bar names the agent's state with the top bar's word, Busy while it is busy and Idle only when it is idle; it showed the name of the state at the bottom of the agent's stack, Idle even while it worked.

## 4.5.30

- A task started, finished, paused or blocked leaves a small mark in the chat, as a filed one does, naming the task and, for paused and blocked, why. Show in chat has a switch for them.

## 4.5.29

- The avatar keeps its floor within five pixels: feet up to five pixels off a floor stand on it, and a floor that moves away must move further than that before the figure falls. It was two pixels, so a small shift of the page dropped it.

## 4.5.28

- The avatar rests on its feet everywhere, on the compose box's corners and on the chat bubbles alike, and never sits. Sitting hung its legs over the face of what it sat on, so it looked as if it sank through the floor to the knees, and getting up looked like a jump.

## 4.5.27

- An agent may say it is stuck only when every task left is blocked: journal stuck is refused while a task is open, in progress or paused.
- A stuck agent is freed the moment a task is opened again or the user opens a new one, and is told of it at once.
- A task the user opens is typed at once to an idle agent, not left for its next idle check.

## 4.5.26

- The agents grid slides its cells to their new places when the order changes, so a cell that moves is seen moving rather than gone.

## 4.5.25

- The orchestrator is named its blocked tasks with their reasons at a stop and every five minutes, whatever else is open, and told to check each is still truly blocked and go on with what it can decide.
- An orchestrator whose every task left is blocked may not stop: it checks them and decides what it can, waits on its workers while they are out, or says it is stuck. Each line reminds it that it is the orchestrator and decides for itself.

## 4.5.24

- A worker's stack always rests on the worker's own state, whatever the work mode. A worker whose base had been swapped away was given the main agent's mode beneath its work, so in orchestrator mode its stops were told to dispatch workers; a stack already wrong is put right at its next step.

## 4.5.23

- The orchestrator is told to decide on its own and keep the work moving, waiting for the user only before a step that cannot be undone or reaches outside the project; a task that waits on something blocks that task alone, and every other open task goes on.
- A wait the agent declares is named in at least two words, so the top bar says what it waits for; a bare noun such as Plan is refused with examples.

## 4.5.22

- Commands run for a user whose login shell is bash. Claude Code's snapshot of a bash setup can carry set -o onecmd, which ends bash after the next command it reads; the journal feeds a line's parts to one shell in turn, so the shell ended right after the snapshot and every command came back empty without running. Each part now turns onecmd off on its own line, so the snapshot's functions and aliases still apply.

## 4.5.21

- A command still runs when the shell set-up Claude puts before it ends the shell. Claude sources a snapshot of the user's shell before every command; when that snapshot exits or execs, as a bash profile can, the journal's shell was gone before the command and every command came back empty without running. The rest of the line now runs in a fresh shell.
- A command line's shape is its first part that does the work, past a variable set, a cd or an export, so a line such as S=...; cd ...; docker exec ... php artisan test counts as php artisan test, and brings its alias suggestion. php artisan test is labelled testing.

## 4.5.20

- The update dialog shows an update under way only while the process running it lives, so it no longer hangs on Installing the new version when that process went.
- A worker writes and updates documents and files reports; a subagent still only reads.
- One check says whether a process still runs, where four places each had their own.

## 4.5.19

- A worker's report in the chat shows its first two lines, then Show more; each kind of message has its folded height in one table, and the user's and the agent's messages keep theirs.
- The agents grid leaves out this environment's own agent, whose standing is the top bar's.

## 4.5.18

- The top bar's state word (Idle, Working) and its status line roll when they change, the new words coming up as the old go, in the same place; they were swapped at once.

## 4.5.17

- A journal of the project still running older code after an update is stopped when the installed one starts, so the installed code takes its port. A journal started by an earlier launch could stay on its port through every later launch, which stood by behind it, and answer the new runner's commands with a route it did not have, which came back empty.
- A restart of the journal waits two seconds, so journal update, install and setup restart end their own answer before the server they restart goes.

## 4.5.16

- A worker's merge takes what its worktree has checked out, so work committed on a branch the worker made itself is merged too. A merge with no commit to take in is refused and the task stays open; it was reported done with the hash of the merge before it.

## 4.5.15

- A shell line the journal cannot start, as in a folder that is gone, answers with the fault instead of hanging or answering empty: a fault in the chain's thread reaches the answer, and a fault while an answer streams is logged and shown rather than dropped. Only a closed connection is passed over in silence.
- The runner's line for an answer cut short says the journal's server stopped answering before the line ended, as a restart does.

## 4.5.14

- A journal command or shell line the journal's server fails on prints the fault and exits 1. The shims read the last line of the answer as the exit code whatever it was, so a server fault came back as an empty answer and success.
- A worker's work ready to check is named at most every three minutes. The tick named it every five seconds, so a working agent was handed the same line again and again, and an idle one had it typed in.
- The avatar rests on its feet at home when no corner of the compose box holds a seat, instead of sitting with its legs over the box.
- The status line above the compose box always shows, reading idle or waiting when the agent is not working, so the chat no longer jumps as it comes and goes.

## 4.5.13

- The plan bar names the worker on a delegated phase when there is one, and says Delegated when there are more; the list stays in the bar's popover.

## 4.5.12

- Switching the work mode tells the agent once, at its next step, which mode it now works in and what that asks: the orchestrator plans and hands the work to workers, the builder builds and sends a worker when better, solo does everything itself.
- A waiting agent's or worker's badge reads Waits for input, since it waits on the orchestrator as often as on you.
- The agents grid draws the working agents first, then those waiting for input, then the idle and the stopped, whichever order is picked.

## 4.5.11

- A page open on an address that another journal takes over starts afresh: journals take free ports in turn, so a tab left open could go on showing the rows of the journal that held the port before, its tasks done and struck through on another journal's plan. When the stream comes back the page asks which journal answers, and reloads when it is another; what it keeps in the browser is kept per journal.
- A plan that has not started counts no task finished and strikes none out.

## 4.5.10

- The chat stays live again: 4.5.8 started the change stream after the newest change the page remembered, and a page that once held a busier journal on the same address remembered a number past this journal's newest change, so nothing came through. The stream never starts past the journal's own newest change.
- A critique asked from a plan's page puts a ready plan into review at once, so it cannot be approved while the critics work.

## 4.5.9

- The copy of the agent's hook lines in its terminal is a developer setting, Show the agent's hook lines in the terminal, off by default; the agent gets its lines either way.
- A journal command with variables set before it is never asked to become an alias.

## 4.5.8

- A subagent's command no longer reaches the main agent: the journal's note about it, an output kept or moved to the background, stays in the subagent's own result, told apart by the subagent's own hook announcing the command; and no note about a command is ever typed to an idle agent, it waits for the agent's next tool use.
- The page's change stream starts after the newest change the page holds, so a change made while the page was away or reconnecting is sent, not skipped.
- A docked card stays in the chat at half opacity.

## 4.5.7

- An output is read and shown without its terminal colour codes: a test runner's coloured dots no longer reach a card as [90;1m. [39;22m.
- A docked card shows its title, command, bar and ending, and its output lines only once it is opened.
- A run inside a container, docker compose exec or docker exec with its flags and its service, is known by the command it runs there, so artisan test in a container is read by the phpunit reader; artisan, phpunit and pest count as testing.
- When a reader is written anew, every card read through it is drawn again at once, finished or running.
- A trigger's card names its phrases, where it spelt its title out letter by letter.
- At the top of a jump the figure lands on a floor whose edge it misses by a few pixels, instead of falling back to try again.

## 4.5.6

- The restart dialog goes once the journal closes its notice: while it stands, the page reads the notices again every three seconds, where before it relied on the record of changes, which after an upgrade can be thousands of rows deep as the agents' chats are read in, and the closing was lost among them.

## 4.5.5

- The top bar names what a waiting agent waits on in full: it no longer carries the time waited, which changed every second and left the bar showing only the first word of a long wait; the bottom line keeps the time. A long fixed part of the top line now shortens with an ellipsis before the part that rolls.

## 4.5.4

- The restart dialog closes once the agent is started again, in every environment: the hook writes the event and the version each session starts on to .journal/runtime/session-version, even when no server answers, and the journal closes the dialog everywhere once that line names the version it runs. A session start that reaches the server closes it in every environment too, where before only its own.

## 4.5.3

- A journal upgraded from an older version no longer raises KeyError 'tool_use' at every event: the reminder of an unread output reads the tool use of the last line that told of an output's end, and lines said before lines carried it had none. A migration gives every such line its tool use and its moment.

## 4.5.2

- The restart an update needs is a dialog over the viewer that cannot be dismissed: this journal needs a restart after the latest install, quit the agent in its terminal, or stop its process, and start it again. It closes by itself once the agent's session starts, and is never among the pinned notices.

## 4.5.1

- An update from 4.4 asks for the agent's session to start again: 4.4 kept no record of its version, so the first boot on 4.5.0 took an updated journal for a fresh one and pinned no notice. A journal that has had agents and kept no version is now told it was updated, and pins the notice to start the session again.

## 4.5.0

- A worker's and a subagent's messages are rows of their own chats: the main chat shows the user and the main agent alone, the inspector's chat of a worker or a subagent is the same chat over its own rows, a reply shows in the chat of the message it answers, and search finds every agent's words.
- A line for a working agent waits for its next tool use and rides on that hook, shown to the user in the terminal too; it is typed only to an idle agent or after the seconds a command runs in the foreground. A stop the journal holds keeps the turn, a remark is never typed to an idle agent, a line already queued is not queued again, and a journal line typed as a prompt gets no repeat of itself. The shell runner's own lines reach the agent the same way, never inside a command's output.
- Before a hold, the agent is counted down by tool uses: tool uses left before your writes wait for an unread message, or before your tools wait for an answer. A finished output left unread is named again every five tool uses or thirty seconds, whichever comes first, by a timeout that holds spans in two units.
- A command is known by its shape, its values left out: a reader's command goes to the background at once and is watched through it, an alias is suggested once per shape run three times, a line is pointed at an alias of the same shape, and variables and time-limit wrappers before a command are looked through. A reader names what a run is about after its card's title (Running tests: test_a.py, shell or alias), picks short summary lines, and a reader asked three times to read better pushes Fixing a reader, which holds every tool but a journal command until it is written anew.
- A watched run's card shows the line the shell ran, docks itself above the chat while it runs (Dock live outputs, on by default), stays five seconds after its end and leaves; a docked card stays faded in its place in the chat; every live card's view is fetched in one request a second; a failed card is red.
- The top bar names the work, never a command: the task in hand, or with none a wording for the kind of work running, ten or more per kind as version 2 had. The bottom line rolls through every file a command changed, with the lines added and removed adding up, and names paths from the project's folder.
- Every repeated line says only what changed: the watch view, the waits, the countdowns and the slow request line drop the how-to the skills teach.
- `journal plan show current` and `journal task show current` show the started plan and the task in hand; the overview's commands use them.
- The phone app opened at the viewer's own address says what it is instead of a blank page.

- A menu in the agent's terminal is answered within a second: the watcher looks twice a second and answers at the next look that finds the same menu, where before it waited for the whole screen to stand still, which a running spinner never let it, and took three or four seconds.
- A subagent dispatch that Claude Code could not run, a model not found, a refusal, a quota, settles its own chat mark as a red Dispatch failed with the tool's error, where before the mark stayed Dispatched; the journal now hears Claude Code's PostToolUseFailure hook as a tool-failed event.
- A message the agent sends another session and that does not arrive, a stale socket or a peer gone, shows in the chat as a red Failed to send card with the tool's reason, so a retry to the new address is the one Sent to card and not a second one.
- A background command's end reaches the agent once: an output the agent waits on is left to the wait, whose end names how it came out, and the quiet tick names only the ended outputs no wait held, where before both said `output N finished`.
- A check is edited from the command line: `journal check edit <n>` with the title, command, brief or interval to change. The model's copy methods are typed as returning the model they copy, so a type checker follows `task.started(at)` as a task.
- Code pasted into a chat message without fences is shown as one code block from its first line: a decorator, a def, a class or any line that opens a block and stands right above an indented body belongs to the block, so the head of a snippet is never shown as prose above its body.
- A journal line reaches the agent whole: a line longer than a terminal takes is typed in several whole pieces, each marked as the journal's, where before it was cut at six hundred characters with three dots; lines held for the batch window go the same way when they are released.
- A face on a message is drawn inside that message's bubble, an empty message's too, never as a bubble of its own above the message's name.
- A message the agent sends to another session is headed by that session's name or, when its address is a socket, by the project folder of the process behind it, read from the process list; the socket's path shows only when no process answers to it, and stays on the row beside the name.
- A kept output is named by one line in one wording, 'output N kept, L lines, C characters', a cut part and a long part of one chain alike; and a trailing head or tail the journal applied shows its cut output above that line, cut to the cap when it is longer, instead of the line alone.
- The tunnel starts clean: before the tunler for this journal's address is started, the supervisor's tunnel service is stopped and every tunler still running for that address on the machine is ended, an orphan of an earlier supervisor among them, so the address never stays with a process pointing at a dead port; the share server keeps its port across restarts, as it did.
- A word typed in the chat is a chat message whatever it replies to and whatever is open beside it: a reply to a comment is linked to the comment and to no row, with no passage carried over, and only the comment box on a row's page files a comment, a reply in that column included.
- The minutes since a task's last log line before a stop asks for the log first are a setting, Ask for a log at a stop after, ten by default where the number was fixed in code.
- The Developer tab keeps a rolling log of the newest thousand requests, each with its kind, its route or command, its milliseconds and its moment, logged after the reply from the same funnel as the counts; the tab lists the newest hundred and switches to the slowest at a click, and Reset clears the log with the counts.
- A comment on a document's or a report's passage, read by the agent, names the section and the lines the passage sits on, with the command to read that section, so the agent reads the row by number instead of searching its whole text.
4.5.0 is the stack machine. What an agent is doing is a stack of states on its row, Idle at the floor and the state in hand on top: Working, Following a plan, Waiting on a question, Awaiting workers, Stuck, Compacting, Ended, and the work mode's own floors, Orchestrating and Working alone. A pause is a state pushed over the work and popped when what it waits for comes; every push and pop is an entry in the trail, shown under the figure on the Home page with each state's values and what it awaits; `journal panic now <state>` pushes, pops or resets the stack from outside and is always allowed. The journal's conduct toward the agent, every line and every hold, lives in the states' listeners and in each feature's conduct, folded into every state at boot; the numbers it reads are the Settings page's.

The workflows are gone with this release: the Workflows page, the `journal chart` command, the journal-chart skill and the chart's tables. A workflow you made or edited is kept as a document named after it, `Workflow: <title>`, with its nodes and lines in words, written by the upgrade before the tables drop. The upgrade seeds every agent's stack from its row and cannot be undone: a journal on 4.5.0 does not go back to 4.4, since the chart's tables are dropped and the states carry what the drawings held.

- The upgrade that removes the workflows keeps as documents only the workflows a user or an agent last wrote: a shipped workflow re-drawn by an earlier upgrade counted its revisions and was written as 'a workflow the user edited', thirty-seven of them on one record checked. A journal upgraded before this may hold such documents, named Workflow: ..., which are safe to delete.
- The session start after a compaction reaches the state beneath: the compacting state pops through, pop_through, so the work in hand hears the start as it did when no compacting state stood, carries on, owes its skill and is told to brief and log. The rules doc rules on the four mode states; a plugin never reads the event's propagation; the secret command's where verb is back after the name sweep took it; and the suite, the replays and the viewer tests are green again, the replays re-frozen on the grace for a read message and the worker's card.
- A secret's field shown while typing is no secret and never masks its word: its value is kept for the programs that need it and named in a shown file beside the values, and only a hidden field's value becomes a mask. A database named production, or a username, no longer turns every mention of the word into [secret ...] in the user's own messages and tasks.
- A fact, rule or reminder is handed to the agent at most once per context window: each row carries its presence in the window, set by the session's start block, the look at what is in flight, or the new read verb, journal fact, rule or reminder read <n>; a keyword hit on a row not in the context tells the agent to read it, never its words, and the next session start, a compaction's among them, hands every row over again.
- A plugin's collapsed chat card opens on a click to show its detail, the findings of a file among them, where before the detail was dropped from the card and only a hover showed it.
- An orchestrator is proven through a plan of twenty tasks with workers: every stop with tasks open is refused with the task to hand over and the open tasks to dispatch, three workers go out on tasks the plan holds while another is in hand, their reports pop the wait, and the plan goes on to the next open task to the end. The plan's listener finds the agent following it by the state's class, so the orchestrator's plan state advances the plan as the builder's does, where before it was found by name alone; the plan skill is required in the orchestrating plan state too; the delegating states say the open tasks at a stop; the orchestrator's lines are registered; and the Home page counts delegating as working.
- The typist a state is handed has pause and resume, which queue every line and type the queue as one, beside disable, enable and clear; the compacting state clears the queue and disables it on entering and enables it on leaving. A state's lifecycle handlers, on_enter and on_exit, come first in its class, a rule of the project with a custom detector, lifecycle-handler-not-first, and its samples.
- The work mode is a state: Idle stays the builder's floor, and the orchestrator's floor Orchestrating and the solo floor Soloing are swapped in by the Work mode setting at a session start, at the setting's change and on resume. The orchestrator's floor answers a stop or a long quiet with the open tasks across the plans and the workers to dispatch, and a worker's report the same; the task and plan states it pushes, Delegating and Orchestrating a plan, say hand it to a worker where the builder's say carry on; the solo floor refuses a worker's dispatch. Until now the mode was a setting read by nothing but its buttons.
- The shell parser cuts after a lone ampersand, so a backgrounded command is one part and what follows it the next; a group in braces is one part to its closing brace, a brace in a word such as @{u} no longer closing it; and a for, while, if or case block keeps its text as written, its spaces before a semicolon and the indentation of its lines. The corpus takes the seven hand-judged lines that waited on this and two ampersand lines, and 116 of its lines are re-cut by the new rules.
- A task started outside the plan is the task in hand of the plan state all the same, so the edits nudge names it instead of 'plan 19, with no task in hand'.
- A commit whose own hook never came, lost to an install or a restart in the same line, is spotted at the next tool use by the head's log having moved: it gets its card, and its Journal: tasks done line closes the tasks when the commit is fresh or one of the session's last tool starts held the commit. Three commits tonight closed no task because the install in their line stopped the journal before the hook came.
- The kept-output line says how many lines and characters the output has and, in a chain, which part of the line it came from; a later part past the cap is named too, and a read shown by its ends names the lines shown and the lines cut, so the agent can read a range without a blind read.
- A state entering or leaving the stack is handed the typist, on_enter and on_exit, and may switch it off or on: the compacting state switches it off as it enters and on as it leaves, and stops no event itself; a line the journal would type meanwhile is dropped, not queued, since the look at the start after the compaction tells the agent what it missed. A reset from outside hands the typist back too, since every state that leaves the stack is told.
- The compacting state is on the stack at last: the chart's leftover base class answered the compaction with stay and the catalogue did not know the state, so no compaction ever pushed it. Now a listener may stop an event's propagation, event.stop_propagation(), and the listeners after it never hear it; the compacting state stops every row event and tick, so no conduct speaks through it, every line typed meanwhile waits at the typist and goes as one line when the state pops, and the tool-use count and the inbox mark start at zero, since the agent after a compaction is as good as new.
- The page reloads once, when it is free, as soon as the server answering is another than the one it came from: a new version, or the same version started again after an install, where the old bundle stayed up over new code and the update cover was left grey; the plugin preview, install, remove, upgrade and enable routes and the update install are never judged slow, since they fetch or run outside work.
- The subagent selector counts a subagent sent out again by a message to its id as running until it ends: the entries read for the rows take the SendMessage tool uses and a row whose session is the receiver runs again; the morning's 0 running while three researchers were out came from that and from the hooks lost to the text property fault.
- Every worker is one card in the chat, as version 3 had it: dispatched with its provider and model and its brief, sent out again, reported with its report's first line, failed in a bad tone when it could not start, crashed or timed out, stopped, and retired once its work is taken in; one card per worker, settled in place, under the Workers switch of the chat's visibility.
- A message the agent has read and not answered holds its tools only after a grace: at the fifth tool use since the read the journal says the message is still unanswered, at the tenth it refuses the tool until the agent answers or reacts, both numbers settings under Messages (messages.nudge_after 5, messages.hold_after 10, both 0 before), and a reply or a face starts the count over.
- The shell corpus holds twelve thousand more commands agents actually ran, taken from the transcripts of three of the user's projects, scrubbed of secrets, private names and home paths, chains before single commands, and the parser is proved on every one in under a second.
- The frozen facts a state reads are its Readings, no longer its Snapshot: the class, every feature's part and reader, their files, the event's field, the briefing and the rules document say readings; the edits feature's kept copies of files are FileCopies with last_text, current_text and store.
- A rule-made event's agent_origin and a dashboard line's section (migration 22) no longer shadow a method of their parents, and two tests stand guard: every hook of every tool kind is recorded and answered while a message from another session sits in the transcript, and no dataclass field in the package shadows a property or a method of its class or a parent.
- A trigger's words are its phrases (migration 21), the search command's words are its terms, and a plugin's program is hashed again only when its size or change time moved, where every command event had the journal hash a large binary.
- The name at is time: on every event, every model move and every state, on the edit row's column and the time key in an entry's data, a check's progress and a dump's question, answers and choices (migration 20), on the served rows the viewer reads, and in the viewer's reads of them; the plugin line's own `at` key stays, and the actor of a write is `actor` everywhere, never `by`.
- A plugin hears `file_edited`: one event per file a tool changed, after the reply once the edit row is committed, with the path, the kind (create, edit or delete), the lines added and removed, the span and the changed lines with their numbers, every line of a created or deleted file among them, and the shell command when one made the change; a plugin whose manifest holds it is asked at the tool's end inside its window and its refusal blocks the result, every other plugin hears it after the reply. A file the agent deletes is now an edit row of kind delete, with the lines it lost.
- A plugin hears `command_starting`: one event per command of a shell line as the journal cut the chain, with the command's text, whether it writes, its files, its position and the chain's parts, a journal command never among them; a plugin may hold it inside its declared window and a refused command holds the whole tool, naming the part; one that does not hold it hears each command after the reply.
- Every enabled plugin has a queue: the folder `queue` under its data folder, one file per line out with `env` naming the environment, written as `.tmp` and renamed to `.json`; the journal drains it at every hook, a `tell` for the hook's environment rides on that answer, one for another environment waits for its live agent's next hook, cards and commands apply after the reply, a refusal is recorded unanswered and a file that does not parse is a fault named with its file. A plugin that judges on its own time, after the tool finished, hands its findings over this way and holds nothing.
- A hook answers faster on a long record: the plans snapshot reads the started plan's tree once per event, every phase's tasks in one query and the free tasks in one, the enabled plugins are kept in their repository until a plugin row is written where every row event read the table, and a journal command's time is kept under its noun and verb; the slow-request reporting is a switch on the Developer tab, off by default, in place of the rule that tied it to the journal's own checkout.
- A plugin holds an event only inside the window its manifest declares, `{"event": "tool_starting", "window_ms": 5}`, cut to the ceiling `plugins.hold_window_ms` (50 ms, the setting that replaces `plugins.deadline`); a bare event name takes the ceiling, a plugin past its window is cut, its answer dropped and the miss recorded as unanswered with the milliseconds, never a fault, so it is asked again at the next event, and the install preview, the upgrade's changes and the plugin's card show each hold's window.
- Settings has a Developer tab after Environments: the average and slowest time of a hook and of a request, each hook kind's own, as a running total and a count bumped after every reply, with a Reset button that clears them, and the faults budgets moved under it.
- The workflows are gone: the journal's conduct toward the agent is its states, a stack on the agent's row with the features' conduct folded into every state, and the Workflows page, the `journal chart` command, the journal-chart skill and the chart's tables go with them. A workflow the user made or edited is kept as a document named after it, 'Workflow: <title>', with its nodes and lines in words, written by the upgrade before the tables drop. docs/the-rules.md is now the table of every state and every line and who says it.
- A hook times itself end to end: the hook script stamps its start, the server measures to its answer, keeps the time on the hook's entry, shows it on the activity list and reports a hook over its budget like a slow request.
- The runner's line after a long command says only 'output N kept' with its size, and after a cut 'the whole output is kept as output N'; it no longer teaches the read command every time.
- A command's trailing head or tail is taken off the line, the command runs whole and the whole output is kept under its number, and the cut is applied to it before the agent sees it, with a line naming the kept number; before, the agent was shown only the number in place of the lines it asked for.
- A command whose whole output is under 200 characters, with no pipe in its line, prints as it is and keeps no numbered output and names no number; a longer output, or a line with a pipe into head, tail, grep or any filter, is kept as before. The limit is the setting Keep no output under.
- The journal can follow a branch: Settings, Updates, Follow this branch names it (and Install from this repository the repository), and Install update, `journal update` and the hourly check then install that branch's newest commit instead of a release. The installer records the commit it installed in `.journal/src/commit`, and the About page says which branch the journal follows. `journal update follow <branch>` sets the branch from the terminal, `journal update unfollow` follows the releases again.
- On a followed branch the update band and the About page name the installed commit, 'development at b58f86a', and the branch's newer commit, instead of the release number.
- An update of the journal installs the journal and nothing else: it no longer pulls the code-commandments plugin's newest release first, which 4.4.4 made it do and which crashed the update tonight on a linked skill folder; a plugin is upgraded only by `journal plugin upgrade`. An update whose thread fails takes its marker down, so the viewer's update cover never stays up over a dead update; and a plugin's linked skill folder is unlinked when the plugin's skills are withdrawn, not removed through the link.
- A worker's or a subagent's chat shows its words again and draws a run of tool calls as a card: the transcript's turns lacked the kind the chat switches on, so every one came out as an empty bubble.
- A worker's dialog shows its chat and transcript again: the viewer waited for an agent row the worker never has before it asked for the transcript, so the tabs stayed grey. A running Codex worker's conversation is found too, by the rollout Codex writes for the project's folder, before the worker's answer names its session.
- A fact, a rule or a reminder recorded or struck is a card in the chat that opens the row, as version 3 showed it.
- A row named with a place in it, doc 55:120, doc 55:10-14 or doc 55:section 3, is a chip in the chat that opens the document scrolled to that line or section, and only scrolls when the document is already open in the inspector or in discussion mode.
- A command's created trailer names only the rows the command's own words did not name: `journal message send` no longer says `message 9 sent` and `created: message 9` both.
- A new-message line typed to the agent counts as arrived once the agent reads the message, whatever the prompt hook saw, so a dead hook no longer has it typed again six times; and the chat gets one card when a line is given up on, instead of one per try.
- A document's Show more stays as the user left it while the agent writes the document: the fold's state was made anew with every redraw of the row, so each update of a document being read folded it shut again.
- Comments on a row form threads, as in version 3: Reply under a comment in the comments column writes the answer beneath it, and the agent's reply to a comment (`journal message send --reply-to N`) joins the thread under it, linked to the row. A comment deleted in the column leaves it at once; before, the row stayed in the column until the page was reloaded, since the viewer dropped it only from the messages.
- A permission question the agent's provider asks anyway, Claude Code's "Do you want to proceed?" before a dangerous command, is answered with yes by the journal when the launch skips the permission prompts; under a launch that keeps them it is left to the user, as before.
- Discussion mode on a document opened from the chat: a Discussion button at the top of its comments column widens it to the whole window, the chat on the left, the document in the middle and the comments on the right, so the user reads, selects and comments while the chat goes on; the button closes it again.
- Lines typed to the agent go at most once every five seconds: a line that comes within the window of the last is held, and when the window is up the held lines go as one line, the journal's instructions in order. Settings, Delivery, Type lines at most every sets the window; 0 types each line at once.
- A pin above the chat opens a document or any row of the journal in place, as a click on its card does, when its link is the row's ref (`journal notice create "<title>" --link docs:55`) or the journal's own address opening it; an outside address still opens in a new tab.
- The tour no longer plays again after an update or a layout change. A settings save from the viewer named only the key it set, and the server dropped every other key under the same heading, so a pane layout or a colour scheme saved after the tour took its finished mark away. A save now changes only the keys it names, null clearing one; the viewer sends a value back at its default as null.
- A comment on a document's passage is read with the passage: `journal message read` prints the quoted lines under the comment, where it said only how many there were. The inspector's page keeps room under its content, so a long document's Show more button no longer sits under the comment box.

## 4.4.9

- A launch no longer starts a second journal server while this project's server answers: the journal it starts stands by, and takes over the moment the first is gone. Before, a second launch of the same project took the next port and overwrote the port file; when that launch ended, every hook and journal command of every agent in the project went to a dead port: nothing recorded, nothing typed, "no environment" on the commands, and the band stuck at "journal starting…".
- A journal takes its port when it starts serving, never when it is built, so one snapshot by holds none.

## 4.4.8

- The journal dispatches a journal started event once it has started the agent here and sent its start block, on a new conversation and on a resumed one; it is a trigger on the canvas, Journal started. The agent's greeting is a listener on it: an introduction in a new conversation, and in a resumed one a word that it is back, which 4.4.7 never typed.
- A line typed to the agent that was lost, to a dialog or a program still loading its conversation, is typed again up to six times, each after twice the wait, over five minutes; three tries in thirty seconds gave up while Claude Code was still loading, and the first lines of a session were lost.

## 4.4.7

- A new environment named at the launch gets its row before the agent starts. Without it every hook and command in that environment was refused, so the agent seemed to run in no environment at all.
- `journal environment rename <name> <new>` gives an environment a new name with everything recorded in it; refused while an agent works there or while it has a worktree named after it.
- The Codex launch runs without Codex's shared daemon (4.4.6), checked live: its hooks and commands now land in the environment chosen at the launch, where the daemon kept the environment of its first launch days ago and sent everything to main.

## 4.4.6

- Codex starts in the environment chosen in the launch menu. Each launch uses its own process, so a shared background server cannot carry over another project's environment or connection.
- Journal commands recognize Codex's session, with or without a running journal server. Reading the environment clears the startup check for that session, and its commands are recorded as the agent's.
- A blocked task with nothing that opens it by itself is named plainly.
- Reading or searching through a shell command shows the figure's book or magnifying glass, and the watch is larger.
- The file edits list reads only the newest fifty edits instead of loading the whole session's history.

## 4.4.5

- The task titles in the rail's task list show again; 4.4.3 squeezed them out when the list was made to scroll.
- A file changed by a shell command, a script or a sed, shows its changed lines in the file edits, told against the last version the journal saw of it, as a tool's edit does.
- A wait names what ends it: `journal await "<what>" --output <n>` ends when that command's output is done, and `--until "<script>"` is run every 30 seconds and ends it once it passes. The wait clears by itself and the agent is told what it came to. A wait that names neither, or a wait on the user, is refused.
- A plan's timeline opens in the side column beside the plan, as in version 3, and the shared plan view keeps it there too.
- Scrolling to the top of the chat loads one earlier page, then waits two seconds before the next, so it no longer pulls in the whole history.
- The About page's fresh read of the releases waits on GitHub and is no longer flagged as a slow request.

## 4.4.4

- An update keeps a marker file while it runs, `.journal/runtime/updating.json`: a second update waits for the first, the viewer's update cover stays up through the restart and cannot be dismissed, and the journal that comes up says whether the update finished. What the install printed is kept in `.journal/runtime/update.log`, and an install that did not restart the journal is followed by a restart.
- The About page reads the releases fresh from GitHub each time it opens, and no longer says the journal follows a branch.
- A worker's shell commands are its own: they are never moved to the background as the main agent's, nor their ends typed into the main agent's terminal. A subagent's command is never moved to the background either.
- A worker opens in its own near full-screen dialog, with its brief, report and conversation.
- Messages between agents' sessions reach the chat both ways: one the agent sends with Claude Code's own messaging, and one another session sends it, mid-turn or as a prompt, each in a full-width bubble saying who sent it or to whom. A message from another session is written by an external agent, never by the user.
- A line typed to the agent is never longer than one line holds, a failing check tells the agent only the end of its output, and a piece of a typed line that reaches the agent is the journal's, never taken for the user's words.
- Each thought in the chat carries an Agent thought header.
- A paused task is named when a task closes, by a workflow on the canvas.
- `journal output read --tail` and the viewer's transcript read only as far as they need, so a long output or transcript no longer costs a whole read each time.
- The version 3 notice says plainly that it copies your version 3 data into version 4.

## 4.4.3

- On a Mac the installer installs Python 3.14 from python.org's own installer, which needs no Xcode; Homebrew builds Python from source on a macOS it no longer has packages for, and failed there on an older Xcode. uv is still used first where it is installed.
- `journal update` installs the newest release of this major version as Install update does and restarts the journal on it; `journal update check` says whether one is out.
- Claude Code's "Switch model?" question is answered while a busy spinner still counts above it; the question read from the screen stops at the line drawn above the menu.
- Closing the terminal window an agent runs in no longer leaves a fault in the supervisor's log.
- The Settings tabs stay in view while the page scrolls, and Updates and Record sit on the System tab; the tasks list in the rail scrolls; a file edit opened in the chat stays open after a tab switch.
- An accepted suggestion settles its card in whichever environment it was shown.

## 4.4.2

- Where git is missing, the installer offers to install it, with Homebrew or, on a Mac without it, the command line tools, as it does for Python 3.14.

## 4.4.1

- The journal runs on Python 3.14. The installer looks for it, records the one it found in .journal/python for every start of the journal, and where none is installed offers to install it with Homebrew or uv. 4.4.0 named a type it never imported, which Python 3.13 and older stop at, so the install failed and put the old journal back.
- An install over a journal numbered 2.x keeps it whole in .journal/version-3, as one numbered 3.x always was.
- The Terminal pane shows the commands the agent runs; the thinking line shows only a thought of the turn in progress.
- An answer to the journal's intro, an MCP sign-in or a worker's limit reaches the chat: those lines were never registered, so their answers were kept out as acknowledgements.

## 4.4.0

- An environment keeps one main agent session for each provider: a session that starts there ends the others of its provider. Installing, signing in to or removing an MCP server restarts only the session on screen, never an older one, whose conversation came back in its place and could end the launch.
- The journal's profiles ship as journal-researcher, journal-planner, journal-debugger, journal-plan-reviewer, journal-senior and journal-medior. At every start and setup every journal skill and journal profile is removed and written fresh; a project's own and a plugin's are never touched. A subagent dispatch names one of the project's profiles, or it is refused: general-purpose and the other generic agents are no profile.
- The session start briefing is the engine's own, said before any Session start workflow, worded and ordered as before.
- Every mark in the chat names the Show in chat switch that hides it, and the menu has a switch for every kind: searches, agent stuck, worktrees, checks, questions, workflow notes, menus, suggestions, phones and the journal's own faults among the new. A fact's or reminder's whisper follows its own switch.
- The plugins' own pages are back in the sidebar, under Project.
- The journal's record is a rolling log of its newest 10,000 entries (the setting record.kept), trimmed as each is written; messages and every other row of the project stay. The database runs with auto-vacuum, switched on once at the first start, so a trimmed record gives its space back.
- Commands that end in the background are named together in one line once the agent is quiet, instead of a line each mid-turn.
- A task closed by a commit names a paused task at once.
- Reads that ask a server outside the journal, the tunnel's cause and answer, are no longer judged against the request budget.
- Closing words of fewer than eight words are never taken for a repeated reply.
- The README says what the journal is and how to install it.

## 4.3.0

- Workflows are built from parts you can see. Whatever a workflow remembers it keeps in values it names and sets with steps on its canvas: counts (Set a count to zero, Start a count at zero once, Add one to a count, Has a count reached N?, Is a count at a multiple of N?) and times (Note the time, Forget a noted time, Has N passed since a noted time?, Was a time noted?). Each environment keeps its own, and a workflow never reads another's.
- Every shipped workflow is drawn from these parts, typed the agent what it did before: the quiet clocks note their time on the move that starts the wait and on the agent's own events, and the cadences count their own tool uses, writes and lines. No check keeps a clock or works out a count out of sight any more.
- The ask about a task blocked on something outside speaks after 45 minutes of quiet; at an hour it never spoke, since an hour of quiet ends the session first.
- While the agent waits, the next task is named once for the wait, not after every turn.
- A workflow holds a trigger for each event it needs, with its own place in each event's run order, and is listed under each of them, marked with the others. New triggers: Await, Command moved to the background, Background command ended, Commit made and Journal line said. New checks: a task just taken in hand, paused or blocked, the agent's reply, a message typed in the terminal, an open question, a plan followed, a tool held already, and how many commands run in the background.
- The workflows page shows each environment's values, picked in its bar, with when each was set and by which step; the run order changes in a mode of its own, with a ghost where the workflow will land; a run names the event that started it.
- The upgrade, for your own workflows: one that names Has the agent been quiet for N?, Is the log older than N? or Has a command run in the background longer than N?, or a count the journal used to read from its record (edits, uses, owed, namings, lines), is turned off at the upgrade, its title saying which, for you to draw again from counts and times; a shipped workflow you edited is treated the same. A clock running in a session goes on across the upgrade; a cadence starts its count afresh.
- Suggestions: a while after the journal starts (15 minutes) and then hourly (both settings under Suggestions), the journal looks for something worth suggesting and shows each as a card in the chat, answered once and never suggested again. The first: Code Commandments installed in the project as a package, with hooks of its own, is suggested as the journal's plugin at its latest release; accepting opens the Plugins page with its install ready to check.
- A line naming a list or a count that changes is held by its kind inside its window: the commands still running, the workers' reports waiting, the awaited check and the blocked task no longer come again each time their list or minutes change, and the blocked ask comes at most every 45 minutes instead of on every tick.
- A message is answered once. A second reply from the agent to a message it already answered, by command or by a typed reply tag, is refused once and named back, and goes out with --confirm; closing words that say again what a reply sent in the same turn said stay out of the chat, and the agent is told.
- Memory and storage: a thread that ends without releasing its database connection gives it back; a plugin's hearing after the reply is skipped once the journal's deferred work is 500 pieces behind, and the server's log says so; a tool's response is stored cut to 4000 characters a text; a live transcript in the viewer holds its newest thousand turns.
- A slow request that named no environment is marked in the live agent's environment instead of failing in its report.
- Skills read at once each stay paid: four read together no longer leave three owed.
- journal chart try takes --since name=seconds; journal chart show prints each environment's values; journal doc update writes a document anew from a file.

## 4.2.5

- A message always reaches an idle agent. The agent a supervisor runs is no longer taken for gone after an hour without a hook, which had left it ended and every message after that untyped; only a session no supervisor runs, a terminal closed without its end hook, is still ended after an hour.

## 4.2.4

- The most subagents at once counts only those already running: the one being started is no longer counted among them, so four running and a fifth pass a most of five.

## 4.2.3

- A question's options are each their own quoted argument, `--options "first" "second"`, so a comma inside a choice stays in it; one option holding a comma is refused as the old comma list, and the options asked are printed back numbered.
- A plan's next task is named once: closing another of its tasks beside the one in hand no longer names it again.
- The Code page's file tree shows the project again; since 4.2.0 its root listed nothing.

## 4.2.2

- A link is suggested as a pin only from what a shell command printed; a file edit or read no longer suggests every link in the file.
- Two skill files read at once both count as read; one of the pair was sometimes lost, so a stop was held for a skill already read.
- Pausing the agent is no longer a setting: the pause button is always there.
- Slow requests are reported, and shown on the settings page, only in the journal's own checkout.

## 4.2.1

- A message opened in the side panel is titled by its first line, cut after a whole word at 80 characters, with the whole text below it.

## 4.2.0

- The phone is back. Click the phone in the top bar, scan the code or type the short code on the phone, and the journal opens on it through the tunnel, installable as an app. The phone is the viewer itself, sized for a finger: the chat, Home, tasks, plans, questions and every row, without the pages that configure the journal.
- A paired phone is known by a key in a cookie its pages cannot read, lasting the 1, 7 or 30 days chosen; a code pairs once, runs out after ten minutes and is voided by ten wrong tries; one phone at a time, disconnected from the computer or from itself.
- A phone acts as itself and its words are yours. It reads everything but secrets and changes only what the app does: talking to the agent, answering, approving and following plans, tasks, comments and dumps, pausing the agent. Settings, plugins, MCP servers, secrets, the tunnel and workflows stay on the computer.
- The phone is told by a push when a question or a plan waits for you; the lock screen says only how many things wait.
- A phone paired under version 3 is told it was paired with an earlier version and pairs once more.
- A question is answered once: a second answer, from the computer or the phone, is refused.

## 4.1.9

- An agent that works again is no longer waiting: a tool use of its own ends a wait on a question or on a worker, as it already ended a wait on something outside, so the status bar never stays on Waiting while the agent works.
- A command that only reads the project's own code runs as written, pipes and all, and answers at once; other commands still lose a trailing | tail, since their whole output is kept.
- journal output read needs a flag naming the part (--tail, --head, --grep, --lines, --reader), --summary for how it ended or --all for every line; the line that names a kept output teaches the flags on the first of every 25 and is short the rest of the time.

## 4.1.8

- Resetting a shipped workflow puts it back at its shipped place in the run order too, an Always one included; a shipped workflow's place comes from the shipped table alone, so drawing it and resetting it agree.

## 4.1.7

- Every shipped workflow checks what it acts on itself: the checkpoint wait checks auto mode is off, the carry-on and the log ask check a task is in hand, and none counts on an earlier one stopping the walk.
- Run no later workflows is now Stop the later workflows, and the note about it says plainly what does not run.
- The state of an agent waiting on something it named with journal await is called Waiting.

## 4.1.6

- The MCP page shows every server as the last check found it as soon as it opens: the first look starts the check, with skeleton rows until it lands, and the check is kept for an hour; adding or removing a server checks again, and Check all is now Refresh.

## 4.1.5

- The Resources page groups its pages under This environment and Whole project, as their rows are kept.
- The documents list's date heading sticks flush under the search bar, so no row shows above it.
- A run of the viewer's tests marks itself, so the journal does not report requests as slow while it runs.

## 4.1.4

- A setting's help says only what it does, in plain words; a workflow that uses the setting shows under it as a link that opens that workflow.

## 4.1.3

- The sharing dialog opens at once: tunler's version and domains are kept for an hour instead of asked on every look, and a tunler command that only reads no longer asks tunler's status again; a login, an update or a release asks again at once.

## 4.1.2

- The settings page shows a model setting as a model picker, not an empty bar, and a setting's help names the workflow that reads it, never a node's number or a claim that nothing reads it.

## 4.1.1

- A plan in review shows its reviewers still out as they come back: the plan keeps the count itself, so the chat card and the plan page no longer say a reviewer is reading after it has reported.

## 4.1.0

Worktrees work as they did in version 3.

- `journal claude -w NAME` makes or reuses `.claude/worktrees/NAME` on the branch `worktree-NAME`, with the project's journal, skills and hooks linked in where git does not see them, and runs the agent there in the environment NAME; a bare `-w` takes the chosen environment's name. Claude Code never sees the flag, so it never removes the worktree.
- A worktree's last commit is kept under `refs/journal/worktrees/NAME`, so a worktree whose folder or branch went is made again from it.
- A hook or a `journal` command run inside a worktree works its environment; a conversation resumed runs where it last ran; the launcher's menu and the viewer's sidebar name a worktree's branch.
- A worker's worktree is cut from the working tip, or the dispatch is refused in plain words. Its merge never touches your uncommitted work, rebases a branch behind the tip and names conflicts. The agent is kept out of a worker's worktree, and a worker's report names the files it changed.
- A done worker's worktree goes with its branch once nothing in it is uncommitted; deleting an environment takes its worktree only when its work is merged. A folder no worktree owns is moved aside, never deleted.
- A session in a worktree is marked with its branch in the chat, and a commit made there closes the task its trailer names when a merge lands it.
- A session start opens the viewer when no tab has it open, and says in the launch log what it did.
- A reminder whispered to the agent shows its words in the chat and opens its row.
- The About page shows this changelog, page by page, with the Update button.
- A launch from the terminal offers a newer release of the same major version on the boot screen before the journal starts: update now, or start as it is.
- An install that would go back to an earlier version says the record was written by the newer one, whose models the earlier one may not read, advises staying, and asks first.

## 4.0.5

- Every menu in an agent's terminal is answered as version 3 did: one with the cursor on an option is seen though the prompt box is drawn below it; a yes-or-no confirmation of what you just asked at the keyboard is confirmed; one the word rules cannot settle is answered from memory or by an independent Claude Code or Codex run once outside the project, and its pick is kept.

## 4.0.4

- A message from another session shows as that session's, by name, never as yours.
- Claude Code's cross-session notices, and any piece of a line the journal typed, are never taken for your words.
- The five-minute check on a command in the background names only the output's number.

## 4.0.3

- `journal claude -w` is the journal's own: the worktree is made, kept and shared with the project's journal and hooks.
- A worker's worktree is cut from the working tip, and its merge never touches your uncommitted work.
- Setup takes out version 3's hooks, which otherwise failed on every tool call.
- A command mark in the chat is one line, cut short.
- The journal's lines ask the agent to answer or react to a message, in a few words.

## 4.0.2

- A second reply with the same words to the same message is not sent again, and the agent is told so.

## 4.0.1

- `journal claude --worktree NAME` no longer hands the flag to Claude Code, which removed the worktree when it exited.

## 4.0.0

Version 4: the same journal, rebuilt simple. The supervisor is a thin process host that restarts every service and survives any fault in its own loop; workflows on a canvas carry the journal's conduct toward the agent; a version 3 journal is kept whole in `.journal/version-3` and brought across from the viewer.
