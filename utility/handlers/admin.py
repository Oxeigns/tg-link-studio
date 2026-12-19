import asyncio, time, psutil, shutil, re, secrets
from utility.handlers.menu import b,grid,ADMIN,admin_menu,LABELS
from utility.services.telegram import APIError
from utility.database.store import today

class Admin:
    async def broadcast(self,uid,source,kind):
        sent=blocked=failed=0
        status=await self.tg.send(uid,'Broadcast starting…')
        last=time.monotonic()
        cursor=0
        try:
            while True:
                users=await self.db.all('SELECT id FROM users WHERE id>? AND banned=0 AND blocked=0 ORDER BY id LIMIT 100',(cursor,))
                if not users: break
                for user in users:
                    cursor=user['id']
                    try:
                        await self.tg.call(kind,chat_id=cursor,from_chat_id=uid,message_id=source)
                        sent+=1
                    except APIError as e:
                        if e.code==403:
                            blocked+=1
                            await self.db.write('UPDATE users SET blocked=1 WHERE id=?',(cursor,))
                        else: failed+=1
                    except Exception: failed+=1
                    if time.monotonic()-last>5:
                        await self.tg.edit(uid,status['message_id'],f'Sent {sent} · Blocked {blocked} · Failed {failed}')
                        last=time.monotonic()
                    await asyncio.sleep(.15)
        finally:
            await self.tg.edit(uid,status['message_id'],f'Finished · Sent {sent} · Blocked {blocked} · Failed {failed}')

    async def admin(self,uid,key,msg):
        if uid not in self.admins: return
        db=self.db
        async def send(text,keys=None):
            return await self.tg.send(uid,text,(keys or [])+[ADMIN])
        def prompt(mode):
            self.sessions[uid]={'mode':'admin:'+mode,'time':time.monotonic()}
        def toggle(k):
            return b(('🟢 ' if self.cfg[k] else '⚪ ')+LABELS.get(k,k),f'admin:set:{k}:{1-self.cfg[k]}')
        if key=='admin':
            self.sessions.pop(uid,None)
            return await self.tg.card(uid,'Admin','<b>Administration</b>\nManage users, plans and features.',admin_menu())
        parts=key.split(':')
        action=parts[1]
        text=msg.get('text','').strip()
        if action=='set':
            k,v=parts[2:]
            if k not in [*LABELS,'Public','Maintenance','FSub'] or v not in ('0','1'): return
            if k=='FSub' and v=='1' and not await db.one('SELECT 1 FROM channels'): return await send('Add a channel first.')
            await self.setting(k,int(v))
            action='fsub' if k=='FSub' else 'features'
        if action=='features':
            return await send('Tap a switch to change it. Maintenance allows admins only.',grid([toggle(k) for k in ['Public','Maintenance',*LABELS]]))
        if action=='stats':
            row=await db.one('SELECT count(*) total,sum(last_seen>?) active FROM users',(int(time.time())-86400,))
            tasks=await db.one("SELECT count(*) n FROM jobs WHERE day=? AND state='done'",(today(),))
            return await send(f"Users {row['total']} · 24h active {row['active'] or 0}\nToday completed {tasks['n']} · Queue {self.queue.qsize()}\nCPU {psutil.cpu_percent()}% · RAM {psutil.virtual_memory().percent}%\nDisk free {shutil.disk_usage('/tmp').free//1048576} MB · Uptime {int(time.monotonic()-self.start)}s\nTelegram Bot API connected · Telethon {'connected' if self.tg.mt else 'off'}",[[b('Refresh','admin:stats')]])
        if action=='logs':
            return await self.tg.call('sendDocument',{'document':('errors.jsonl',('\n'.join(self.errors) or '{}').encode())},chat_id=uid)
        if action in ('plans','limits'):
            tiers=await db.all('SELECT * FROM tiers')
            info='\n'.join(f"{r['name']} · {r['quota']}/day · {r['mb']} MB" for r in tiers)
            prompt('config')
            return await send(info+f"\nGlobal {self.cfg['MB']} MB · cooldown {self.cfg['Gap']}s\nSend Free 15 10 or VIP 100 20 for daily tasks and MB. Send Global 20 5 for MB and cooldown seconds.")
        if action=='config':
            match=re.fullmatch(r'(Free|VIP|Global) (\d{1,5}) (\d{1,4})',text)
            if not match: return await send('Use Free 15 10, VIP 100 20 or Global 20 5.')
            name,a,c=match.groups()
            a,c=int(a),int(c)
            if name=='Global' and 1<=a<=20 and 0<=c<=3600:
                await self.setting('MB',a)
                await self.setting('Gap',c)
            elif name!='Global' and 1<=a<=10000 and 1<=c<=20:
                await db.write('UPDATE tiers SET quota=?,mb=? WHERE name=?',(a,c,name))
            else: return await send('Use 1–20 MB, 1–10000 tasks, or 0–3600 seconds.')
            self.sessions.pop(uid,None)
            return await send('Limits updated.')
        if action=='user':
            prompt('find')
            return await send('Send a user ID or @username.')
        if action in ('find','ban','tier'):
            if action=='find':
                u=await db.one('SELECT id FROM users WHERE CAST(id AS TEXT)=? OR (username=? AND username!="") ORDER BY last_seen DESC LIMIT 1',(text,text.lstrip('@').lower()))
                if not u: return await send('No matching bot user.')
                target=u['id']
                self.sessions.pop(uid,None)
            else:
                target=int(parts[2])
                if target in self.admins: return await send('Admin accounts are protected.')
                if action=='ban' and parts[3] in ('0','1'): await db.write('UPDATE users SET banned=? WHERE id=?',(int(parts[3]),target))
                if action=='tier' and parts[3] in ('Free','VIP'): await db.write('UPDATE users SET tier=? WHERE id=?',(parts[3],target))
            u=await db.profile(target)
            if not u: return
            tier='VIP' if u['tier']=='Free' else 'Free'
            return await send(f"{target} · {u['username']} · {u['tier']}\nToday {u['used']}/{u['quota']} · {u['mb']} MB",[[b('Unban' if u['banned'] else 'Ban',f"admin:ban:{target}:{1-u['banned']}"),b('Set '+tier,f'admin:tier:{target}:{tier}')]])
        if action in ('fsub','addchannel','remove'):
            if action=='remove':
                await db.write('DELETE FROM channels WHERE chat=?',(parts[2],))
                if not await db.one('SELECT 1 FROM channels'): await self.setting('FSub',0)
            if action=='addchannel':
                if not re.fullmatch(r'@[a-zA-Z0-9_]{4,32}',text): return await send('Use a public @channel or @group.')
                try:
                    status=await self.tg.call('getChatMember',chat_id=text,user_id=self.me['id'])
                    if status['status'] not in ('administrator','creator'): raise ValueError()
                except Exception: return await send('Make the bot an admin there first.')
                await db.write('INSERT OR REPLACE INTO channels VALUES(?,?)',(text.lower(),'https://t.me/'+text[1:]))
            prompt('addchannel')
            keys=[[toggle('FSub')]]+[[b('Remove '+r['chat'],'admin:remove:'+r['chat'])] for r in await db.all('SELECT * FROM channels')]
            return await send('Send @channel to add a public channel or group. The bot must be an admin.',keys)
        if action=='broadcast':
            prompt('preview')
            return await send('Send one message, photo, document or forward to preview. No recipients yet.')
        if action=='preview':
            if msg.get('has_protected_content') or not msg.get('message_id'): return await send('Choose a shareable message.')
            nonce=secrets.token_hex(5)
            await self.tg.call('copyMessage',chat_id=uid,from_chat_id=uid,message_id=msg['message_id'])
            self.sessions[uid]={'mode':'admin:waiting','nonce':nonce,'source':msg['message_id'],'time':time.monotonic()}
            return await send('Confirm broadcast to all unblocked, non-banned users.',[[b('Send copy','admin:go:'+nonce+':copyMessage','danger'),b('Forward','admin:go:'+nonce+':forwardMessage','danger')],[b('Cancel','admin')]])
        if action=='go':
            state=self.sessions.get(uid,{})
            if state.get('nonce')!=parts[2] or parts[3] not in ('copyMessage','forwardMessage'): return await send('Expired confirmation.')
            if self.campaign and not self.campaign.done(): return await send('A broadcast is running.')
            self.sessions.pop(uid,None)
            self.campaign=asyncio.create_task(self.broadcast(uid,state['source'],parts[3]))
