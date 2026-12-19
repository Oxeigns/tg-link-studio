import io
import json
import os
import unittest
from unittest.mock import patch
from core import extract, export
from resolver import PreviewParser, resolve_rows

class ResolutionTest(unittest.TestCase):
    def test_preview_only_matching_posts(self):
        p=PreviewParser('ExampleChat')
        p.feed('<div class="tgme_widget_message" data-post="examplechat/42"></div>'
               '<div class="tgme_widget_message" data-post="ExampleChat/43"></div>'
               '<div class="tgme_widget_message" data-post="other/999"></div>'
               '<div data-post="examplechat/1000"></div>')
        self.assertEqual(max(p.ids),43)
    @patch('resolver.public_post',return_value='42')
    @patch('resolver.chat_metadata',return_value={'id':-1001234567890,'type':'channel','title':'Example'})
    def test_channel_resolution(self,chat,post):
        result=resolve_rows(extract('https://t.me/examplechat'), 'test')[0]
        self.assertEqual(result['message_url'],'https://t.me/examplechat/42')
        self.assertEqual(result['numeric_message_url'],'https://t.me/c/1234567890/42')
        self.assertEqual(result['group_channel_id'],'1234567890')
        self.assertEqual(result['message_id'],'42')
    @patch('resolver.public_post',return_value='')
    @patch('resolver.chat_metadata',return_value={})
    def test_unavailable_has_no_fabricated_ids(self,chat,post):
        result=resolve_rows(extract('https://t.me/examplechat'), 'test')[0]
        self.assertEqual(result['message_id'],'')
        self.assertEqual(result['group_channel_id'],'')
        self.assertEqual(result['numeric_message_url'],'')
    def test_all_formats(self):
        rows=extract('https://t.me/c/1234567890/42')
        for fmt in ('json','csv','txt','pdf','docx','xlsx'):
            with self.subTest(fmt=fmt):
                data=export(rows,fmt)
                self.assertTrue(data)
                if fmt=='pdf': self.assertTrue(data.startswith(b'%PDF'))
                if fmt in ('docx','xlsx'): self.assertTrue(data.startswith(b'PK'))
                if fmt=='json': self.assertEqual(json.loads(data)['records'][0]['message_id'],'42')
    def test_bulk_limit(self):
        links=' '.join(f'https://t.me/c/1234567890/{i}' for i in range(1,501))
        self.assertEqual(len(extract(links,max_links=500)),500)

class BotFlowTest(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ,{'BOT_TOKEN':'test','ALLOWED_USER_IDS':'42'}):
            import bot
        self.bot=bot
        bot.TOKEN='test'; bot.ALLOWED={42}; bot.jobs.clear()
    def message(self,text):
        return {'message':{'from':{'id':42},'chat':{'id':42,'type':'private'},'text':text}}
    def callback(self,data):
        return {'callback_query':{'id':'callback','from':{'id':42},'message':{'chat':{'id':42,'type':'private'}},'data':data}}
    def test_start_multiple_messages_select_send_file(self):
        bot=self.bot
        with patch.object(bot,'api',return_value={}) as api, patch.object(bot,'resolve_rows',side_effect=lambda rows,token:rows):
            bot.handle(self.message('/start'))
            bot.handle(self.message('https://t.me/c/1234567890/12'))
            first=bot.jobs[42][2]
            bot.handle(self.message('https://t.me/c/1234567890/13'))
            job=bot.jobs[42]
            self.assertEqual(len(job[1]),2)
            bot.handle(self.callback(first+':json'))
            self.assertFalse(any(c.args[0]=='sendDocument' for c in api.call_args_list))
            bot.handle(self.callback(job[2]+':json'))
            delivery=[c for c in api.call_args_list if c.args[0]=='sendDocument'][0]
            filename,stream=delivery.args[2]['document']
            self.assertEqual(filename,'telegram-links.json')
            self.assertEqual(json.load(stream)['total_links'],2)
            bot.handle(self.message('/start'))
            self.assertNotIn(42,bot.jobs)

    def test_panel_navigation_and_confirm_clear(self):
        bot=self.bot
        with patch.object(bot,'api',return_value={}) as api, patch.object(bot,'resolve_rows',side_effect=lambda rows,token:rows):
            bot.handle(self.message('/start'))
            home=api.call_args.args[1]
            self.assertIn('TG LINK STUDIO',home['text'])
            markup=json.loads(home['reply_markup'])['inline_keyboard']
            self.assertEqual(markup[0][0]['style'],'primary')
            bot.handle(self.message('https://t.me/c/1234567890/12'))
            job_id=bot.jobs[42][2]
            bot.handle(self.callback('ui:preview:0'))
            self.assertIn('1234567890',api.call_args.args[1]['text'])
            bot.handle(self.callback('ui:clear'))
            self.assertIn('CLEAR BATCH?',api.call_args.args[1]['text'])
            self.assertIn(42,bot.jobs)
            bot.handle(self.callback('ui:confirm:stale'))
            self.assertIn(42,bot.jobs)
            bot.handle(self.callback('ui:confirm:'+job_id))
            self.assertNotIn(42,bot.jobs)

    def test_premium_icons_and_compatibility_fallback(self):
        import panel
        with patch.dict(os.environ,{'PREMIUM_EMOJI_IDS':'{"export":"1234567890"}'}):
            button=panel.button('export','Export','ui:export','success')
            self.assertEqual(button['icon_custom_emoji_id'],'1234567890')
            self.assertEqual(button['style'],'success')
            fallback=panel.plain_keyboard([[button]])[0][0]
            self.assertEqual(fallback['text'],'📥 Export')
            self.assertNotIn('icon_custom_emoji_id',fallback)

    def test_format_buttons_all_six(self):
        import panel
        _,keyboard=panel.formats('abc',extract('https://t.me/c/1234567890/12'))
        actions=[b['callback_data'] for row in keyboard for b in row]
        self.assertEqual({a.split(':')[1] for a in actions if a.startswith('abc:')},set(panel.FORMATS))

    def test_startup_ping_only_authorized_users(self):
        bot=self.bot
        bot.ALLOWED={42,43}
        with patch.dict(os.environ,{'STARTUP_NOTIFY':'1'}), patch.object(bot,'api',return_value={}) as api:
            bot.notify_startup({'username':'example_bot'})
            sent=[c.args[1] for c in api.call_args_list if c.args[0]=='sendMessage']
            self.assertEqual({m['chat_id'] for m in sent},{42,43})
            self.assertTrue(all('IS ONLINE' in m['text'] for m in sent))
            self.assertTrue(all('ui:home' in m['reply_markup'] for m in sent))

    def test_startup_ping_disabled_and_no_ids(self):
        bot=self.bot
        with patch.object(bot,'api') as api, patch.dict(os.environ,{'STARTUP_NOTIFY':'0'}):
            bot.notify_startup({'username':'example_bot'})
            api.assert_not_called()
        bot.ALLOWED=set()
        with patch.object(bot,'api') as api, patch.dict(os.environ,{'STARTUP_NOTIFY':'1'}):
            bot.notify_startup({'username':'example_bot'})
            api.assert_not_called()

    def test_startup_ping_after_first_successful_poll_only(self):
        bot=self.bot
        with patch.object(bot,'startup',return_value={'username':'example_bot'}), \
             patch.object(bot,'api',side_effect=[[],[],KeyboardInterrupt]), \
             patch.object(bot,'notify_startup') as notify:
            with self.assertRaises(KeyboardInterrupt): bot.main()
            self.assertTrue(bot.POLLING_READY)
            notify.assert_called_once_with({'username':'example_bot'})

    def test_ping_and_start_setup_without_authorization(self):
        bot=self.bot
        bot.ALLOWED=set()
        with patch.object(bot,'api',return_value={}) as api:
            bot.handle(self.message('/ping'))
            self.assertIn('online',api.call_args.args[1]['text'])
            bot.handle(self.message('/start'))
            self.assertIn('42',api.call_args.args[1]['text'])

    def test_menu_registration_failure_does_not_block_polling(self):
        bot=self.bot
        with patch.object(bot,'api',side_effect=[{'username':'example_bot'},{'url':''},RuntimeError('test')]):
            self.assertEqual(bot.startup()['username'],'example_bot')

    def test_numeric_link_export(self):
        bot=self.bot
        links=['https://t.me/c/3906721548/20853','https://t.me/c/3723190366/433869','https://t.me/c/2457516914/12154']
        with patch.object(bot,'api',return_value={}) as api:
            bot.handle(self.message(' '.join(links)))
            key=bot.jobs[42][2]
            bot.handle(self.callback('urls:'+key))
            self.assertEqual(api.call_args.args[2]['document'][1].read().decode().splitlines(),links)
            bot.handle(self.callback('names:'+key))
            self.assertIn('named:'+key+':json',api.call_args.args[1]['reply_markup'])
            bot.handle(self.callback('named:'+key+':json'))
            records=json.load(api.call_args.args[2]['document'][1])['records']
            self.assertEqual([r['numeric_message_url'] for r in records],links)
            self.assertEqual(records[0]['chat_name'],'Chat 3906721548')
