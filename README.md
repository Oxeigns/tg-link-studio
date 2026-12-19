# TG Link Studio

Telegram bot and password-protected web dashboard for organizing Telegram links and exporting IDs. The bot can also find one recent publicly visible post per bare public channel link (the highest post ID present in its public preview). It never joins private groups or invents message IDs, and does not report or take down anything.

## Bot workflow

1. Send /start in the bot's private chat.
2. Paste one or many Telegram URLs or upload a supported file. Send additional messages to extend the same batch (up to 500 distinct links).
3. The bot attempts to resolve public channel/group metadata via Telegram getChat. If a bare username has a publicly accessible preview, it extracts one visible recent post link from that preview. Supplied message links are parsed directly.
4. Tap JSON, CSV, PDF, DOCX, TXT or XLSX to receive the actual downloadable file in Telegram. /export reopens the format buttons. /start or /cancel clears the current batch.

Exports contain the source URL, username, title/type when available, raw group/channel ID, Bot API chat ID, message ID, public or supplied message URL, numeric /c/ message URL when both IDs are known, and a resolution status. Missing IDs stay blank: private, removed, restricted, rate-limited or inaccessible channels/groups may require a manually copied actual message URL. A public preview is not proof of the latest post across all history, nor proof that supplied message URLs exist. Verify content separately. No user-account login or private invite joining is used.

## Setup

1. Create a bot with BotFather. Set BOT_TOKEN and ALLOWED_USER_IDS (comma-separated numeric Telegram user IDs). Send /start to discover your user ID if not yet authorized. Set WEB_PASSWORD to a strong unique password if deploying the web dashboard.
2. Python 3.11+: pip install -r requirements.txt
3. Bot: python bot.py (one polling instance only; disable old webhooks first; set CLEAR_WEBHOOK=1 only when switching from an old webhook).
4. Web: gunicorn --workers 1 --bind 0.0.0.0:8000 web:app
5. Heroku: app.json and Procfile; configure environment and scale worker. Render: render.yaml defines separate web/worker services. GitHub stores code; permanent polling requires hosting.
6. Tests: python -m unittest discover -s tests -v

Input: pasted text, TXT, CSV, JSON, HTML, XML, MD, text PDF, DOCX, XLSX (10 MB; scanned PDFs require OCR). Web remains limited to 50 links per request and parses supplied links only. Bot batches are held in memory for 30 minutes, not persisted across restart. Large batches may take time and temporarily delay responses. Old export buttons are rejected when a batch changes.

Secrets must not be committed. Tests use mocked Telegram API/preview responses; real Telegram delivery, platform availability and hosting require deployment with valid credentials.

## Native bot control panel

/start opens a fresh workspace; /panel opens the current workspace without clearing it. Inline buttons support Add links, Export center, paginated Preview, Batch stats, Retry pending, Help, and confirmed Clear batch. Telegram clients that support native button styles display primary blue, success green and danger red.

Standard Unicode emoji are shown by default. To enable actual Telegram custom emoji button icons, the bot owner must have Telegram Premium or the bot must meet Telegram's Fragment username eligibility. Send /emojiid followed by a custom emoji to your bot to find its ID. Set optional environment variable PREMIUM_EMOJI_IDS to a JSON mapping of button keys to real emoji IDs (e.g. {"export":"YOUR_NUMERIC_ID","json":"YOUR_NUMERIC_ID"}). Keys: add, export, preview, stats, retry, clear, home, help, back, next, json, csv, pdf, docx, txt, xlsx, confirm. If Telegram rejects the styled keyboard, the bot retries with standard text/emoji buttons. No custom emoji IDs are fabricated.

## Bot not responding / deployment notification

The bot now sends one automatic **TG LINK STUDIO IS ONLINE** message to every authorized user after the first successful polling request, including an Open control panel button. Telegram requires that each recipient has already opened the bot and tapped Start, and has not blocked it. It cannot message arbitrary users or discover the owner's chat ID from the token alone.

- Required bot service variables: BOT_TOKEN (or TELEGRAM_BOT_TOKEN) and ALLOWED_USER_IDS (your own numeric Telegram user ID, not your bot's ID or username).
- Optional: STARTUP_NOTIFY=0 disables startup pings; default is enabled.
- Use /ping to test the connection, even before you are authorized. /start or /id returns setup instructions with your numeric ID if your ID has not been authorized.
- Render Background Worker / Heroku worker: start command `python bot.py`.
- Render Web Service, Railway, or a host requiring a PORT, for a **bot-only** deployment: start command `python bot_service.py`, health check `/health`. The optional bot service provides a health endpoint, not the existing website.
- The existing web dashboard process (`web:app`) alone does not run the Telegram bot. Do not run the worker and bot-only web service using the same token concurrently.
- Read startup logs: successful token validation and polling are logged separately, then notification delivery. 401 means the token is invalid/revoked; 409 means another polling worker or webhook is active. Stop duplicate workers. If intentionally switching from an old webhook, set CLEAR_WEBHOOK=1 and redeploy.
- If you have never started the bot, tap Start first and redeploy for the next startup ping.

### Docker deployments (including existing Render Docker Web Service)

The Dockerfile now runs `docker_service.py` by default, which launches both the authenticated web dashboard and one Telegram polling process when BOT_TOKEN is configured. It binds the dashboard to the hosting PORT and forwards shutdown signals. Keep the Docker Command override empty to use the image default. Do not run a separate Telegram worker with the same token simultaneously. On Render Free, the service can still sleep after inactivity; for uninterrupted polling use an always-on plan.

## Public file studio
ALLOWED_USER_IDS now identifies administrators. With at least one admin configured, public access defaults on (set PUBLIC_ACCESS=0 to start private). Only private bot DMs are processed. /admin lets admins switch public access, links, images, documents, ZIP and chat tools and view aggregate counts. Toggle changes and counters are in memory and reset after a restart. Public link batches are capped at 20 and jobs are throttled to one every 5 seconds per public user. Administrators retain 500 links.

Use /tools before sending a file. The selection expires after 10 minutes. Up to 10 MB input and 20 MB output. ZIP stores a generic filename. Static JPG/PNG/WebP up to 16 MP, JPEG compression, image to PDF, text extraction from PDF/DOCX, text PDF or TXT to DOCX. Document formatting and media are not retained. Chat to TXT processes an authorized, user-supplied Telegram Desktop single-chat JSON export only. No account sessions, protected-message retrieval or OCR. Files travel through Telegram and are processed in memory by the bot. Telegram chat history is separate. The service processes jobs sequentially.
