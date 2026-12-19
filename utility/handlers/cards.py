"""Render tutorial artwork locally without sending user content to third parties."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from utility.handlers.menu import b,SECTIONS,LABELS

GUIDES={
'Home':('SaveKit','#87e8cd','Choose a section','Select your tool','Send a file or link'),
'Images':('Image studio','#afbdff','Choose quality or format','Send the original image','Download your image'),
'PDF':('PDF studio','#ffa995','Select a PDF tool','Send pages in order','Tap Done for a batch'),
'Documents':('Documents','#9bd2ff','Choose the output','Upload a text document','Check the converted text'),
'Files':('File tools','#f3cb83','Choose ZIP or Rename','Upload as a file','Follow the chat prompts'),
'Chats':('Message saver','#98ebba','Choose Save by link','Paste a public post link','Receive the shared post'),
'Links':('Link studio','#bda7fa','Paste Telegram links','Pick columns and format','Download the list'),
'Help':('User manual','#8bdef4','Choose a topic below','Read the file requirements','Open the tool directly'),
'Profile':('My account','#ffd18d','Check your plan','Review your daily usage','See the upload limit'),
'Admin':('Admin console','#eab1ff','Select a control','Review current settings','Confirm broadcasts'),
}
INFO={
'Images':'Send a static JPG, PNG, WEBP or ICO, up to 16 MP. Send as a file for best quality. High compression gives smaller JPEGs. Remove EXIF creates a clean PNG.',
'PDF':'Merge 2–10 PDFs or combine 1–10 images. Send in order, then tap Done. Split returns a ZIP. Use unsigned, unlocked PDFs up to 100 pages.',
'Documents':'Convert text between PDF, Word and UTF-8 TXT. Original layouts and pictures are omitted. Scanned pages need OCR first.',
'Files':'ZIP accepts one document. For Rename, send the file, type the new name, then send a thumbnail or skip it.',
'Chats':'Save by link forwards one public post, including shareable photos, videos, text or files. Private and protected posts are unavailable. For a TXT file, forward text or upload your own Telegram Desktop JSON export.',
'Links':'Paste one or more links. Select Name + Message URL or Only URLs. Numeric links need both IDs. Private posts still require access.',
}
@lru_cache(maxsize=12)
def font(size,bold=False):
    file='NotoSans-'+('Bold' if bold else 'Regular')+'.ttf'
    return ImageFont.truetype(str(next(Path('/usr/share/fonts').rglob(file))),size)
@lru_cache(maxsize=12)
def art(group):
    title,color,*steps=GUIDES[group]
    im=Image.new('RGB',(1080,460),'#101925')
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((15,15,1064,444),36,fill='#172539',outline='#34475b',width=2)
    d.text((59,42),'TG   /   QUICK GUIDE',font=font(23,True),fill=color)
    d.text((55,77),title,font=font(63,True),fill='#f8fbff')
    for i,step in enumerate(steps):
        y=198+i*68
        d.rounded_rectangle((60,y,104,y+44),14,fill=color)
        d.text((82,y+21),str(i+1),font=font(24,True),fill='#102031',anchor='mm')
        d.text((124,y+19),step,font=font(31),fill='#ecf4ff',anchor='lm')
    # Layered file illustration, with a distinct category mark.
    for i,c in enumerate(('#30465e','#496078',color)):
        x=742+i*24;y=156-i*26
        d.rounded_rectangle((x,y,x+210,y+232),31,fill=c)
    marks={'Home':'TG','Images':'IMG','PDF':'PDF','Documents':'DOC','Files':'ZIP','Chats':'TXT','Links':'URL','Help':'?','Profile':'ID','Admin':'ADM'}
    d.text((895,194),marks[group],anchor='mm',font=font(53,True),fill='#192535')
    for y,w in [(260,133),(282,89)]: d.rounded_rectangle((830,y,830+w,y+8),4,fill='#253a50')
    buf=BytesIO()
    im.save(buf,format='JPEG',quality=92)
    return buf.getvalue()

def group_for(mode):
    return next(k for k,v in SECTIONS.items() if mode in v)

def nav(group):
    return [b('‹ '+group,'section:'+group),b('Help','guide:'+group),b('⌂ Home','home','primary')]

def guide(group):
    return INFO[group],[[b('Open '+group,'section:'+group,'success')],[b('‹ All guides','help'),b('⌂ Home','home')]]
