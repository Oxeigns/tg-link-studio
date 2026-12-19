SECTIONS={
'Images':{'low':'Low','medium':'Medium','high':'High','jpg':'JPG','png':'PNG','webp':'WebP','ico':'ICO','strip':'Remove EXIF'},
'PDF':{'pdfsmall':'Compress PDF','merge':'Merge PDFs','split':'Split pages','imagespdf':'Images → PDF'},
'Documents':{'docpdf':'TXT / Word → PDF','docx':'TXT / PDF → Word','txt':'Word / PDF → TXT'},
'Files':{'zip':'ZIP file','rename':'Rename + thumbnail'},
'Chats':{'publicpost':'Save by link','save':'Forward → TXT','chat':'JSON → TXT'},
'Links':{'links':'Open link studio'}}
LABELS={k:v for modes in SECTIONS.values() for k,v in modes.items()}
ICONS=['🖼 Images','📕 PDF','📝 Documents','📦 Files','💬 Chats','🔗 Links']
def b(label,key,style=None):
    return dict(text=label,callback_data=key,**({'style':style} if style else {}))
def grid(buttons,n=2):
    return [buttons[i:i+n] for i in range(0,len(buttons),n)]
BACK=[b('⌂ Home','home','primary')]
ADMIN=[b('‹ Admin','admin')]
def home(admin):
    keys=grid([b(label,'section:'+name) for name,label in zip(SECTIONS,ICONS)])
    keys.append([b('👤 My account','profile'),b('📖 User manual','help')])
    keys.append([b('✨ Open visual studio','visual','primary')])
    if admin: keys.append([b('🛡 Admin','admin','primary')])
    return keys
def section(name):
    keys=[b(v,'mode:'+k) for k,v in SECTIONS[name].items()]
    return (grid(keys[:3],3)+grid(keys[3:]) if name=='Images' else grid(keys))+[[b('📖 Guide','guide:'+name),*BACK]]
def admin_menu():
    return grid([b(v,'admin:'+k) for k,v in [('stats','📊 Monitor'),('user','👤 User lookup'),('plans','💎 Plans'),('features','🎛 Features'),('fsub','🔐 Membership'),('broadcast','📣 Broadcast'),('limits','⚙ Limits'),('logs','Error log')]])+[BACK]
