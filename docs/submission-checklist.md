# Submission checklist

- [ ] Confirm the hackathon track/challenge ID and final submission fields.
- [ ] Run backend tests on the target machine: `cd backend; .\.venv\Scripts\python.exe -m pytest -q`.
- [ ] Run frontend tests and production build: `cd frontend; npm test; npm run build`.
- [ ] Start the app and check login, upload, analyse, decision detail, graph and audit verification.
- [ ] Run `python scripts/load_demo.py` and save its actual terminal output.
- [ ] Do not claim test counts or accuracy unless they were observed in this final build/run.
- [ ] Ensure `.env`, API keys, database files, uploads and user data are not in the submission archive/repository.
- [ ] Replace the default `SECRET_KEY`; do not use demo credentials for a public deployment.
- [ ] Add the repository URL, architecture, demo video/screenshots and README to the submission form.
- [ ] Submit before the portal deadline and save the confirmation page/email.
