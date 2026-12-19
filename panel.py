"""Native Telegram control-panel rendering and optional Premium button icons."""
import html
import json
import os

FORMATS = ('json', 'csv', 'pdf', 'docx', 'txt', 'xlsx')
ICONS = {
    'add':'🔗', 'export':'📥', 'preview':'👁', 'stats':'📊', 'retry':'🔄',
    'clear':'🗑', 'home':'🏠', 'help':'💡', 'back':'◀️', 'next':'▶️',
    'json':'💎', 'csv':'📋', 'pdf':'📕', 'docx':'📝', 'txt':'📄', 'xlsx':'📗',
    'confirm':'⚠️', 'cancel':'↩️', 'pending':'⏳',
}
LABELS = {'json':'JSON', 'csv':'CSV', 'pdf':'PDF', 'docx':'Word · DOCX',
          'txt':'TXT', 'xlsx':'Excel · XLSX'}

def premium_icons():
    try:
        config = json.loads(os.getenv('PREMIUM_EMOJI_IDS', '{}'))
        if isinstance(config, dict):
            return {k:str(v) for k,v in config.items()
                    if k in ICONS and str(v).isascii() and str(v).isdigit()}
    except (ValueError, TypeError):
        pass
    return {}

def button(key, label, callback, style=None):
    icon = premium_icons().get(key)
    b = {'text':label if icon else f'{ICONS.get(key,"")} {label}'.strip(),
         'callback_data':callback}
    if icon:
        b['icon_custom_emoji_id'] = icon
    if style:
        b['style'] = style
    return b

def plain_keyboard(rows):
    """Fallback when custom emoji/style cannot be rendered by the API."""
    icons = premium_icons()
    lookup = {v:ICONS[k] for k,v in icons.items()}
    return [[{'text':(lookup.get(b.get('icon_custom_emoji_id'),'')+' '+b['text']).strip(),
              'callback_data':b['callback_data']} for b in row] for row in rows]

def counts(rows):
    complete = sum(bool(r['group_channel_id'] and r['message_id']) for r in rows)
    return len(rows), complete, len(rows)-complete, sum(bool(r['message_id']) for r in rows)

def metrics(rows):
    total, complete, pending, posts = counts(rows)
    fill = int(10*complete/total) if total else 0
    return (f'<b>{total}</b> links    ·    <b>{complete}</b> complete\n'
            f'<b>{posts}</b> message URLs    ·    <b>{pending}</b> pending\n'
            f'<code>{"■"*fill+"□"*(10-fill)}</code>  {round(100*complete/total) if total else 0}%')

def home(rows):
    text = ('<b>💎 TG LINK STUDIO</b>\n<i>Links · Compression · Conversion</i>\n\n'
            '━━━━━━━━━━━━━━━━━━\n<b>📊 YOUR WORKSPACE</b>\n'+metrics(rows)+
            '\n━━━━━━━━━━━━━━━━━━\n\nPaste links or choose File studio before uploading.\n'
            'Your batch stays private and expires after 30 minutes of inactivity.')
    return text, [
        [button('add','Add links / files','ui:add','primary')],
        [button('export','Export files','ui:export','success'),button('preview','Preview','ui:preview:0')],
        [button('stats','Batch stats','ui:stats'),button('retry','Retry pending','ui:retry')],
        [button('help','Help','ui:help'),button('clear','Clear batch','ui:clear','danger')],
    ]

def back():
    return [button('home','Control panel','ui:home','primary')]

def formats(job_id, rows, named=False):
    prefix=('named:' if named else '')+job_id
    ready=sum(bool(r.get('numeric_message_url')) for r in rows)
    text = ('<b>📥 EXPORT CENTER</b>\n\n'+metrics(rows)+
            '\n\nChoose your preferred file type. The file will be sent directly to this chat.')
    if named:
        text=f'<b>🔗 Name + numeric message URL</b>\n\n{ready}/{len(rows)} links ready. Missing IDs stay blank. Chat ID is used when no title or username is available.'
    return text, [
        [button('','All columns' if named else '🔗 Name + Message URL','ui:export' if named else 'names:'+job_id,'primary')],
        [button('','📋 Only /c/ URLs · TXT','urls:'+job_id)],
        [button('json',LABELS['json'],prefix+':json','primary'),button('csv',LABELS['csv'],prefix+':csv')],
        [button('pdf',LABELS['pdf'],prefix+':pdf'),button('docx',LABELS['docx'],prefix+':docx')],
        [button('txt',LABELS['txt'],prefix+':txt'),button('xlsx',LABELS['xlsx'],prefix+':xlsx','success')],
        back(),
    ]

def preview(rows,page):
    size=5
    pages=max(1,(len(rows)+size-1)//size)
    page=max(0,min(page,pages-1))
    text=[f'<b>👁 BATCH PREVIEW</b>  ·  {page+1}/{pages}']
    for pos,r in enumerate(rows[page*size:(page+1)*size],page*size+1):
        e=lambda val: html.escape(str(val or '—'))
        complete=r['group_channel_id'] and r['message_id']
        url=r.get('numeric_message_url') or r.get('message_url') or r['telegram_url']
        text.append(f'{"✅" if complete else "⏳"} <b>{pos}.</b> {e(url)}\n'
                    f'Chat: <code>{e(r["group_channel_id"])}</code> · Message: <code>{e(r["message_id"])}</code>')
    if not rows: text.append('No links yet.')
    nav=[]
    if page>0: nav.append(button('back','Previous',f'ui:preview:{page-1}'))
    if page+1<pages: nav.append(button('next','Next',f'ui:preview:{page+1}'))
    return '\n\n'.join(text), ([nav] if nav else [])+[
        [button('export','Export files','ui:export','success')],back()]
