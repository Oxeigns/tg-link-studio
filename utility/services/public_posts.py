"""Use only Telegram's forwarding endpoint for public posts."""
import re

def parse_post(text):
    match=re.fullmatch(r'(?:https?://)?(?:www\.)?t\.me/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,31})/(?:[1-9]\d{0,9}/)?([1-9]\d{0,9})/?(?:\?single)?',text.strip(),re.I)
    if not match or int(match[2])>2147483647:
        return None
    return '@'+match[1].lower(),int(match[2])

async def forward_public(tg,uid,post):
    handle,number=post
    chat=await tg.call('getChat',chat_id=handle)
    if (chat.get('type') not in ('channel','supergroup') or chat.get('has_protected_content')
            or '@'+(chat.get('username') or '').lower()!=handle):
        raise PermissionError()
    await tg.call('forwardMessage',chat_id=uid,from_chat_id=handle,message_id=number)
