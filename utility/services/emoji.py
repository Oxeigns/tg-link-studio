"""Telegram-supplied custom emoji. No guessed IDs or user data."""
import logging
import asyncio
import json
import os
import re

CATALOG={}
PREFERRED={
    'images':'🖼 📸 🎨 🌅 📷','pdf':'📕 📚 📄 📝','documents':'📄 📝 📚 📋',
    'files':'📦 📁 💼 🗂','chats':'💬 🗨 ✉ 📢','links':'🔗 🌐 🌍 🧲',
    'home':'🏠 🏡 ⭐ 💎','profile':'👤 👥 👑','help':'📖 💡 ❓ 📚',
    'visual':'✨ 🎨 🌈 💎','admin':'🛡 👑 🔐 ⚙','stats':'📊 📈 💹',
    'plans':'💎 ⭐ 👑','broadcast':'📣 📢 🔔','limits':'⚙ 🔧 🛠',
    'publicpost':'📥 📩 💬','export':'📥 💾 📄','retry':'🔄 🔁 ⚡',
    'verify':'✅ 🔐 🔑','clear':'🗑 ❌ ⚠','preview':'👁 🔎 🔍',
}
for group,items in {
    'images':'jpg png webp ico strip low medium high',
    'documents':'docpdf txt docx csv xlsx json logs',
    'files':'zip rename','pdf':'merge split imagespdf pdfsmall',
    'chats':'chat save','help':'guide','profile':'user','admin':'features fsub',
    'export':'urls names done','links':'add'
}.items():
    for key in items.split(): PREFERRED[key]=PREFERRED[group]

PACKS=('emj_8aa5c_by_TgEmodziBot','kmanalysis_ticket','DogeEmoji')

async def load(tg):
    results=await asyncio.gather(*(tg.call('getStickerSet',name=name) for name in PACKS),
                                 tg.call('getForumTopicIconStickers'),return_exceptions=True)
    packs=[]
    for name,result in zip(PACKS,results):
        stickers=result.get('stickers',[]) if isinstance(result,dict) else []
        pack=[s for s in stickers if s.get('custom_emoji_id')]
        logging.info('Emoji pack %s: %d usable icons',name,len(pack))
        packs.append(pack)
    forum=results[-1] if isinstance(results[-1],list) else []
    available=[s for pack in packs for s in pack]
    icons={}
    for s in available+forum:
        if s.get('custom_emoji_id') and s.get('emoji'):
            icons.setdefault(s['emoji'].replace('\ufe0f',''),s['custom_emoji_id'])
    fallback=[s['custom_emoji_id'] for s in available] or list(icons.values())
    if not fallback: return
    for i,(key,choices) in enumerate(PREFERRED.items()):
        custom_match=next((s['custom_emoji_id'] for icon in choices.split() for s in available
                           if (s.get('emoji') or '').replace('\ufe0f','')==icon),None)
        CATALOG[key]=custom_match or next((icons[c] for c in choices.split() if c in icons),fallback[i%len(fallback)])
    for pack,keys in zip(packs,[('home','visual','images'),('help','plans','profile'),('chats','save','publicpost')]):
        if pack:
            for i,key in enumerate(keys):
                if CATALOG[key] not in {s['custom_emoji_id'] for s in pack}:
                    CATALOG[key]=pack[i%len(pack)]['custom_emoji_id']
    try:
        custom=json.loads(os.getenv('PREMIUM_EMOJI_IDS','{}'))
        if isinstance(custom,dict):
            CATALOG.update({k:str(v) for k,v in custom.items() if k in PREFERRED and str(v).isascii() and str(v).isdigit()})
    except ValueError: pass
    logging.info('Telegram custom emoji loaded: %d designs, %d menu mappings.',len(icons),len(CATALOG))

def decorate(rows):
    if not CATALOG: return rows
    def button(item):
        if item.get('icon_custom_emoji_id'): return item
        key=item.get('callback_data','').split(':')[-1].lower()
        if item.get('callback_data','').startswith('guide:'): key='help'
        if key not in CATALOG: return item
        label=re.sub(r'^[^\w]+\s+', '', item['text'],count=1)
        return dict(item,text=label or item['text'],icon_custom_emoji_id=CATALOG[key])
    return [[button(item) for item in row] for row in rows]

def verify(result):
    buttons=result.get('reply_markup',{}).get('inline_keyboard',[]) if isinstance(result,dict) else []
    found=any(b.get('icon_custom_emoji_id') for row in buttons for b in row)
    logging.info('Telegram returned custom emoji on startup button: %s',found)
    return found
