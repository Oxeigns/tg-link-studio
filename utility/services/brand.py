import asyncio, logging
from io import BytesIO
from PIL import Image, ImageDraw

NAME='SaveKit • Media Saver, PDF & File Converter'
ABOUT='Save shareable posts by link. Compress photos, merge PDFs, convert files and export chat text. Tap /start.'
DESCRIPTION=('SaveKit • Media & file tools\n\n'
             '🔗 Forward a shareable public Telegram post by link\n'
             '🖼 Compress photos and convert JPG, PNG, WEBP or ICO\n'
             '📄 Merge, split and compress PDFs\n'
             '📦 ZIP or rename a file and export chat text\n\n'
             'Tap Start to choose a tool. No OTP or password required. Private and protected posts are excluded.')

def icon():
    im=Image.new('RGB',(1024,1024))
    d=ImageDraw.Draw(im)
    for i in range(1024):
        t=i/1023
        d.line((0,i,1024,i),fill=(int(16+2*t),int(46-27*t),int(84-43*t)))
    for i,color in enumerate(('#24558c','#398aca','#6bf3ce')):
        x,y=226+i*51,320-i*54
        d.rounded_rectangle((x,y,x+464,y+498),radius=105,fill=color,outline='#102641',width=16)
    d.rounded_rectangle((521,310,599,535),39,fill='#102641')
    d.line([(438,438),(560,560),(682,438)],fill='#102641',width=76,joint='curve')
    for x,y in [(438,438),(682,438),(560,560)]:
        d.ellipse((x-37,y-37,x+37,y+37),fill='#102641')
    d.rounded_rectangle((426,619,694,651),16,fill='#102641')
    buf=BytesIO()
    im.resize((640,640),Image.Resampling.LANCZOS).save(buf,'JPEG',quality=95)
    return buf.getvalue()

async def apply_brand(tg,me):
    if me.get('username','').lower()!='dsa_telegram_re_bot': return
    # A one-time migration. Do not keep overwriting later owner edits.
    if (await tg.call('getMyShortDescription')).get('short_description')==ABOUT:
        logging.info('SaveKit brand already configured.')
        return
    await tg.call('setMyName',name=NAME)
    await tg.call('setMyDescription',description=DESCRIPTION)
    logging.info('SaveKit name and description accepted.')
    await tg.call('setMyProfilePhoto',{'avatar':('savekit.jpg',await asyncio.to_thread(icon))},
                  photo={'type':'static','photo':'attach://avatar'})
    logging.info('SaveKit avatar accepted.')
    await tg.call('setMyShortDescription',short_description=ABOUT)
    name=await tg.call('getMyName')
    desc=await tg.call('getMyDescription')
    about=await tg.call('getMyShortDescription')
    account=await tg.call('getMe')
    photos=await tg.call('getUserProfilePhotos',user_id=account['id'],limit=1)
    logging.info('SaveKit profile check name=%s description=%s about=%s photo=%s',
        name.get('name')==NAME,desc.get('description')==DESCRIPTION,
        about.get('short_description')==ABOUT,photos.get('total_count',0)>0)
