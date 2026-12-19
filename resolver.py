"""Resolve only publicly visible post links; never guess or join chats."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import re
import requests

class PreviewParser(HTMLParser):
    def __init__(self, username):
        super().__init__()
        self.username = username.lower()
        self.ids = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag != 'div' or 'tgme_widget_message' not in (a.get('class') or '').split():
            return
        match = re.fullmatch(r'([A-Za-z0-9_]+)/([1-9][0-9]*)', a.get('data-post') or '')
        if match and match[1].lower() == self.username:
            self.ids.append(int(match[2]))

def public_post(username):
    try:
        with requests.get('https://t.me/s/'+username, timeout=(4, 8),
                          allow_redirects=False, stream=True) as response:
            if response.status_code != 200:
                return ''
            data = bytearray()
            for chunk in response.iter_content(32768):
                data.extend(chunk)
                if len(data) > 2*1024*1024:
                    return ''
            parser = PreviewParser(username)
            parser.feed(data.decode('utf-8', errors='replace'))
            return str(max(parser.ids)) if parser.ids else ''
    except (requests.RequestException, ValueError):
        return ''

def chat_metadata(username, token):
    if not token:
        return {}
    try:
        response = requests.post('https://api.telegram.org/bot'+token+'/getChat',
                                 json={'chat_id':'@'+username}, timeout=(4, 8))
        payload = response.json()
        chat = payload.get('result', {}) if payload.get('ok') else {}
        if chat.get('type') in ('channel', 'supergroup') and int(chat['id']) < -10**12:
            return chat
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass
    return {}

def resolve_rows(rows, token):
    usernames = {}
    for row in rows:
        if row['username']:
            u = row['username']
            usernames[u] = usernames.get(u, False) or not bool(row['message_id'])
    def lookup(item):
        username, needs_post = item
        chat = chat_metadata(username, token)
        message = public_post(username) if needs_post else ''
        return username, (chat, message)
    with ThreadPoolExecutor(max_workers=6) as pool:
        metadata = dict(pool.map(lookup, usernames.items()))
    result = []
    for original in rows:
        row = original.copy()
        username = row['username']
        if username:
            chat, message = metadata[username]
            if chat:
                cid = int(chat['id'])
                row.update(chat_name=chat.get('title',''), chat_type=chat['type'],
                           bot_api_chat_id=str(cid), group_channel_id=str(-cid-10**12))
            if not row['message_id'] and message:
                row.update(message_id=message, message_url=f'https://t.me/{username}/{message}',
                           status='public_preview_post_found')
            elif row['message_id']:
                row['status'] = 'supplied_post_unverified'
            else:
                row['status'] = 'message_link_required'
            if not row['group_channel_id']:
                row['status'] += ';chat_id_unavailable'
        if row['group_channel_id'] and row['message_id']:
            row['numeric_message_url'] = f"https://t.me/c/{row['group_channel_id']}/{row['message_id']}"
        result.append(row)
    return result
