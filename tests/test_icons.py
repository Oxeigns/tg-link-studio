from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock,patch
from utility.services import emoji
from utility.handlers.menu import home
from utility.services.telegram import Telegram,APIError

class IconTests(IsolatedAsyncioTestCase):
    async def test_telegram_pack(self):
        mock=AsyncMock()
        mock.call.return_value=[{'emoji':'📸','custom_emoji_id':'123'},{'emoji':'⭐','custom_emoji_id':'456'}]
        with patch.dict(emoji.CATALOG,{},clear=True):
            await emoji.load(mock)
            original=home(True)
            result=emoji.decorate(original)
            self.assertEqual(result[0][0]['icon_custom_emoji_id'],'123')
            self.assertEqual(result[0][0]['text'],'Images')
            self.assertTrue(emoji.verify({'reply_markup':{'inline_keyboard':result}}))
            self.assertNotIn('icon_custom_emoji_id',original[0][0])
    async def test_unsupported(self):
        tg=Telegram('mock',None)
        tg._request=AsyncMock(side_effect=[APIError(400),{}])
        with patch.dict(emoji.CATALOG,{'home':'789'}):
            await tg.send(1,'Menu',[[{'text':'🏠 Home','callback_data':'home'}]])
            self.assertEqual(tg._request.call_count,2)
            self.assertNotIn('icon_custom_emoji_id',tg._request.call_args.kwargs['reply_markup']['inline_keyboard'][0][0])
    async def test_three_requested_packs(self):
        mock=AsyncMock()
        mock.call.side_effect=[{'stickers':[{'custom_emoji_id':str(i),'emoji':'⭐'}]} for i in range(1,4)]+[[]]
        with patch.dict(emoji.CATALOG,{},clear=True):
            await emoji.load(mock)
            self.assertEqual([emoji.CATALOG[k] for k in ('home','help','chats')],['1','2','3'])
