# Beckmark Health PWA v7

This frontend connects to the Phase 3.1 FastAPI backend.

## Main changes

- Simplified nurse screen with one ordered-work form and one save button
- Automatic return to the assigned doctor after all approved results are saved
- Collapsed extra-test approval request
- Automatic pharmacy waiting queue
- Correct completed status when unresolved medicine is assigned to external purchase

Run from this folder:

```powershell
.\scripts\start.ps1
```

Open `http://127.0.0.1:5500/index.html`.
