# TG Link Studio

Public Telegram utility bot with a separate password-protected web dashboard. The Docker entrypoint runs Gunicorn and one asyncio polling process. Run only one instance per bot token.

## Run

Use Python 3.12, install requirements.txt and fonts-noto-core (Debian), and copy .env.example to .env for local development. Set BOT_TOKEN and ALLOWED_USER_IDS (comma-separated administrator IDs). Use a new token if it has ever been shared. WEB_PASSWORD is for the website only. Run `python -m utility.app` for the bot or deploy Docker with runtime environment variables. Docker ignores local .env files. Run tests with `python -m unittest discover -s tests`. The existing bot.py is also imported for link parsing, startup and legacy callbacks, and is not the new entrypoint.

## User guide

Open /start or /tools in a private DM. Select a section, then a tool, then send the requested files. /cancel clears pending inputs, not a running task. /id shows your ID. /ping checks connectivity. Each pending selection expires after 10 minutes.
- Images: static JPEG, PNG, WebP, ICO. Compression strength low/medium/high uses JPEG (white background). EXIF removal creates a fresh PNG. Max 16 MP before decoding.
- PDF: lossless page-stream compression (returns original if smaller), split to ZIP, merge 2–10 in order, or up to 10 images into one PDF. Up to 100 pages per PDF job. Avoid signed files, forms or annotations that must survive a rewrite. No encrypted PDFs.
- Documents: text extraction and reflow between PDF, UTF-8 TXT and DOCX. No OCR, embedded media or layout fidelity. Text PDF generation uses Noto Latin and Devanagari fonts.
- Files: single-file ZIP, or rename with optional JPEG thumbnail. Send as a document. Telegram decides whether to display the thumbnail.
- Chats: your exported single-chat Telegram Desktop JSON to text or a permitted forwarded text message. Never submit passwords, codes or sessions. No access to private history through a shared account.
- Links: paste URLs or send TXT/CSV lists. Up to 20 distinct links for public users and 500 for admins, 10 MB link imports. Public channel preview resolution is best effort. Supplied URLs are unverified. Numeric links require both IDs and appropriate chat access. /export reopens the format selector. Name + Message URL and URL-only TXT remain available.

## Administration

/admin is checked against ALLOWED_USER_IDS on every action. Empty admin list locks access. Public access defaults on. Configure Public, Maintenance, individual tools, plans, global size/cooldown, bans and membership requirements. Use public @channel or @group after making the bot an admin there. Lookup by ID or last seen username. Broadcast sends a copy or forward only after preview and confirmation. Counts include API-accepted sends, blocked and failed recipients. No history is sent to admins. Monitor stats are snapshots of the host/process, not billing metrics. Error download contains the last 200 sanitized error events of this process.
 
Free defaults to 15 tasks/day and 10 MB. VIP defaults to 100/day and 20 MB. Global default is 20 MB and 5 seconds. Daily counters reset by UTC date. A link resolution or a file conversion is a task. Re-exporting a prepared list is not. Admins bypass daily quotas and cooldown. Output cap 45 MB. Settings persist in SQLite wherever the database file survives. Use DB_PATH on a writable persistent volume, otherwise the database defaults to the app user's home and Render Free can lose all state on replacement or sleep. Public/private mode defaults can be configured with PUBLIC_ACCESS=0 or 1. Render Free can sleep while polling.

## Architecture

utility/app.py dispatches Bot API updates to a bounded set of asyncio tasks with per-user locking. utility/handlers separates navigation and admin actions. utility/database/store.py uses aiosqlite WAL: users, tiers, daily_usage, settings, channels and jobs. Atomic reservation, duplicate update checks, refund on failure and interrupted-job recovery. Jobs retained for 30 days. No raw upload bytes in SQLite. Workers (WORKERS=2, range 1–4) consume an in-memory queue of 24 jobs. Jobs and broadcast campaigns are not resumed after termination. Use one worker on low-memory deployments if needed. No horizontal coordination across instances.

utility/services/jobs.py streams each job into a temporary directory, launches a limited subprocess and deletes the directory on completion or exception. Hard process termination may prevent cleanup. Telegram chat copies are separate. utility/services/telegram.py uses aiohttp Bot API and optional Telethon bot-only delivery with API_ID and API_HASH. It uses a memory session, never an end-user login. Standard Bot API delivery works without API credentials. Telegram rate limits use bounded retries. Link resolver uses the original synchronous pipeline off the event loop. Startup ping is attempted for authorized admins who started the bot. Configure STARTUP_NOTIFY=0 to disable. CLEAR_WEBHOOK=1 is only for intentionally migrating a former webhook.

## Visual studio
/start sends illustrated quick guides with native inline controls. /help opens topic cards. /studio opens the Telegram keyboard Mini App with custom rounded tiles, and returns a selected tool to the bot. Use the Docker-hosted web dashboard or set STUDIO_URL to the deployed HTTPS /studio route. The public guide page receives no private files. Only allowlisted actions are accepted and access is checked on the Telegram sender ID. My account's optional contact check compares the attached Telegram user ID to the sender ID. It never authenticates a separate account or stores a phone number in SQLite. No credentials or codes are required.

## SaveKit public post saver
Use /save or Chats → Save by link, then send one public post URL. The bot checks the public username and protection flag before requesting Telegram forwardMessage. It cannot join groups, read private history, or obtain protected content. One post at a time. The original attribution is retained. Numeric /c/ URLs remain supported by the separate link organizer for ID extraction only.
