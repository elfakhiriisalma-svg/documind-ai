# The Git checklist

Run Git commands from the project folder, never from the whole Desktop.

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
git rev-parse --show-toplevel
git status
```

The root must end in `/CV`. This project has its own Git repository; the parent
Desktop repository belongs to a different project and must not be used here.

## Every update

```powershell
git status
git add .
git diff --cached --stat
git diff --cached --name-only
git commit -m "Describe the change"
git push
```

Review the selected files before committing. Keep `.env`, private keys,
`data/`, `uploads/`, `.venv/`, `web/node_modules/` and trained model artifacts
out of Git. `.env.example` contains placeholders and belongs in the repository.

| Command | Meaning |
|---|---|
| `status` | Inspect changes |
| `add` | Select changes for the next commit |
| `commit` | Save a version locally |
| `push` | Upload local commits to GitHub |
| `pull --ff-only` | Bring in remote commits without creating a merge |

If teammates have pushed changes, use `git pull --ff-only` with a clean working
tree before starting work. If it refuses, resolve the branch situation rather
than force-pushing. Check the destination with `git remote -v`.

Pushing source code does not deploy the application, publish a database, upload
private documents or supply the trained model. A new checkout needs its own
environment, PostgreSQL database, native OCR installation and locally trained model.
