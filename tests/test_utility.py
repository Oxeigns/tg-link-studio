import unittest, tempfile, os, asyncio, io
from pathlib import Path
from unittest.mock import AsyncMock,patch
from PIL import Image
from pypdf import PdfReader
from utility.database.store import Store
from utility.services.jobs import convert,process
with patch.dict(os.environ,{'BOT_TOKEN':'mock'}):
    from utility.app import App
class Checks(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=Store(self.root/'db')
        await self.db.open()
        self.tg=AsyncMock()
        self.tg.send.return_value={'message_id':7}
        self.app=App(self.db,self.tg,{42})
    async def asyncTearDown(self):
        await self.db.db.close()
        self.tmp.cleanup()
    async def test_quota(self):
        await self.db.touch(9,'user')
        self.assertIsNone(await self.db.reserve(1,9,'jpg',1,0))
        self.assertTrue(await self.db.reserve(1,9,'jpg',1,0))
        await self.db.finish(1,False)
        await self.db.finish(1,False)
        self.assertEqual((await self.db.profile(9))['used'],0)
        await self.db.reserve(2,9,'jpg',1,0)
        await self.db.finish(2,True)
        self.assertTrue(await self.db.reserve(3,9,'jpg',1,0))
    async def test_admin(self):
        await self.app.admin(12,'admin:set:Public:0',{})
        self.assertTrue(self.app.cfg['Public'])
        await self.app.admin(42,'admin:set:Public:0',{})
        self.assertEqual((await self.db.one("SELECT value FROM settings WHERE key='Public'"))[0],0)
    async def test_images(self):
        Image.new('RGB',(120,120),'red').save(self.root/'input-00.png')
        for mode in ['ico','strip','low','medium','high','png','webp','jpg']:
            with Image.open(await convert(mode,self.root)) as im:
                self.assertFalse(im.getexif())
                im.load()
    async def test_pdf(self):
        import zipfile
        for i in range(2): Image.new('RGB',(100,100),'blue').save(self.root/f'input-0{i}.jpg')
        pdf=await convert('imagespdf',self.root)
        for p in self.root.glob('*.jpg'): p.unlink()
        for i in range(2): (self.root/f'input-0{i}.pdf').write_bytes(pdf.read_bytes())
        self.assertEqual(len(PdfReader(await convert('merge',self.root)).pages),4)
        self.assertEqual(len(PdfReader(await convert('pdfsmall',self.root)).pages),2)
        with zipfile.ZipFile(await convert('split',self.root)) as z: self.assertEqual(len(z.namelist()),2)
    async def test_document(self):
        (self.root/'input-00.txt').write_text('test नमस्ते')
        self.assertEqual(len(PdfReader(await convert('docpdf',self.root)).pages),1)
    async def test_cleanup(self):
        seen=[]
        async def download(item,path,*args):
            seen.append(path)
            path.write_bytes(b'abc')
        self.tg.download.side_effect=download
        self.tg.deliver.side_effect=ValueError()
        with self.assertRaises(ValueError):
            await process(self.tg,1,dict(items=[{'file_name':'a.txt'}],mode='zip',limit=100),1)
        self.assertFalse(seen[0].parent.exists())
    async def test_home(self):
        await self.app.dispatch({'message':{'chat':{'id':7,'type':'private'},'from':{'id':7},'text':'/start'}})
        self.assertIn('Images',str(self.tg.card.call_args))
        self.assertNotIn('Admin',str(self.tg.card.call_args))
    async def test_broadcast_confirmation(self):
        await self.app.admin(42,'admin:preview',{'message_id':8})
        self.assertEqual(self.tg.call.call_count,1)
        self.assertIsNone(self.app.campaign)
        await self.app.admin(42,'admin:go:invalid:copyMessage',{})
        self.assertIsNone(self.app.campaign)
        await self.app.admin(42,'admin',{})
        self.assertNotIn(42,self.app.sessions)
    async def test_restart_refund(self):
        await self.db.touch(12,'a')
        await self.db.reserve(34,12,'jpg',1,0)
        await self.db.db.close()
        await self.db.open()
        self.assertEqual((await self.db.profile(12))['used'],0)
    async def test_delivery(self):
        async def download(item,path,*args):
            path.write_bytes(b'test')
        self.tg.download.side_effect=download
        await self.db.touch(19,'abc')
        await self.app.enqueue(100,19,await self.db.profile(19),{'mode':'zip','items':[{'file_name':'test.txt'}],'limit':1024})
        task=asyncio.create_task(self.app.worker())
        await asyncio.wait_for(self.app.queue.join(),10)
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
        self.assertEqual(self.tg.deliver.call_count,1)
        self.assertFalse(self.tg.deliver.call_args.args[1].exists())
        self.assertEqual((await self.db.profile(19))['used'],1)
    async def test_visual_menu_and_old_chat_buttons(self):
        for key in ('home','section:Chats','guide:Chats','tool:chat','mode:save'):
            await self.app.dispatch({'callback_query':{'from':{'id':7},'message':{'chat':{'type':'private','id':7},'photo':[{}],'message_id':11},'data':key,'id':'c'}})
            self.assertEqual(self.tg.card.call_args.args[-1],11)
        self.assertEqual(self.app.sessions[7]['mode'],'save')
    async def test_visual_payload(self):
        for data in ('admin:set:Public:0','mode:zip'):
            await self.app.dispatch({'message':{'chat':{'type':'private','id':7},'from':{'id':7},'web_app_data':{'data':data}}})
        self.assertTrue(self.app.cfg['Public'])
        self.assertEqual(self.app.sessions[7]['mode'],'zip')
    async def test_contact_check(self):
        await self.app.dispatch({'message':{'chat':{'type':'private','id':7},'from':{'id':7},'contact':{'user_id':8,'phone_number':'dummy'}}})
        self.assertIn('does not match',self.tg.call.call_args.kwargs['text'])
        self.assertNotIn('dummy',str(dict(await self.db.profile(7))))
    async def test_card_transport(self):
        from utility.services.telegram import Telegram
        tg=Telegram('mock',None)
        tg.call=AsyncMock(return_value={'photo':[{'file_id':'cached'}]})
        await tg.card(7,'Chats','Chat',[])
        self.assertEqual(tg.call.call_args.args[0],'sendPhoto')
        await tg.card(7,'Chats','New',[],5)
        self.assertEqual(tg.call.call_args.args[0],'editMessageMedia')
        self.assertEqual(tg.call.call_args.kwargs['media']['media'],'cached')
