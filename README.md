# TG Link Studio

A Telegram bot and password-protected web dashboard for organizing supplied Telegram links, resolving available public chat metadata via Bot API, and exporting records. No automatic message history collection, private group joining, reporting or takedown automation. A channel URL alone cannot establish a message ID: supply a message URL separately. Parsed IDs are not proof that a message exists.

## Setup
1. Create a bot with BotFather. Set BOT_TOKEN and ALLOWED_USER_IDS (comma-separated numeric Telegram user IDs). Set WEB_PASSWORD to a strong unique password.
2. Python 3.11+: pip install -r requirements.txt
3. Web: gunicorn --workers 1 --bind 0.0.0.0:8000 web:app
4. Bot: python bot.py (one polling instance only; disable old webhooks first).
5. Heroku: app.json and Procfile; configure environment and scale web/worker. Render: render.yaml defines separate web/worker services. GitHub stores code; it does not host a permanent polling process. Hosting may cost money.

Input: pasted text, TXT, CSV, JSON, HTML, XML, MD, text PDF, DOCX, XLSX (10 MB; 50 distinct links per job). Scanned PDFs require manual OCR before import. Exports: JSON, CSV, TXT, PDF, DOCX, XLSX. Web users choose columns and format; bot uses inline format buttons. Separate public and /c/ message URLs are not assumed to refer to the same chat. Never use exports as verified evidence without checking the actual message. Do not enter private invite links; they are not processed. No persistent history; bot keeps one recent job per allowed user for up to 15 minutes.

Deployment secrets are never stored in the repository. Live deployment and Telegram API integration require real credentials and have not been tested here.
