# User manual — CAPA demo program

**Status: DRAFT.** This manual was generated automatically with
Claude (Anthropic). It is written from the Streamlit screens as they are in the code (spec
`ui-acceptance-fixes` and later). The screenshots come from the 2026-12-09 demo recording. Any
screenshot still missing is marked `[Screenshot pending: …]`.

## 1. What this program is

This is a demonstration of a CAPA (corrective and preventive action) workflow for a medical device
company. A quality event comes in, is triaged, and, if needed, becomes a CAPA that moves through six
sections to closure. Every decision is taken by a person, and each approval step is signed by one. The AI agents only **propose**:
they draft text and suggest scores, and a person reads the proposal and decides whether to use it.

All names, products, hospitals and records are invented. The demo runs on a local database.

## 2. Before you start

### 2.0 Install (once)

You need:

- **Python 3.12** (exactly 3.12; the project requires `>=3.12,<3.13`).
- **uv**, the tool that creates the project's environment. Install it from https://docs.astral.sh/uv/ or with Homebrew (`brew install uv`).
- A copy of the repository on your Mac (the folder that contains `pyproject.toml`, `uv.lock` and `scripts/`). To go to it in Terminal, type `cd `, drag the folder into the Terminal window, and press Enter.

Then, from the repository folder, run:

```bash
uv sync --locked
```

This creates the `.venv` folder with the exact library versions in `uv.lock`. It needs no key and costs nothing. Run it again only after the project changes its dependencies.

Two rules for every start:

- **Run from the repository folder.** The start script uses paths relative to it, so it fails from any other folder.
- **Data is stored in `data/`.** The demo database is `data/ui-demo.sqlite3`. The file is created when the first record is saved, not when the program starts. The `data/` folder is not part of the repository and is never committed. To use another database file, start the program with `CAPA_UI_DB="/path/to/demo.sqlite3" scripts/run_ui`.

Start the program from the repository root:

```bash
scripts/run_ui
```

Then open the address Streamlit prints in the terminal (normally `http://127.0.0.1:8501`).

The program runs inside that Terminal window:

- **Reloading the browser page** changes nothing; the program keeps running and the data stays.
- **Stopping the program:** press Ctrl+C in that Terminal window. Closing the window also stops it.
- **Restarting** (for example, after changing the API key): stop the program, then start it again with `scripts/run_ui`.
- **Data** stays in the database file between runs, so records are still there when you start again.

The left sidebar has two controls and a status note:

- **Demo user**: the person you are acting as. The program has no login; you switch user from this list.
- **Page**: *Dashboard* (called "Records" in the code), *New event*, or *Record*.
- A grey note under them: either "Agent calls cost money: each one asks for confirmation" (an API key is
  set, so live agents are available) or "Live agents not available: no API key" (only the recorded answers
  work).

### 2.1 Turn on live agents (optional)

The program works without this step: the recorded answers for the two demo stories are still there. Live agents need a key for the Anthropic API. Each real call is paid, so do these steps only when you want live calls.

1. **Account and billing.** Create an account in the Anthropic Console and turn on billing. The API is paid per use.
2. **Spending limit.** Before the first use, set a monthly spending limit in the Console (for example 20 or 30 USD). This limits what a leaked or misused key can cost.
3. **Create the key.** In the Console, create an API key. It is shown only once: store it somewhere safe. Never paste it into a chat, a file in the repository, or a commit.
4. **Set the key for the session and start the program.** In a Terminal window, from the repository folder, run:

   ```bash
   read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY
   scripts/run_ui
   ```

   The first line waits for you to paste the key. Nothing is shown while you type or paste it, then press Enter. The key is not written to the shell history or to any file. The variable lasts only while that Terminal window is open; set it again the next time. If the window stays open after you stop the program, run `unset ANTHROPIC_API_KEY`.

5. **Terminal of the Claude desktop app.** That Terminal carries two variables that can make real calls fail. Use this single line instead of step 4. It asks for the key first, then starts the program without the two variables:

   ```bash
   read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY && env -u ANTHROPIC_BASE_URL -u ANTHROPIC_AUTH_TOKEN scripts/run_ui
   ```

6. **Check.** With the key set, the record page shows the **Ask ... agent** buttons. Pressing them only prepares a call and costs nothing. A call is sent only when you press **Confirm: make one real call**.

**Do not type real patient, personal or confidential data.** When you confirm a call, the record's text is sent to Anthropic.

The model is fixed in the project configuration (`capa/agents.toml`, currently `claude-opus-5-5`). Changing it is a separate change that needs its own evaluation run.

### Demo users

| Name | Role | What this person can do |
|---|---|---|
| Ana Ruiz | QAM (quality assurance manager) | Receive events, triage them, approve sections of CAPAs she opened, approve closure, cancel a CAPA |
| Ben Okafor | Section author (when assigned) | Write the sections assigned to him and sign his own approval |
| Carmen Vidal | HOQ (head of quality) | Approve a section when the QAM wrote it, and co-sign the steps that need head-of-quality authority |
| David Chen | Section author (when assigned) | Write the sections assigned to him and sign his own approval |
| Elena Rossi | Viewer | Read records; she can act only if she is assigned as the owner of a CAPA |

Roles are the demo users' roles in the program. Who owns a CAPA and who writes each section depends on how it was assigned when the CAPA was opened. A section's author is its owner unless someone else was assigned.

Switch the **Demo user** to act as someone else. The dashboard always shows what is waiting for the
selected user.

![Switching the demo user](screenshots/10-switch-demo-user.jpg)

## 3. Dashboard

The dashboard (*Page → Dashboard*) has two parts:

- **Waiting for you** lists the records where the selected user has an action to take, with the
  state and the actions allowed. If nothing is waiting: "Nothing is waiting for you."
- **All records** is a table of every event and CAPA with its state and risk class.

The *Record* page has a dropdown listing every record: events as `QE-…` and CAPAs as `CAPA-…`. Choose one to open it.

`[Screenshot pending: dashboard with "Waiting for you" and "All records"]`

## 4. Start a CAPA from an event

### 4.1 Enter a new event

The examples in this section and in section 5 use a fictitious complaint about an infusion pump. It was typed by hand during the acceptance run of 2026-12-09. The name of the hospital, the product and the people are invented.

1. Choose *Page → New event*. Only a user with the QAM role can receive an event (Ana Ruiz in the demo).
2. Fill in the form: **Source** (complaint, ncr, audit_finding, maude_report or trend_signal),
   **Received on**, **Product**, **Lot** (optional) and **Description**.
3. Press **Receive event**. The event is saved and the page stays on *New event*. Choose *Page → Record* and pick the event from the dropdown.

![New event form](screenshots/01-new-event-form.jpg)

### 4.2 Start a prepared story

The *New event* page also lists the demo stories. Each one is a complete, fictitious case:

- **S1 — Free flow when the pump door opens** (high risk; goes from event to closed CAPA).
- **S2 — Display flicker while charging** (low risk; ends as a correction only, with no CAPA).

Press **Start this story**. It creates the event with the story's details. The story also supplies prepared drafts and recorded answers, but you move the record through each state yourself. If the story was already started, the program warns you and shows the event it was started as. Tick **Start it again anyway** only if you want a second copy.

![Demo stories on the New event page](screenshots/02-demo-stories.jpg)

## 5. Work a record

Open a record from *Page → Record* and choose it in the **Record** dropdown. The page shows, among other things, in this order:

1. **Where you are**: the current state and what happens next.
2. **Record**: the record's id, state and risk class, and for an event its details.
3. **Recorded agent answer** and **Live agent proposal** (see section 6).
4. **Current section** (CAPA only), when it is your turn to write it.
5. **Decide**: the action menu.
6. **History**: every step taken on this record, with the reason given.

### 5.1 Triage an event

An event starts in **Triage review**. In the **Decide** menu, the QAM chooses one of:

- *No action: close the event*
- *Correction only, no CAPA*
- *Duplicate of an existing CAPA*
- *Open a CAPA*

Before signing, the program asks for the triage fields, such as potential severity, exposure,
occurrence, direct process and repeat finding. A triage with the recorded scores is marked
"Triaged under rev 0.14"; an older one is marked "Triaged under rev 0.13, no scores."

Choosing an action shows **Signatures needed**. Pick the signer if the list asks for one, then press
the button for the action (for example **Sign triage decision**).

![Decide menu on an event in Triage review](screenshots/04-event-decide-menu.jpg)

### 5.2 Write a CAPA section

A CAPA has six sections, shown in the state line as "Section 1 of 6" to "Section 6 of 6": Problem and
risk, Containment, Investigation, Action plan, Implementation and Effectiveness.

1. Log in as the **section author** of the current section (Ben Okafor or David Chen, as assigned).
   Only that author sees the **Current section** form.
2. Fill in the fields. If the section has a prepared draft, press **Use the prepared draft** first.
   For Problem and risk, the scores come from the signed triage.
3. Type a **Reason** (required) and press **Save draft**. Save draft updates the open revision of the section.
   Nothing is signed yet.
4. Switch to the approver. For a section written by someone else, the approver is the QAM who opened the CAPA (Ana Ruiz in the demo). If that QAM wrote the section, the approver is the HOQ (Carmen Vidal). In **Decide**, choose **Approve this section** (or **Return this section to its author, with a comment**). The program asks for the signatures the
   section needs.

To read a section that is not the current one, choose it in the **Section to view** box in the sidebar.
The page then shows it read-only.

![Current section form](screenshots/07-section-form.jpg)

![Draft saved to the open revision](screenshots/08-draft-saved.jpg)

![Save refused until a Reason is given](screenshots/09-reason-required.jpg)

![Decide menu on a CAPA section, with the download buttons above it](screenshots/13-decide-and-export.jpg)

### 5.3 Other steps

- **Effectiveness**: the CAPA's owner or QAM starts the review, with a trigger. Then the approver either approves that the actions were effective, or records that they were not, with a result and a reason (the CAPA goes back to investigation).
- **Closure**: the CAPA's owner or QAM submits it for closure approval. The QAM who opened the CAPA then approves closure, or returns it to a section with a comment. The same QAM can cancel the CAPA.
- **Return**: *Return to a section, with a comment* sends the CAPA back to an earlier section, with a comment. *Return this section to its author, with a comment* sends one section back to its author.

### 5.4 Checks not yet automated

Some SOP checks are not automated in the demo yet. When an action has such checks, the **Decide** area
shows an expander "Checks not yet automated: check them by hand". Read them and check them yourself
before signing.

## 6. Agents

Three agents propose; none of them decides. Each one appears only at its own stage of the case:

- **Triage agent**: in *Triage review* (an event). It proposes a severity score and a recommended action.
- **RCA agent**: in *Investigation* (a CAPA). It proposes hypotheses about the cause.
- **Review agent**: in *Closure review* (a CAPA). It looks for gaps in the file and lists them.

The program has two sources of agent proposals:

- **Recorded agent answer**: the answers recorded once from the real agents on the demo stories. They
  exist only for the two demo stories, at the stages they cover. They cost nothing and give the same result every time.
- **Live agent proposal**: a real call to the agent (triage, RCA or review). Press
  **Ask the triage agent** (or the RCA or review agent). The program then shows the size of the input,
  the estimated cost (about 0.05 USD for triage, 0.15 USD for RCA, 0.13 USD for review) and two buttons:
  **Confirm: make one real call** or **Cancel**. Nothing is sent until you confirm. Each confirmation
  makes one call only.

When the program shows "Live agents not available: no API key", only the recorded answers are available.

![Gaps listed by the review agent](screenshots/14-review-agent-gaps.jpg)

### 6.1 How a real call starts

A real call takes three steps, and only the last one sends anything:

1. Press **Ask the triage agent** (or the RCA or review agent). The program prepares the text it would send. It sends nothing yet, and shows the size of the input and the estimated cost.
2. Press **Confirm: make one real call** to send one call, or **Cancel** to stop.
3. Just before sending, the program checks that the record has not changed since step 1. If it has, the call is refused and nothing is sent.

The button appears only when an API key is set on the machine. Without it, the program shows "Live agents not available: no API key" and only the recorded answers remain.

Each proposal is stored in the record's history, with the model and the prompt version that produced it (currently `claude-opus-5-5`, prompt version 2). A proposal does not change the state of the record. A person still has to read it and sign.

Some records never call an agent:

- The recorded answers for the demo stories (S1, S2) were saved in advance. They make no call.
- The triage agent does not assess trend signals.
- The review agent warns that the CAPA file has no complaint, MDR or NC record numbers, because the system does not store them yet.

A proposal is never applied for you. Copy what you need into the form, check it, and sign it yourself.
Earlier proposals stay listed under **Earlier proposals** so you can compare them.

![Live agent proposal](screenshots/03-triage-agent-proposal.jpg)

_Screenshot pending: the confirmation step (**Confirm: make one real call** / **Cancel**) does not appear in the recording._

## 7. Export a CAPA

On a CAPA record, below the section form, press:

- **Download JSON**: the full data of the CAPA, for machines and audit trails.
- **Download HTML**: a readable page of the same data, to print or share.

The file name is the record id, for example `CAPA-0001.html`.

## 8. Limits of the demo

- No login: anyone can pick any demo user from the list.
- Co-signatures are simulated: in real use each person signs from their own screen.
- Data is fictitious and stored locally; it is not a record of real products.
- Do not enter real patient, personal or confidential data: live calls send the record's text to Anthropic.
- Some checks are done by hand (section 5.4).
- Live agent calls cost money and need an API key set on the machine.
