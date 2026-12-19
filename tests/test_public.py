from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from utility.services.public_posts import parse_post,forward_public
from utility.services.brand import NAME,ABOUT,DESCRIPTION,icon
class PublicPostTests(IsolatedAsyncioTestCase):
    def test_parse(self):
        self.assertEqual(parse_post('https://t.me/ChannelName/43'),('@channelname',43))
        for s in ['t.me/c/3906721548/20853','t.me/+invite','t.me/channelname','https://evil.org/channel/23','t.me/channel/2?comment=9']:
            self.assertIsNone(parse_post(s))
    async def test_protected(self):
        tg=AsyncMock()
        for meta in [dict(type='channel',username='channel',has_protected_content=True),dict(type='channel'),dict(type='private',username='channel')]:
            tg.call.return_value=meta
            with self.assertRaises(PermissionError): await forward_public(tg,7,('@channel',32))
        self.assertTrue(all(c.args[0]=='getChat' for c in tg.call.call_args_list))
    async def test_share(self):
        tg=AsyncMock()
        tg.call.return_value=dict(type='channel',username='channel')
        await forward_public(tg,7,('@channel',32))
        tg.call.assert_called_with('forwardMessage',chat_id=7,from_chat_id='@channel',message_id=32)
    def test_brand(self):
        self.assertTrue(len(NAME)<=64 and len(ABOUT)<=120 and len(DESCRIPTION)<=512)
        self.assertTrue(icon().startswith(b'\xff\xd8'))
