# Navigation and screen-by-screen redesign plan (implemented in v0.5)

```
Home
MAIN      My PC ▾  (Processor · Video Card · Memory · Storage · Network)
CHANGES   What Changed [badge] · Timeline · Investigate
ARCHIVE   History ▾ (Health · Boot · Software · Services · Startup · Drivers · Network Config · Security · Snapshots) · Reports
APP       Diagnostics · Settings
```
Groups open their own page *and* expand; the chevron only toggles. Header search (Ctrl+K) with live suggestions; back button and Alt+Left.

| Journey | Screen(s) | Redesign |
|---|---|---|
| Dashboard | Home | async stats; first-run CTA (snapshot / start monitor); live tiles only sample what is visible |
| System overview | My PC + 5 detail pages | demand-driven sensors, top-process table (CPU/RAM), honest "not available" instead of invented values |
| Timeline & history | Timeline, History hub | virtualised list + detail pane, activity strip, filters, custom range |
| Changes & comparisons | What Changed, Snapshots → Compare | severity buckets, NEW markers, mark reviewed; compare any two snapshots off-thread |
| Investigation | Investigate | problem cards, quick times, suspects with score rings and reasons, chart/before-after/behaviour, async export |
| Applications / Services / Drivers / Startup | Master-detail browsers | model/view table, instant search/sort, history loads async; Startup has confirm + undo, off-thread |
| Network | Network Config + My Network | adapters, IP/DNS/proxy history |
| Security | **Security (new)** | UAC, firewall profiles, Defender policy, RDP + environment variables; "needs attention" filter |
| System health | Health History, Boot History | charts with change markers; boot log permission explained |
| Storage | Health History + My Storage | growth sentence + attribution to installs |
| Reports & exports | Reports | open / show in folder / remove; export runs off-thread |
| Settings | Settings | 6 tabs, every control live and confirmed by a toast |
| Diagnostics | **Diagnostics (new)** | run self-check, results table, JSON export |
