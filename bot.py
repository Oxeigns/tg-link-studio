import os, time, io, requests, logging, secrets, json
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log=logging.getLogger('tg-link-studio')
from core import extract, read_input, export, MAX_BYTES
from resolver import resolve_rows
import panel

TOKEN=os.getenv('BOT_TOKEN','').strip()
if not TOKEN: raise SystemExit('BOT_TOKEN is missing. Configure it on the hosting service.')
try:
    ALLOWED={int(x.strip()) for x in os.getenv('ALLOWED_USER_IDS','').split(',') if x.strip()}
except ValueError:
    ALLOWED=set()
    log.warning('ALLOWED_USER_IDS must contain comma-separated numeric IDs.')
if not ALLOWED: log.warning('No allowed users configured; bot will only show setup instructions.')
BASE='https://api.telegram.org/bot'+TOKEN+'/'
FORMATS=panel.FORMATS
jobs={}
MAX_BATCH=500
TTL=1800

def api(method, data=None, files=None):
    r=requests.post(BASE+method,data=data,files=files,timeout=40)
    j=r.json()
    if not j.get('ok'):
        code=j.get('error_code',r.status_code)
        if method=='editMessageText' and 'message is not modified' in j.get('description','').lower():
            return None
        raise RuntimeError(f'Telegram {method} failed (HTTP/API {code})')
    return j['result']
def send(chat,text,keyboard=None):
    data={'chat_id':chat,'text':text}
    if keyboard: data['reply_markup']=json.dumps({'inline_keyboard':keyboard})
    return api('sendMessage',data)

def screen(chat, view, message_id=None):
    text, keys = view
    method='editMessageText' if message_id else 'sendMessage'
    data={'chat_id':chat,'text':text,'parse_mode':'HTML',
          'link_preview_options':json.dumps({'is_disabled':True}),
          'reply_markup':json.dumps({'inline_keyboard':keys})}
    if message_id: data['message_id']=message_id
    try:
        return api(method,data)
    except RuntimeError:
        data['reply_markup']=json.dumps({'inline_keyboard':panel.plain_keyboard(keys)})
        try:
            return api(method,data)
        except RuntimeError:
            if not message_id: raise
            data.pop('message_id',None)
            return api('sendMessage',data)

def workspace(uid):
    return jobs.get(uid,(time.monotonic(),[],''))

def show_export(cid,uid,message_id=None):
    _,rows,job_id=workspace(uid)
    if rows:
        screen(cid,panel.formats(job_id,rows),message_id)
    else:
        screen(cid,('<b>📥 EXPORT CENTER</b>\n\nNo links yet. Send a URL or upload a file first.',
                    [[panel.button('add','Add links / files','ui:add','primary')],panel.back()]),message_id)

def navigation(cid,uid,action,message_id):
    now,rows,job_id=workspace(uid)
    if rows: jobs[uid]=(time.monotonic(),rows,job_id)
    if action=='home':
        view=panel.home(rows)
    elif action=='export':
        return show_export(cid,uid,message_id)
    elif action=='add':
        view=('<b>🔗 ADD LINKS</b>\n\nPaste one or many Telegram URLs directly in this chat, or attach a supported document. Existing links will be kept.\n\n<b>Limit:</b> 500 distinct links per batch · 10 MB per input file.',
              [[panel.button('export','Export current batch','ui:export','success')],panel.back()])
    elif action=='stats':
        view=('<b>📊 BATCH STATISTICS</b>\n\n'+panel.metrics(rows)+
              '\n\nComplete means both IDs are available, not that the message has been independently verified. Pending records are retained.',
              [[panel.button('retry','Retry pending','ui:retry','primary')],panel.back()])
    elif action.startswith('preview:'):
        try: page=int(action.split(':',1)[1])
        except ValueError: page=0
        view=panel.preview(rows,page)
    elif action=='help':
        view=('<b>💡 QUICK GUIDE</b>\n\n1. Send channel, group or message links.\n2. Add more links if needed.\n3. Choose an export format.\n\nPublic previews may be unavailable; private chats need an actual message URL. No IDs are invented. Use /panel to reopen this screen. /emojiid followed by a custom emoji displays its ID.',
              [panel.back()])
    elif action=='clear':
        if not rows: return screen(cid,panel.home(rows),message_id)
        view=('<b>⚠️ CLEAR BATCH?</b>\n\nThis removes all links from your current session. Files already delivered are unaffected.',
              [[panel.button('confirm','Yes, clear all','ui:confirm:'+job_id,'danger')],panel.back()])
    elif action.startswith('confirm:'):
        if job_id and action.split(':',1)[1]==job_id:
            jobs.pop(uid,None)
        return screen(cid,panel.home(workspace(uid)[1]),message_id)
    elif action=='retry':
        pending=[r for r in rows if not (r['group_channel_id'] and r['message_id'])]
        if not pending:
            view=('<b>✅ Nothing to retry</b>\n\nAll current records have both IDs, or your batch is empty.',[panel.back()])
        else:
            screen(cid,('<b>🔄 Retrying pending links…</b>\n\nPlease wait.',[]),message_id)
            fresh={r['telegram_url']:r for r in resolve_rows(pending,TOKEN)}
            merged=[]
            for old in rows:
                new=fresh.get(old['telegram_url'])
                if new:
                    # Keep previously obtained IDs if the retry is temporarily unavailable.
                    for field in ('group_channel_id','bot_api_chat_id','chat_name','chat_type','message_id','message_url','numeric_message_url'):
                        if not new[field]: new[field]=old[field]
                    if new['group_channel_id'] and new['message_id']:
                        new['numeric_message_url']=f"https://t.me/c/{new['group_channel_id']}/{new['message_id']}"
                        if not (old['group_channel_id'] and old['message_id']):
                            new['status']='ids_available_after_retry;verify_message'
                    merged.append(new)
                else: merged.append(old)
            rows=merged
            job_id=secrets.token_hex(6)
            jobs[uid]=(time.monotonic(),rows,job_id)
            return show_export(cid,uid,message_id)
    else:
        view=panel.home(rows)
    return screen(cid,view,message_id)
def handle(u):
    now=time.monotonic()
    for k,(t,_,_) in list(jobs.items()):
        if now-t>TTL: jobs.pop(k,None)
    q=u.get('callback_query')
    if q:
        uid=q['from']['id']; m=q.get('message',{}); chat=m.get('chat',{})
        api('answerCallbackQuery',{'callback_query_id':q['id']})
        if uid not in ALLOWED or chat.get('type')!='private': return
        callback=q.get('data','')
        if callback.startswith('ui:'):
            navigation(chat['id'],uid,callback[3:],m.get('message_id'))
            return
        job_id, _, fmt=callback.partition(':')
        job=jobs.get(uid)
        if job and job[2]==job_id and fmt in FORMATS:
            try:
                api('sendDocument',{'chat_id':chat['id'],'caption':f'{len(job[1])} records • {fmt.upper()}'},
                    {'document':('telegram-links.'+fmt,io.BytesIO(export(job[1],fmt)))})
                jobs[uid]=(now,job[1],job[2])
            except Exception:
                send(chat['id'],'File delivery failed. Please try the format again.')
        else: show_export(chat['id'],uid,m.get('message_id'))
        return
    m=u.get('message',{}); uid=m.get('from',{}).get('id'); chat=m.get('chat',{})
    if chat.get('type')!='private': return
    cid=chat['id']; text=m.get('text','')
    command=text.split()[0].split('@')[0].lower() if text.strip() else ''
    if uid not in ALLOWED:
        if command in ('/start','/help','/id'):
            send(cid,f'Access restricted. Your Telegram user ID: {uid}. Ask the owner to add this numeric ID to ALLOWED_USER_IDS and restart the bot.')
        return
    if command=='/id':
        send(cid,f'Your Telegram user ID: {uid}')
        return
    if command in ('/start','/panel'):
        if command=='/start': jobs.pop(uid,None)
        screen(cid,panel.home(workspace(uid)[1]))
        return
    if command=='/help':
        navigation(cid,uid,'help',None)
        return
    if command=='/export':
        show_export(cid,uid)
        return
    if command=='/cancel':
        jobs.pop(uid,None)
        screen(cid,panel.home([]))
        return
    if command=='/emojiid':
        ids=[e['custom_emoji_id'] for e in m.get('entities',[]) if e.get('type')=='custom_emoji' and e.get('custom_emoji_id')]
        send(cid,'Premium emoji IDs: '+', '.join(ids) if ids else 'Send /emojiid followed by a Telegram custom emoji.')
        return
    try:
        d=m.get('document')
        if d:
            if d.get('file_size',MAX_BYTES+1)>MAX_BYTES: raise ValueError('File too large.')
            f=api('getFile',{'file_id':d['file_id']})
            with requests.get('https://api.telegram.org/file/bot'+TOKEN+'/'+f['file_path'],timeout=30,stream=True) as r:
                r.raise_for_status(); data=bytearray()
                for chunk in r.iter_content(65536):
                    data.extend(chunk)
                    if len(data)>MAX_BYTES: raise ValueError('File too large.')
            text=read_input(d.get('file_name',''),bytes(data))
        rows=extract(text,max_links=MAX_BATCH)
        if not rows: send(cid,'No supported Telegram links found.'); return
        old=jobs.get(uid,(now,[],''))[1]
        combined={r['telegram_url']:r for r in old}
        new=[r for r in rows if r['telegram_url'] not in combined or not combined[r['telegram_url']]['message_id'] or not combined[r['telegram_url']]['group_channel_id']]
        if len(set(combined)|{r['telegram_url'] for r in rows})>MAX_BATCH:
            send(cid,'Maximum 500 distinct links per batch. Export or /start to begin again.'); return
        send(cid,f'Processing {len(new)} new or unresolved links. Please wait…')
        for row in resolve_rows(new,TOKEN):
            combined[row['telegram_url']]=row
        data=list(combined.values())
        job_id=secrets.token_hex(6)
        jobs[uid]=(time.monotonic(),data,job_id)
        show_export(cid,uid)
    except ValueError as e: send(cid,str(e))
    except Exception as e:
        log.warning('Processing failed: %s',type(e).__name__)
        send(cid,'Processing failed. Check file type, size and link count.')
def main():
    try:
        me=api('getMe')
        webhook=api('getWebhookInfo')
        if webhook.get('url'):
            if os.getenv('CLEAR_WEBHOOK','0')=='1':
                api('deleteWebhook',{'drop_pending_updates':'false'})
                log.info('Existing webhook cleared; polling enabled.')
            else:
                raise RuntimeError('Webhook is active. Stop the old deployment and set CLEAR_WEBHOOK=1 for this polling bot.')
        api('setMyCommands',{'commands':'[{"command":"start","description":"Start a new session"},{"command":"panel","description":"Open control panel"},{"command":"help","description":"Usage guide"},{"command":"emojiid","description":"Find custom emoji IDs"},{"command":"id","description":"Show my user ID"},{"command":"export","description":"Choose file format"},{"command":"cancel","description":"Clear recent job"}]'})
        log.info('Bot @%s online; starting polling (%d authorized users).',me.get('username','unknown'),len(ALLOWED))
    except RuntimeError as e:
        log.error('%s',e)
        raise SystemExit(1)
    except Exception as e:
        log.error('Startup connection failed: %s',type(e).__name__)
        raise SystemExit(1)
    offset=0
    while True:
        try:
            for u in api('getUpdates',{'offset':offset,'timeout':25,'allowed_updates':'["message","callback_query"]'}):
                offset=u['update_id']+1
                try: handle(u)
                except RuntimeError as e: log.warning('Update failed: %s',e)
                except Exception as e: log.warning('Update failed: %s',type(e).__name__)
        except RuntimeError as e:
            log.error('%s. Check token, webhook, and duplicate polling workers.',e)
            time.sleep(5)
        except Exception as e:
            log.warning('Polling connection failed: %s',type(e).__name__)
            time.sleep(5)
if __name__=='__main__': main()
