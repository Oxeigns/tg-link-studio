import unittest,io,zipfile,os,json
from unittest.mock import patch
import studio
from PIL import Image
class StudioTest(unittest.TestCase):
    def test_media(self):
        src=io.BytesIO()
        Image.new('RGBA',(150,120),'blue').save(src,'PNG')
        for mode in ['small','balanced','jpg','png','webp','imagepdf','zip']:
            out=studio.run(mode,'pic.png',src.getvalue())
            if mode=='zip':
                self.assertEqual(zipfile.ZipFile(io.BytesIO(out)).read('file.png'),src.getvalue())
            elif mode=='imagepdf': self.assertTrue(out.startswith(b'%PDF'))
            else: Image.open(io.BytesIO(out)).verify()
    def test_docs(self):
        data='नमस्ते Telegram'.encode()
        doc=studio.run('docx','input.txt',data)
        self.assertEqual(studio.run('txt','input.docx',doc),data)
        self.assertIn(data,studio.run('chat','result.json',json.dumps({'messages':[{'text':data.decode()}]}).encode()))
    def test_isolation(self):
        with patch.dict(os.environ,{'BOT_TOKEN':'mock'}):
            import bot
        with patch.object(bot,'ALLOWED',{42}),patch.object(bot,'api') as api,patch.dict(studio.flags,Public=True),patch.dict(studio.pending,{},clear=True):
            def click(uid,action):
                bot.handle({'callback_query':{'id':'q','data':action,'from':{'id':uid},'message':{'chat':{'type':'private','id':uid}}}})
            self.assertTrue(bot.access(7))
            click(7,'admin:Public:0')
            self.assertTrue(studio.flags['Public'])
            click(7,'tool:zip')
            self.assertEqual(studio.pending[7][0],'zip')
            self.assertNotIn(42,studio.pending)
            click(42,'admin:Public:0')
            self.assertFalse(bot.access(7))
            self.assertTrue(bot.access(42))
