import os, sys, subprocess, time
from collections import Counter
import panel

TOOLS={
    'zip':('🗜 ZIP','zip','Send any file as a document. Already compressed files may grow.'),
    'small':('📉 Small','jpg','JPEG · up to 1280 px · quality 55'),
    'balanced':('⚖ Balanced','jpg','JPEG · up to 2048 px · quality 78'),
    'jpg':('JPG','jpg','Send a JPG, PNG or WebP image.'),
    'png':('PNG','png','Send a JPG, PNG or WebP image.'),
    'webp':('WebP','webp','Send a JPG, PNG or WebP image.'),
    'imagepdf':('Image → PDF','pdf','Send one image for a single-page PDF.'),
    'docx':('Word DOCX','docx','Send a text PDF or UTF-8 TXT. Text only, no original layout or images.'),
    'txt':('Plain TXT','txt','Send a text PDF or DOCX. Text only, no OCR.'),
    'chat':('💬 Chat → TXT','txt','Upload your own single-chat Telegram Desktop JSON export (result.json). Text only. Only upload chats you have permission to process. Never send passwords, login codes or sessions.'),
}
groups={'Images':('small','balanced','jpg','png','webp','imagepdf'),'Documents':('txt','docx'),'Archives':('zip',),'Chats':('chat',)}
flags={k:True for k in ['Public','Links',*groups]}
flags['Public']=os.getenv('PUBLIC_ACCESS','1')=='1'
pending={}
usage=Counter()
last={}

def enabled(mode):
    return any(mode in modes and flags[g] for g,modes in groups.items())

def menu():
    keys=[]
    for group,modes in groups.items():
        if not flags[group]: continue
        for i in range(0,len(modes),2):
            keys.append([panel.button('',TOOLS[m][0],'tool:'+m) for m in modes[i:i+2]])
    return ('<b>🧰 File studio</b>\n\nChoose a tool, then upload one file (10 MB max). Small and Balanced compress photos. For original quality send a document.\n\nStatic JPG, PNG and WebP up to 16 MP. JPEG and PDF use white backgrounds.',keys+[panel.back()])

def dashboard(count):
    keys=[[panel.button('',('🟢 ' if flags[k] else '⚪ ')+k,'admin:'+k+':'+str(int(not flags[k]))) for k in row]
          for row in [('Public','Links'),('Images','Documents'),('Archives','Chats')]]
    return (f'<b>🛡 Admin controls</b>\n\nActive link batches · {count}\nFiles delivered · {usage["files"]}\nLink exports · {usage["links"]}\n\nTap to toggle. 🟢 Enabled · ⚪ Disabled\nSettings and totals reset on restart. Public off allows admins only.',keys+[panel.back()])

def run(mode,name,data):
    result=subprocess.run([sys.executable,os.path.join(os.path.dirname(__file__),'media.py'),mode,'input'+os.path.splitext(name)[1][:16]],
        input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=20,env={'LANG':'C.UTF-8'},check=True)
    if not result.stdout or len(result.stdout)>20*1024**2: raise ValueError()
    return result.stdout
