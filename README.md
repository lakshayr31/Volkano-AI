# Volkano AI

Fieldwork is a local research workspace for planning, running and comparing Indian D2C customer interviews.

Double-click **Start Fieldwork.command** on macOS or run `python3 server.py --open` with Python 3.10+. No package install is needed. The app runs on [this Mac](http://127.0.0.1:8765/) and saves changes automatically.

## Five-minute demo

1. Open **Protein bars at work**. Edit the guide or preview a question. A reply about a free office pantry prompts a question about what happens when the bars run out.
2. Choose **Find respondents**. Check geography, income, age and groups. The fictional panel is separate from Crustdata search.
3. Choose **Launch research → Simulation + volunteer**. **Finish batch** accelerates the rehearsal. In **Reviews**, open the source interview that prompted the comparison of free access with personal purchases.
4. Use **Add volunteer** for an opt-in volunteer on this Mac. Switch between **Volunteer** and **Simulation** to show the separate counts. Open **View report** to inspect quotes and use **Ask your research**.
5. In **Context & AI**, create a linked study. A linked study starts with zero responses.

For a new prompt try “Why do Pune cyclists buy helmets in stores instead of ordering online? Interview 12 people.” Answer the brief in chat or choose **Create methodology** to finish early. The guide appears only when the draft is ready. Edit hypotheses and questions, review the plan, then choose which suggested changes to apply. The installed, signed-in Codex CLI handles study design, refinements and optional analysis. Set `FIELDWORK_OFFLINE=1` to disable Codex. Local rules handle form branching, quality checks, theme counts and batch decisions. The simulator reuses fictional scripts. Its results are only for rehearsing the workflow.

## Connections and data

### Hypotheses and director reviews

When a batch finishes, Codex compares the usable answers with each hypothesis. For earlier studies, open **Live → Hypotheses → Analyse hypotheses** or use the same action in **Report**. Fieldwork sends the hypothesis text and redacted answer turns in groups of the configured batch size. Results are cached in the local CSV. Refreshing the page never starts a job.

Choose a count to inspect the interviews. Support, against and mixed require an exact quote. Inconclusive means the answer did not settle the question. Pending answers have no verified classification yet. Repeated fictional scripts do not provide independent evidence. Use **Ask director** to see findings, gaps, a next step and interview links.

### ElevenLabs voice and shared cohort findings

Use [the agent setup prompt](docs/elevenlabs.md) before the first call. In a running volunteer or mixed study, open **Volunteer → Interviews by cohort**. Use **Start voice** for an interview on the server computer. The pinned ElevenLabs browser SDK loads from jsDelivr after consent. Allow microphone access, speak, then choose **Finish and submit**. Closing the tab without submitting loses the local transcript. Only the transcript is sent to Fieldwork. ElevenLabs handles audio under the agent's own retention settings.

Use **Copy voice link** for remote participants. The URL includes the guide, study title, cohort details and themes as plain text. Use only participant-safe material. Copy new links as insights change. The original generic agent link lacks the study code. It cannot route a response to a cohort. **Copy Telegram link** routes chat responses to the same cohort when Telegram is enabled.

For remote import, add a restricted conversation-read key as `ELEVENLABS_API_KEY` in the ignored `telegram-demo/.env` file. No restart is needed. The server checks every 90 seconds or when you choose **Sync voice**. The check reads up to 250 recent calls for this agent since the earliest running volunteer launch. It imports tagged completed calls for running studies with a clear first affirmative response and a subsequent answer. It skips local calls, untagged calls and explicit stop commands. Use a dedicated agent. A remote URL can be edited, so confirm the cohort and participation in review. Local calls work without this key for a public agent.

Select **Review voice** and verify consent, cohort, completeness and duplicates before including a voice transcript. Approved answers feed Volunteer results and cohort themes alongside usable Telegram and web sessions. Only aggregate themes from the same cohort are passed to new interviews. Simulation is excluded. A conversation ID prevents repeated imports. People using two channels cannot be matched automatically.

### Telegram volunteer interviews

For manual outreach, add a Telegram contact to the audience. Open the chat yourself and use **Add volunteer** for the opt-in interview. Saving the contact sends no message. To enable the automated bot, follow these steps.


1. Set `TELEGRAM_BOT_TOKEN` in the environment or copy `telegram-demo/.env.example` to `telegram-demo/.env` and fill in the token for @volcanointerviewbot. Never commit the token.
2. Close any existing Fieldwork server and other pollers for this bot. On Windows double-click **Start Telegram.cmd**. Otherwise run `python3 server.py --telegram --open`. Leave the process running. Without the flag Telegram stays off.
3. Launch a volunteer or mixed study. Open **Telegram interview** on its results screen or copy that link to share with a volunteer. A plain /start works when exactly one volunteer study is running. Anyone with the link can participate.
4. Press Start, read the notice and reply Yes or No. Reply in text, /skip an optional question, /resume the current question or /stop to withdraw. One active interview per chat is supported. A participant who has not consented yet must reopen the link after a restart.
5. Look in Volunteer results for the transcript. After consent, Telegram can use Codex to generate one optional follow-up per guide question from the study and up to six recent turns. Local rules take over if the model fails or FIELDWORK_OFFLINE=1. Prior replies remain in the local CSV after withdrawal. Chat IDs are replaced with a keyed digest. Rotating the bot token changes this digest, so rotate before starting a study.

The worker uses long polling and calls the same Python function as the loopback-only JSON endpoint `POST /api/interview/respond`. No webhook, Node process or separate backend is needed. Keep the local server private. For a test client use a stable opaque session key, a unique integer update ID per message and the study ID from the link.

```json
{"channel":"telegram","session_id":"demo-chat","update_id":1,"invite_code":"STUDY_ID","consent":true,"response":null}
```

For the next turn send `{"channel":"telegram","session_id":"demo-chat","update_id":2,"response":"The office pantry was empty."}`. For commands replace response with action set to `skip`, `resume` or `stop`. A successful response includes `next_question`, `can_skip`, `interview_complete` and `stopped`. Replaying a saved update returns the session's current result without storing another answer.

### Other connections

### Crustdata

Open **Crustdata → Connect**, paste your key, select **Save on this Mac** and click **Connect**. Fieldwork saves it in plain text in the project’s Git-ignored `.env` with owner-only file permissions. The main app and tutorial both use it. Leaving the box unchecked sets a temporary override for that server session and keeps any previously saved key.

You can also edit `.env` next to `server.py` and set `CRUSTDATA_API_KEY=your_key_here`. Remove that line to forget the saved key. Exported `CRUSTDATA_API_KEY` or `CRUSTDATA_TOKEN` values take precedence at startup. Never share this file or upload it with your project.

**Search Crustdata** explicitly requests 1–100 professional profiles with [Person Search](https://docs.crustdata.com/person-docs/search/reference). It can consume credits. Screen for buying behaviour and income separately. No invitation, message or call is sent.

The local, unencrypted `data/fieldwork.csv` holds append-only events, including prompts, profiles, answers, edits and decisions. Avoid sensitive information. Codex receives the research brief and brand context for design, and selected answer excerpts for analysis. Preview answers are unsaved. The server binds to loopback only. This is a single-user demo.

Use `python3 server.py --empty --csv data/blank.csv --port 8766` for a separate blank workspace. Run `python3 -m unittest discover -s tests -v` for disposable integration checks. Tests use provider fixtures.

## Find and screen new people

Open **Audience** and choose one or more search strategies. Codex proposes three routes for each brief. If its output is incomplete or the CLI is offline, local rules generate the suggestions. The active card shows the reason for searching, a professional signal, a screening question and an editable query.

- **Core audience** starts with relevant roles and cities in India.
- **Category interest** uses professional profile terms as a proxy. This version does not search social posts.
- **Comparison** varies an observable attribute, such as employer size, to test an alternative explanation.

**Search Crustdata** splits the total profile limit across selected queries. A target of 30 across three strategies requests 10 profiles each. Duplicates or partial results can leave fewer unique profiles. Select multiple profiles or all filtered results to assign a proposed cohort together. Use search history and the strategy filter to compare sources. Results accumulate by person ID in each study. A prospect can match several searches without counting as an interview.

Select a profile to propose a cohort or request [People Enrichment](https://docs.crustdata.com/person-docs/enrichment/reference). Confirm one person at a time. An older profile without a professional URL needs one extra ID lookup, disclosed before confirmation. Both calls may use credits. Fieldwork caches matched and unmatched results across studies in this workspace. An interrupted request can still incur a charge. Check provider usage before retrying.

The profile shows available professional summaries, employment, education and skills. **Proposed cohorts** counts known and missing fields. It flags an employer, title or current industry when it accounts for at least 60% of at least three known values in a group. This is a recruitment prompt, not a population estimate. Ask respondents to self-report age, income, eligibility and actual purchases.

## Change recruitment after a batch

In **Live → Reviews**, open **Next cohort** on a supported finding. The source interview, proposed screener and two searches are linked. For example, free office snacks prompt a question about who paid. A volunteer review can request a single profile after confirmation. Simulation reviews show rehearsal suggestions only. The researcher chooses whether to change the next round.

## Tutorial and design notes

Run `python3 tutorial.py` from the repository root, then open [the tutorial](docs/tutorial.html) locally. First launch generates a separate fictional rehearsal and blank six-person pilot on port 8770. Later launches keep your local tutorial progress. No CSVs or credentials are included in Git.

- [How Fieldwork uses context, three pages](docs/ai-context.pdf) · [HTML](docs/ai-context.html) · [Extended version](docs/ai-context-detailed.html)
- [V1 brief](docs/v1-brief.html) · [Implementation plan](docs/v1-plan.html)
- [Agency concept](docs/research-agency.html) · [India recruitment options](docs/india-recruitment.html)

The planning documents describe early alternatives. The sections above describe the working app.

## V2 roadmap

Before designing the survey, use `/web/search/live` to collect public discussions, competitor reviews and category complaints. Ask Codex to suggest hypotheses and questions with source links. Keep published commentary separate from interview evidence. This step is planned and makes no requests today.
