# Portfolio Site (GitHub Pages)

Static **HTML + CSS only** — no build step, no JavaScript, no dependencies.

## Files

| File | Purpose |
|---|---|
| `index.html` | Single-page portfolio: hero, ETL pipeline section, two project cards, reliability principles, skills, contact. |
| `styles.css` | Modern data-engineering theme (deep navy + mint), responsive down to mobile. |
| `assets/cv.pdf` | The CV, linked from the hero and footer. |

## Publish on GitHub Pages

In the repository:

```
Settings → Pages → Build and deployment
  Source: Deploy from a branch
  Branch: main  /  (root)
  Save
```

Live URL:
```
https://deibrahim.github.io/Saudi-World-Cup-2034-AI-Data-Quality/
```

## How the two projects are linked

| Card | Destination |
|---|---|
| Saudi World Cup 2034 | https://github.com/DEibrahim/Saudi-World-Cup-2034-AI-Data-Quality (this repo) |
| Personal Data Lakehouse | https://github.com/DEibrahim/personal-data-lakehouse |

All numbers in the cards come from real runs (37 tests, 31 DQ rules, 13 widget dashboard, 335 historical matches). No invented metrics.

## Local preview

```powershell
python -m http.server 8000 --directory D:\OpenCode\DataEngineerAi\site
```

Then open `http://localhost:8000`.
