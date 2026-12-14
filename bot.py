import os, time, io, requests
from core import extract, read_input, export, MAX_BYTES

TOKEN=os.environ['BOT_TOKEN']
ALLOWED={int(x.strip()) for x in os.environ['ALLOWED_USER_IDS'].split(',') if x.strip()}
if not ALLOWED: raise RuntimeError('Configure ALLOWED_USER_IDS')
BASE='https://api.telegram.org/bot'+TOKEN+'/'
FORMATS=('json','csv','pdf','docx','txt','xlsx')
jobs={}
def api(method, data=None, files=None):
    r=requests.post(BASE+method,data=data,files=files,timeout=40)
    j=r.json()
    if not j.get('ok'): raise RuntimeError('Telegram request failed')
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
    if uid not in ALLOWED or chat.get('type')!='private': return
    cid=chat['id']; text=m.get('text','')
    if text.startswith(('/start','/help')):
        send(cid,'TG Link Studio\nSend one or multiple links, or a supported file. Select an export format after processing. Supply exact message links; no history is collected.')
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
    offset=0
    while True:
        try:
            for u in api('getUpdates',{'offset':offset,'timeout':25,'allowed_updates':'["message","callback_query"]'}):
                offset=u['update_id']+1
                try: handle(u)
                except Exception: pass
        except Exception: time.sleep(5)
if __name__=='__main__': main()
