# Volkano AI

Fieldwork is a local research workspace for planning, running and comparing Indian D2C customer interviews.

Double-click **Start Fieldwork.command** on macOS or run `python3 server.py --open` with Python 3.10+. No package install is needed. The app runs on [this Mac](http://127.0.0.1:8765/) and saves changes automatically.

## Five-minute demo

1. Open **Protein bars at work**. Edit the guide or preview a question. A reply about a free office pantry prompts a question about what happens when the bars run out.
2. Choose **Find respondents**. Check geography, income, age and groups. The fictional panel is separate from Crustdata search.
3. Choose **Launch research → Simulation + volunteer**. **Finish batch** accelerates the rehearsal. In **Reviews**, open the source interview that prompted the comparison of free access with personal purchases.
4. Use **Try interview** for an opt-in volunteer on this Mac. Switch between **Volunteer** and **Simulation** to show the separate counts. Open **View report** to inspect quotes and use **Ask your research**.
5. In **Context & AI**, create a linked study. A linked study starts with zero responses.

For a new prompt try “Why do Pune cyclists buy helmets in stores instead of ordering online? Interview 12 people.” Wait for the Codex draft to replace the local starting guide. The installed, signed-in Codex CLI handles study design, refinements and optional analysis. Set `FIELDWORK_OFFLINE=1` to disable Codex. Local rules handle form branching, quality checks, theme counts and batch decisions. The simulator reuses fictional scripts. Its results are only for rehearsing the workflow.

## Connections and data

**Crustdata → Connect** accepts a session-only key. Alternatively set `CRUSTDATA_API_KEY` before launch. **Search Crustdata** explicitly requests 1–10 professional profiles with [Person Search](https://docs.crustdata.com/person-docs/search/reference). It can consume credits. Screen for buying behaviour and income separately. No invitation, message or call is sent.

The local, unencrypted `data/fieldwork.csv` holds append-only events, including prompts, profiles, answers, edits and decisions. Avoid sensitive information. Codex receives the research brief and brand context for design, and selected answer excerpts for analysis. Preview answers are unsaved. The server binds to loopback only. This is a single-user demo.

Use `python3 server.py --empty --csv data/blank.csv --port 8766` for a separate blank workspace. Run `python3 -m unittest discover -s tests -v` for disposable integration checks. Tests use provider fixtures.
