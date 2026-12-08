# GH-600 Practice Exam site

96 practice questions for Microsoft GH-600 (Developing in Agentic AI Systems).

Open `site/index.html` directly, or serve the folder: `python -m http.server --directory site`.

## Regenerating the data
```
python tools/extract.py    # PDFs in Questions/ -> tools/raw.json + site/img/
python tools/build.py      # raw.json + hand-written data -> site/data/questions.json(.js)
python tools/validate.py   # sanity checks
```
- Drag-drop / hotspot answers are stored by hand in `tools/transcribed_*.json` (keyed by question id), because the PDFs only contain them as images.
- Explanations are in `tools/explanations_*.json`.
- Corrections of wrong PDF answers go in `tools/answer_overrides.json`; the site labels those questions and shows the PDF's solution. Each entry needs a `reason` (and optionally a `url`), plus `"answer": ["D"]` for multiple choice or `"rows": {"1": "No"}` (row index from 0) for match / hotspot rows, or `"blanks": {"1": "value"}` (blank index from 0) for fill-in-the-blank code. Update the question's explanation to match.
- `tools/disputed_answers.md` lists the corrected and still-doubtful answers.

These hand-written files and the PDFs are gitignored (not in the repo), so keep your own backup.

## Login / encryption
The deployed site ships `site/data/questions.enc.json` (AES-256-GCM, key from username + password via PBKDF2) and decrypts it in the browser.
The unencrypted copy (`site/data/questions.json` and `questions.local.js`) is gitignored and stays on your machine;
when `questions.local.js` exists, the site opens without a login.
```
python tools/build.py      # regenerate the unencrypted data
python tools/encrypt.py    # prompts for username/password -> site/data/questions.enc.json
```
Commit `questions.enc.json` and push. Username is case-insensitive. The images in `site/img/` are not encrypted.

Practice mode can be limited to chosen topics (checkboxes on the home screen); each topic selection remembers its own position for Resume. Exam mode draws from all questions.
