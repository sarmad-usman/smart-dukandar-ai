# Deploy on Hugging Face (free Docker Space)

One Space serves both the API and the website. A Supabase database is required, because a free Space wipes its disk on every restart (SQLite data would be lost).

## 0. Prepare
1. Supabase project (supabase.com): Project Settings > Database > Connection string > **Session pooler**. Put your password in it. This is `DATABASE_URL`.
2. A Groq key (console.groq.com) and a Gemini key (aistudio.google.com).
3. `DUKANDAR_SECRET`: `python -c "import secrets;print(secrets.token_urlsafe(48))"`
4. Train the models: `cd backend && python -m ml.train` (or run `train_models.ipynb`). The files in `backend/ml/models/` go into the Space.

## 1. Account and Space
1. Create an account at huggingface.co.
2. New > Space. Name `smart-dukandar`, SDK **Docker**, template **Blank**, hardware CPU basic (free), visibility Private is recommended.
3. Space > Settings > Variables and secrets > New secret. Add:
   - `DATABASE_URL`
   - `DUKANDAR_SECRET`
   - `GROQ_API_KEY`
   - `GEMINI_API_KEY`
   - `DUKANDAR_CORS` (for example `https://<username>-smart-dukandar.hf.space`; add your Vercel URL after a comma if you use one)

## 2. Push the code
1. Create a **Write** access token at huggingface.co/settings/tokens.
2. From the project root (the folder with `Dockerfile`, `README.md`, `backend`, `frontend`):
```
git init
git branch -M main
git remote add space https://huggingface.co/spaces/<username>/smart-dukandar
git add Dockerfile README.md .dockerignore .gitignore backend frontend
git commit -m "Deploy"
git push space main --force
```
   When asked, enter your Hugging Face username and paste the token as the password.
3. What must be pushed: `Dockerfile`, `README.md` (with the YAML block at the top), `backend/` (including `ml/models/*.joblib`) and `frontend/` (source only). Never push `.env`, `*.db`, `node_modules` or `dist` (`.gitignore` and `.dockerignore` prevent this).
4. `Dockerfile` and `Dockerfile.hf` are identical. Hugging Face needs the name `Dockerfile`.

## 3. Build and first run
Watch Space > Logs > Build (3 to 6 minutes). When it says Running, open the link. To create the first admin and demo data on Supabase:
```
cd backend
set DATABASE_URL=<your supabase string>        (Mac/Linux: export DATABASE_URL="...")
python -m scripts.seed
```
The seed creates admin / admin12345 and a demo shop. Change the admin password before real use.

## 4. Updating
Retrain if needed, then `git add backend frontend && git commit -m "update" && git push space main`. The Space rebuilds automatically.

## 5. Logs
Space > Logs > Container shows one JSON line per request. A start-up warning `DATABASE_URL is not set` means the secret is missing and data will be lost on restart.

## 6. Common errors
- **Build error "COPY failed"**: `backend/ml/models` or `frontend/package.json` was not pushed.
- **Runtime error / port**: the README YAML must contain `app_port: 7860`.
- **Login returns 500**: wrong `DATABASE_URL` (password or pooler string). URL-encode special characters in the password.
- **Voice says the AI service is unavailable**: `GROQ_API_KEY` or `GEMINI_API_KEY` is wrong or the free limit is used up.
- **No Install button**: it only appears over HTTPS and after login.
- **Old design still showing**: hard refresh (Ctrl+Shift+R).

## 7. Free tier sleep
A free Space sleeps after a period without visits. The first request afterwards takes 30 to 60 seconds. Data stays in Supabase. A free uptime pinger on `/healthz` can keep it awake.


## E-mail (confirmation and forgot password)
Add these as Space secrets (Settings > Variables and secrets):
- `DUKANDAR_APP_URL` : the address of your site, for example `https://USER-smart-dukandar.hf.space` (or your Vercel address). Links in e-mails point here.
- `MAILJET_API_KEY`, `MAILJET_SECRET_KEY` and `MAIL_FROM` : free at mailjet.com (200 mails a day). Account settings, API key management gives both keys. Add your Gmail as a sender and confirm it with the link they send. Use that same address as `MAIL_FROM`.
- Alternative (if Brevo is available to you): `BREVO_API_KEY` and `MAIL_FROM` : free at brevo.com. Create an API key, add your Gmail as a sender and confirm it. Hugging Face blocks normal SMTP ports, so use this HTTPS option there.
- Running on your own computer instead? Use Gmail SMTP: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER`, `SMTP_PASSWORD` (a Gmail App password).
Without any of these, signup still works but nobody can confirm the e-mail, so new accounts stay locked. For local testing set `DUKANDAR_REQUIRE_VERIFY=0`, or `DUKANDAR_MAIL_OUTBOX=outbox.txt` to read the links from a file.


Gemini keys: the newer keys start with `AQ.` instead of `AIza`. Both work, paste the key as it is.
