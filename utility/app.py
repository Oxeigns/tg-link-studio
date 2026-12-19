import asyncio, os, json, time, signal, secrets, logging, contextlib
from collections import deque
from pathlib import Path
import aiohttp
from dotenv import load_dotenv
load_dotenv()
import bot
from utility.database.store import Store
from utility.services.telegram import Telegram, APIError
from utility.handlers.menu import b,home,section,LABELS,SECTIONS,BACK
from utility.handlers.admin import Admin
from utility.handlers.cards import INFO,group_for,guide,nav
from utility.handlers.menu import grid
from utility.services.jobs import process
from utility.services.public_posts import parse_post,forward_public
from utility.services.brand import apply_brand
from utility.services import emoji
from utility.utils.files import safe_name

MULTI={'merge','imagespdf','rename'}
class App(Admin):
    def __init__(self,db,tg,admins):
        self.db,self.tg,self.admins=db,tg,admins
        self.sessions={}
        self.queue=asyncio.Queue(maxsize=24)
        self.start=time.monotonic()
        self.campaign=None
        self.errors=deque(maxlen=200)
        self.cfg={**dict.fromkeys(LABELS,1),'FSub':0,'Public':int(os.getenv('PUBLIC_ACCESS','1')=='1'),'Maintenance':0,'MB':20,'Gap':5}
        self.locks=[asyncio.Lock() for _ in range(128)]
        self.legacy=asyncio.Lock()
        self.bg=set()

    async def setting(self,key,value):
        await self.db.write('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,value))
        self.cfg[key]=value

    def error(self,exc,stage):
        line=json.dumps({'time':int(time.time()),'stage':stage,'type':type(exc).__name__,'code':getattr(exc,'code',None)})
        self.errors.append(line)
        logging.error('%s',line)

    async def allowed(self,user):
        uid=user['id']
        if uid in self.admins: return True
        if user['banned'] or not self.cfg['Public'] or self.cfg['Maintenance'] or not self.admins:
            await self.tg.send(uid,'Access unavailable. Please contact the administrator.')
            return False
        if self.cfg['FSub']:
            keys=[]
            for r in await self.db.all('SELECT * FROM channels'):
                try: m=await self.tg.call('getChatMember',chat_id=r['chat'],user_id=uid)
                except APIError: m={}
                if m.get('status') not in ('administrator','creator','member') and not m.get('is_member'):
                    keys.append([dict(text='Join '+r['chat'],url=r['url'])])
            if keys:
                await self.tg.send(uid,'Join these communities, then check again.',keys+[[b('Check membership','home')]])
                return False
        return True

    async def enqueue(self,jid,uid,user,state):
        if self.queue.full(): return await self.tg.send(uid,'Queue full. Retry soon.')
        is_admin=uid in self.admins
        why=await self.db.reserve(jid,uid,state['mode'],100000 if is_admin else user['quota'],0 if is_admin else self.cfg['Gap'])
        if why: return await self.tg.send(uid,why)
        try:
            status=await self.tg.send(uid,f'Queued · {self.queue.qsize()+1}')
            self.queue.put_nowait((jid,uid,state,status['message_id']))
        except BaseException:
            await self.db.finish(jid,False)
            raise

    async def worker(self):
        while True:
            jid,uid,state,mid=await self.queue.get()
            ok=False
            try:
                if not self.cfg[state['mode']] or not await self.allowed(await self.db.profile(uid)): raise PermissionError()
                if state['mode']=='publicpost':
                    await forward_public(self.tg,uid,state['post'])
                elif state['mode']=='links':
                    async with self.legacy:
                        outcome=await asyncio.to_thread(bot.handle,state['update'])
                        if outcome is not True: raise ValueError('Link processing incomplete')
                else: await process(self.tg,uid,state,mid)
                ok=True
                await self.tg.edit(uid,mid,'✓ Finished')
            except Exception as e:
                self.error(e,'worker')
                reason='Telegram could not forward this post. It may be protected, deleted or inaccessible.' if state['mode']=='publicpost' else 'Could not finish. Check format, size and permissions.'
                await self.tg.edit(uid,mid,reason+' Quota refunded.')
            finally:
                await self.db.finish(jid,ok)
                self.queue.task_done()

    async def dispatch(self,u):
        q=u.get('callback_query')
        m=q.get('message',{}) if q else u.get('message',{})
        sender=(q or m).get('from',{})
        uid=sender.get('id')
        if not uid or m.get('chat',{}).get('type')!='private' or m['chat']['id']!=uid: return
        if q:
            u['_answered']=True
            with contextlib.suppress(APIError): await self.tg.call('answerCallbackQuery',callback_query_id=q['id'])
        async with self.locks[uid%128]:
            try: await self.route(u,m,q,sender)
            except Exception as e:
                self.error(e,'handler')
                with contextlib.suppress(Exception): await self.tg.send(uid,'Could not process that request. Use /start to try again.')

    async def route(self,u,m,q,sender):
        uid=sender['id']
        admin=uid in self.admins
        user=await self.db.touch(uid,sender.get('username',''))
        async def send(text,keys=None): return await self.tg.send(uid,text,keys)
        body=m.get('text','').strip() if not q else ''
        cmd=body.split()[0].split('@')[0].lower() if body.startswith('/') else ''
        key=q.get('data','') if q else ''
        if cmd=='/id': return await send(str(uid))
        if not await self.allowed(user): return
        mid=m.get('message_id') if q and m.get('photo') else None
        async def card(group,caption,keys):
            return await self.tg.card(uid,group,caption,keys,mid)
        if m.get('web_app_data'):
            action=m['web_app_data'].get('data','')
            if action not in {'mode:'+k for k in LABELS}|{'guide:'+k for k in SECTIONS}|{'profile','help','home'}:
                return await send('Unknown option. Open /studio again.')
            key=action
        if key=='tool:chat': key='section:Chats'
        if cmd=='/save': key='mode:publicpost'
        if key in ('visual','ui:tools') or cmd=='/studio':
            self.sessions.pop(uid,None)
            url=os.getenv('STUDIO_URL','https://tg-link-studio.onrender.com/studio')
            return await self.tg.call('sendMessage',chat_id=uid,text='Tap Open studio on the keyboard below. Select a tool to continue here.',
                reply_markup={'keyboard':[[{'text':'✨ Open studio','web_app':{'url':url}}]],'resize_keyboard':True,'one_time_keyboard':True})
        if key=='verify':
            self.sessions.pop(uid,None)
            return await self.tg.call('sendMessage',chat_id=uid,text='Optional contact check. Telegram will send your phone number in this chat. We match your Telegram ID and do not store the number in the database. Never send an OTP. Use /cancel to skip.',
                reply_markup={'keyboard':[[{'text':'Share my own contact','request_contact':True}],['/cancel']],'resize_keyboard':True,'one_time_keyboard':True})
        if m.get('contact'):
            own=m['contact'].get('user_id')==uid
            return await self.tg.call('sendMessage',chat_id=uid,text=('Your contact matches your Telegram account. Open /start.' if own else 'Contact does not match your account. Open /start.'),reply_markup={'remove_keyboard':True})
        if cmd=='/ping': return await send('🟢 Online')
        now=time.monotonic()
        state=self.sessions.get(uid,{})
        if now-state.get('time',0)>600: self.sessions.pop(uid,None); state={}
        mode=state.get('mode','')
        if cmd in ('/start','/panel','/tools','/cancel') or key in ('home','ui:home'):
            self.sessions.pop(uid,None)
            if cmd in ('/start','/cancel'): bot.jobs.pop(uid,None)
            return await card('Home','<b>Choose a workspace</b>\nOpen a section below or paste Telegram links. Use /cancel to reset.',home(admin))
        if cmd=='/admin' or key.startswith('admin') or (not q and mode.startswith('admin:') and not cmd):
            if not admin: return await send('Admin access required.')
            return await self.admin(uid,'admin' if cmd else key or mode,m)
        if key.startswith('section:') or key.startswith('mode:'): self.sessions.pop(uid,None)
        if key=='profile':
            self.sessions.pop(uid,None)
            return await card('Profile',f"<b>{user['tier']} plan</b> · Telegram ID <code>{uid}</code>\n{user['used']} of {user['quota']} tasks today · {min(user['mb'],self.cfg['MB'])} MB per job\nDaily reset at 00:00 UTC. You are already signed in through Telegram.",[[b('Optional contact check','verify')],BACK])
        if key=='help' or cmd=='/help':
            self.sessions.pop(uid,None)
            return await card('Help','<b>How can we help?</b>\nSelect a guide below. /panel opens home and /cancel clears pending inputs.',grid([b(name,'guide:'+name) for name in SECTIONS])+[BACK])
        if key.startswith('guide:') and key[6:] in SECTIONS:
            self.sessions.pop(uid,None)
            group=key[6:]
            text,keys=guide(group)
            return await card(group,'<b>'+group+' · User manual</b>\n'+text,keys)
        if key.startswith('section:'):
            group=key[8:]
            if group not in SECTIONS: return
            self.sessions.pop(uid,None)
            return await card(group,'<b>'+group+'</b>\n'+INFO[group],section(group))
        if key.startswith('mode:'):
            mode=key[5:]
            if mode not in LABELS or not self.cfg[mode]: return await send('Tool unavailable.',[BACK])
            if mode=='links':
                self.sessions.pop(uid,None)
                return await card('Links','<b>Link export</b>\nPaste links or send a TXT/CSV list. Use /export to reopen your latest batch.',[nav('Links')])
            state={'mode':mode,'time':now,'items':[],'nonce':secrets.token_hex(5)}
            self.sessions[uid]=state
            hint={'merge':'Send 2–10 PDFs in order, then tap Done.','imagespdf':'Send 1–10 images in order, then tap Done.','rename':'Send the original file, then type the new name.','save':'Forward a permitted text message.','chat':'Send your Telegram Desktop single-chat result.json.','txt':'Send a text PDF or DOCX.','docx':'Send TXT or a text PDF.','docpdf':'Send TXT or DOCX.'}
            group=group_for(mode)
            tip=hint.get(mode,'Upload one file.')
            if mode=='publicpost': tip='Paste one public post URL like <code>https://t.me/channelname/123</code>. Telegram must allow forwarding. No invite links or private chats.'
            if mode=='chat': tip='Upload <code>result.json</code> from your own Telegram Desktop single-chat export. For a single message choose Forward → TXT instead.'
            return await card(group,f'<b>{LABELS[mode]}</b>\n{tip}\n\n<i>10 minutes · /cancel to exit</i>',[[b('Forward → TXT','mode:save','success')],nav(group)] if mode=='chat' else [nav(group)])
        if m.get('has_protected_content') and not q: return await send('Protected content is unavailable.')
        if key.startswith('done:'):
            if state.get('nonce')!=key[5:] or mode not in MULTI: return await send('This selection expired.')
            if len(state['items'])<(2 if mode=='merge' else 1) or (mode=='rename' and 'name' not in state): return await send('Complete the required inputs first.')
        elif key or cmd=='/export' or not mode:
            if not self.cfg['links']: return await send('Links disabled.',[BACK])
            if key.startswith(('admin','tool:','ui:tools')): return
            if key and not (key.startswith(('ui:','urls:','names:','named:')) or ':' in key): return
            if key=='ui:retry' and uid not in bot.jobs: return await send('No link batch yet.')
            if key and key!='ui:retry' or cmd in ('/export','/emojiid'):
                async with self.legacy: return await asyncio.to_thread(bot.handle,u)
            if not key and body and not bot.extract(body,max_links=500) and not m.get('document'): return await send('Paste a Telegram link or choose a tool.',home(admin))
            if not key and not body and not m.get('document'): return await send('Select a tool first.',home(admin))
            if m.get('document',{}).get('file_size',0)>min(user['mb'],self.cfg['MB'])*1048576: return await send('File too large.')
            u['_utility']=True
            return await self.enqueue(u['update_id'],uid,user,{'mode':'links','update':u})
        elif mode=='publicpost':
            state['post']=parse_post(body)
            if not state['post']: return await send('Send a public post link like https://t.me/channelname/123. Private links are unsupported.',[BACK])
        elif mode=='save':
            if not m.get('forward_origin') or not body: return await send('Forward a shareable text message.')
            state['body']=body
        elif mode=='rename' and state['items'] and 'name' not in state:
            try: state['name']=safe_name(body)
            except ValueError: return await send('Use a short filename without slashes.')
            return await send('Send a custom thumbnail image, or finish without one.',[[b('No thumbnail','done:'+state['nonce'])],BACK])
        else:
            item=m.get('document') or (m.get('photo') or [None])[-1]
            if not item: return await send('Send a document or photo.')
            if len(state['items'])>=10: return await send('Maximum 10 inputs. Tap Done.')
            limit=min(user['mb'],self.cfg['MB'])*1048576
            if sum(i.get('file_size',0) for i in state['items'])+item.get('file_size',limit+1)>limit: return await send('Batch exceeds your input limit.')
            state['items'].append(item)
            if mode in ('merge','imagespdf'):
                return await send(f"{len(state['items'])} added. Send more or finish.",[[b('Done','done:'+state['nonce'],'success')],BACK])
            if mode=='rename' and len(state['items'])==1: return await send('Type the new filename, keeping the same extension.')
        if not self.cfg.get(mode): return await send('Tool disabled.')
        state['limit']=min(user['mb'],self.cfg['MB'])*1048576
        self.sessions.pop(uid,None)
        await self.enqueue(u['update_id'],uid,user,state)

    async def run(self):
        for row in await self.db.all('SELECT * FROM settings'): self.cfg[row['key']]=row['value']
        self.me=await asyncio.to_thread(bot.startup)
        try: await asyncio.wait_for(apply_brand(self.tg,self.me),25)
        except Exception as e: self.error(e,'brand')
        try: await asyncio.wait_for(emoji.load(self.tg),8)
        except Exception as e: self.error(e,'custom_emoji')
        try: await self.tg.connect()
        except Exception as e: self.error(e,'optional_transport')
        workers=[asyncio.create_task(self.worker()) for _ in range(max(1,min(4,int(os.getenv('WORKERS','2')))))]
        offset=0
        ready=False
        try:
            while True:
                try:
                    updates=await self.tg.call('getUpdates',offset=offset,timeout=20 if ready else 3,allowed_updates=['message','callback_query'])
                    if not ready:
                        ready=True
                        logging.info('Utility polling connected successfully.')
                        await asyncio.to_thread(bot.notify_startup,self.me)
                    for update in updates:
                        if len(self.bg)>=64: await asyncio.wait(self.bg,return_when=asyncio.FIRST_COMPLETED)
                        task=asyncio.create_task(self.dispatch(update))
                        self.bg.add(task)
                        task.add_done_callback(self.bg.discard)
                    if updates: offset=updates[-1]['update_id']+1
                    for uid,state in list(self.sessions.items()):
                        if time.monotonic()-state['time']>600: self.sessions.pop(uid,None)
                except Exception as e:
                    self.error(e,'poll')
                    await asyncio.sleep(4)
        finally:
            if self.campaign: self.campaign.cancel()
            for task in list(self.bg): task.cancel()
            await asyncio.gather(*self.bg,return_exceptions=True)
            with contextlib.suppress(asyncio.TimeoutError): await asyncio.wait_for(self.queue.join(),12)
            for task in workers: task.cancel()
            await asyncio.gather(*workers,return_exceptions=True)
            if self.tg.mt: await self.tg.mt.disconnect()

async def main():
    path=Path(os.environ.get('DB_PATH',str(Path.home()/'tgstudio.sqlite3')))
    path.parent.mkdir(parents=True,exist_ok=True)
    db=Store(path)
    await db.open()
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as http:
            app=App(db,Telegram(bot.TOKEN,http),bot.ALLOWED)
            task=asyncio.create_task(app.run())
            for sig in (signal.SIGTERM,signal.SIGINT): asyncio.get_running_loop().add_signal_handler(sig,task.cancel)
            with contextlib.suppress(asyncio.CancelledError): await task
    finally: await db.db.close()

if __name__=='__main__': asyncio.run(main())
