import unittest, json
from core import extract, export
class ParserTest(unittest.TestCase):
    def test_private_message_syntax(self):
        r=extract('https://t.me/c/1234567890/42')[0]
        self.assertEqual(r['group_channel_id'],'1234567890')
        self.assertEqual(r['message_id'],'42')
        self.assertEqual(r['bot_api_chat_id'],'-1001234567890')
    def test_dedup(self):
        self.assertEqual(len(extract('https://t.me/examplechat https://t.me/examplechat')),1)
    def test_no_invented_message(self):
        self.assertEqual(extract('https://t.me/examplechat')[0]['message_id'],'')
    def test_json(self):
        self.assertEqual(json.loads(export(extract('https://t.me/examplechat'),'json'))['total_links'],1)
    def test_invite_ignored(self):
        self.assertEqual(extract('https://t.me/+abc123'),[])
if __name__=='__main__': unittest.main()
