import os, time, io, requests, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log=logging.getLogger('tg-link-studio')
from core import extract, read_input, export, MAX_BYTES

TOKEN=os.getenv('BOT_TOKEN','').strip()
if not TOKEN: raise SystemExit('BOT_TOKEN is missing. Configure it on the hosting service.')
try:
    ALLOWED={int(x.strip()) for x in os.getenv('ALLOWED_USER_IDS','').split(',') if x.strip()}
except ValueError:
    ALLOWED=set()
    log.warning('ALLOWED_USER_IDS must contain comma-separated numeric IDs.')
if not ALLOWED: log.warning('No allowed users configured; bot will only show setup instructions.')
BASE='https://api.telegram.org/bot'+TOKEN+'/'
FORMATS=('json','csv','pdf','docx','txt','xlsx')
jobs={}
def api(method, data=None, files=None):
    r=requests.post(BASE+method,data=data,files=files,timeout=40)
    j=r.json()
    if not j.get('ok'):
        code=j.get('error_code',r.status_code)
        raise RuntimeError(f'Telegram {method} failed (HTTP/API {code})')
    return j['result']
def send(chat,text,keyboard=None):
    import json
    data={'chat_id':chat,'text':text}
    if keyboard: data['reply_markup']=json.dumps({'inline_keyboard':keyboard})
    return api('sendMessage',data)
def handle(u):
    now=time.monotonic()
    for k,(t,_) in list(jobs.items()):
        if now-t>900: jobs.pop(k,None)
    q=u.get('callback_query')
    if q:
        uid=q['from']['id']; m=q.get('message',{}); chat=m.get('chat',{})
        api('answerCallbackQuery',{'callback_query_id':q['id']})
        if uid not in ALLOWED or chat.get('type')!='private': return
        fmt=q.get('data','')
        if fmt in FORMATS and uid in jobs:
            api('sendDocument',{'chat_id':chat['id']},{'document':('telegram-links.'+fmt,io.BytesIO(export(jobs[uid][1],fmt)))})
        else: send(chat['id'],'Job expired. Send links again.')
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
    if command in ('/start','/help'):
        send(cid,'TG Link Studio\nSend one or multiple Telegram links, or upload a supported file.\nExports: JSON, CSV, PDF, DOCX, TXT, XLSX.\nSupply actual message links for message IDs. Use /cancel to clear your recent job.')
        return
    if text.startswith('/cancel'):
        jobs.pop(uid,None); send(cid,'Cleared your recent job.'); return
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
        rows=extract(text,resolve=True)
        if not rows: send(cid,'No supported Telegram links found.'); return
        jobs[uid]=(now,rows)
        send(cid,f'{len(rows)} distinct links parsed. Message existence is not verified. Choose an export:',[[{'text':f.upper(),'callback_data':f} for f in FORMATS[i:i+3]] for i in (0,3)])
    except Exception: send(cid,'Processing failed. Check file type, size and link count.')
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
        api('setMyCommands',{'commands':'[{"command":"start","description":"Open TG Link Studio"},{"command":"help","description":"Usage guide"},{"command":"id","description":"Show my user ID"},{"command":"cancel","description":"Clear recent job"}]'})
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
