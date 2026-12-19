import asyncio, aiohttp, json, os
from utility.services import emoji

class APIError(Exception):
    def __init__(self,code):
        self.code=code
        super().__init__(str(code))

class Telegram:
    def __init__(self,token,http):
        self.token,self.http=token,http
        self.mt=None
        self.photos={}

    async def connect(self):
        if not (os.getenv('API_ID') and os.getenv('API_HASH')): return
        from telethon import TelegramClient
        from telethon.sessions import MemorySession
        client=TelegramClient(MemorySession(),int(os.environ['API_ID']),os.environ['API_HASH'],receive_updates=False)
        await client.start(bot_token=self.token)
        self.mt=client

    async def call(self,method,files=None,**data):
        markup=data.get('reply_markup',{})
        keys=markup.get('inline_keyboard') if isinstance(markup,dict) else None
        if keys and emoji.CATALOG:
            decorated=emoji.decorate(keys)
            if decorated!=keys:
                try:
                    return await self._request(method,files,**dict(data,reply_markup={'inline_keyboard':decorated}))
                except APIError as e:
                    if e.code!=400: raise
        return await self._request(method,files,**data)

    async def _request(self,method,files=None,**data):
        for attempt in range(4):
            form=aiohttp.FormData()
            for k,v in data.items():
                form.add_field(k,json.dumps(v) if isinstance(v,(list,dict,bool)) else str(v))
            for k,(name,raw) in (files or {}).items():
                form.add_field(k,raw,filename=name,content_type='image/jpeg' if k in ('thumbnail','avatar') else 'application/octet-stream')
            async with self.http.post(f'https://api.telegram.org/bot{self.token}/{method}',data=form) as r:
                obj=await r.json(content_type=None)
            if obj.get('ok'): return obj['result']
            code=obj.get('error_code',r.status)
            delay=obj.get('parameters',{}).get('retry_after',2)
            if code!=429 or delay>90 or attempt==3: raise APIError(code)
            await asyncio.sleep(delay+1)

    async def send(self,uid,text,keys=None):
        return await self.call('sendMessage',chat_id=uid,text=text,**({'reply_markup':{'inline_keyboard':keys}} if keys else {}))

    async def card(self,uid,group,caption,keys,mid=None):
        from utility.handlers.cards import art
        markup={'inline_keyboard':keys}
        try:
            photo=self.photos.get(group)
            if not photo:
                image=await asyncio.to_thread(art,group)
            if mid:
                media={'type':'photo','media':photo or 'attach://header','caption':caption,'parse_mode':'HTML'}
                reply=await self.call('editMessageMedia',None if photo else {'header':('guide.jpg',image)},
                    chat_id=uid,message_id=mid,media=media,reply_markup=markup)
            else:
                reply=await self.call('sendPhoto',None if photo else {'photo':('guide.jpg',image)},
                    chat_id=uid,caption=caption,parse_mode='HTML',reply_markup=markup,**({'photo':photo} if photo else {}))
            if isinstance(reply,dict) and reply.get('photo'):
                self.photos[group]=reply['photo'][-1]['file_id']
            return reply
        except (APIError,OSError,RuntimeError):
            self.photos.pop(group,None)
            return await self.call('sendMessage',chat_id=uid,text=caption,parse_mode='HTML',reply_markup=markup)

    async def edit(self,uid,mid,text):
        try: await self.call('editMessageText',chat_id=uid,message_id=mid,text=text)
        except Exception: pass

    async def download(self,item,path,limit,progress):
        info=await self.call('getFile',file_id=item['file_id'])
        size=info.get('file_size',0)
        if size>limit: raise ValueError()
        async with self.http.get(f"https://api.telegram.org/file/bot{self.token}/{info['file_path']}") as r:
            r.raise_for_status()
            with path.open('wb') as dest:
                async for chunk in r.content.iter_chunked(65536):
                    if dest.tell()+len(chunk)>limit: raise ValueError()
                    dest.write(chunk)
                    await progress(dest.tell(),size)

    async def deliver(self,uid,path,name,thumb,caption):
        if self.mt and not thumb.exists():
            from telethon.errors import FloodWaitError
            try:
                peer=await self.mt.get_input_entity(uid)
            except ValueError: peer=None
            if peer:
                for i in range(2):
                    try:
                        await self.mt.send_file(peer,str(path),caption=caption,force_document=True,
                            attributes=[__import__('telethon').types.DocumentAttributeFilename(name)])
                        return
                    except FloodWaitError as e:
                        if i or e.seconds>90: raise
                        await asyncio.sleep(e.seconds+1)
        files={'document':(name,path.read_bytes())}
        if thumb.exists(): files['thumbnail']=('thumb.jpg',thumb.read_bytes())
        await self.call('sendDocument',files,chat_id=uid,caption=caption)
