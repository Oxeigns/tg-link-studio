import csv
import io
import json
import re
import os
import zipfile
from urllib.parse import urlsplit
import requests

MAX_BYTES = 10 * 1024 * 1024
MAX_LINKS = 50
FIELDS = ["telegram_url", "username", "chat_name", "chat_type", "group_channel_id", "bot_api_chat_id", "message_id", "message_url", "numeric_message_url", "status"]
PATTERN = re.compile(r'(?<![\w./@])(?:https?://)?(?:www\.)?t\.me/[A-Za-z0-9_+/-]+', re.I)

def parse_link(raw):
    url = raw if '://' in raw else 'https://' + raw
    p = urlsplit(url)
    if p.hostname not in ('t.me', 'www.t.me'):
        return None
    a = p.path.strip('/').split('/')
    if a[0] in ('joinchat','share','addstickers','proxy','login') or a[0].startswith('+'):
        return None
    row = dict.fromkeys(FIELDS, '')
    if a[0] == 'c' and len(a) == 3 and all(x.isdigit() and int(x)>0 for x in a[1:]):
        row.update(group_channel_id=a[1], bot_api_chat_id='-100'+a[1], message_id=a[2])
    else:
        if a[0] == 's':
            a = a[1:]
        if not a or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{3,31}', a[0]) or len(a)>2:
            return None
        a[0] = a[0].lower()
        row['username'] = a[0]
        if len(a)==2:
            if not a[1].isdigit() or int(a[1])<=0:
                return None
            row['message_id'] = a[1]
    row['telegram_url'] = 'https://t.me/'+'/'.join(a)
    row['message_url'] = row['telegram_url'] if row['message_id'] else ''
    if row['group_channel_id'] and row['message_id']:
        row['numeric_message_url'] = 'https://t.me/c/'+row['group_channel_id']+'/'+row['message_id']
    row['status'] = 'parsed_only_message_unverified' if row['message_id'] else 'message_link_required'
    return row

def extract(text, resolve=False, max_links=MAX_LINKS):
    rows, seen = [], set()
    for raw in PATTERN.findall(text):
        row = parse_link(raw)
        if not row or row['telegram_url'] in seen:
            continue
        seen.add(row['telegram_url'])
        if len(rows)>=max_links:
            raise ValueError(f'Maximum {max_links} distinct links per job.')
        rows.append(row)
    # Resolve only available public chat metadata, never message history.
    token = os.getenv('BOT_TOKEN')
    cache = {}
    if resolve and token:
        for row in rows:
            u = row['username']
            if not u:
                continue
            if u not in cache:
                try:
                    response = requests.post('https://api.telegram.org/bot'+token+'/getChat', json={'chat_id':'@'+u}, timeout=4)
                    if response.status_code == 429:
                        break
                    data = response.json()
                    cache[u] = data.get('result',{}) if data.get('ok') else {}
                except (requests.RequestException, ValueError):
                    cache[u] = {}
            chat = cache.get(u,{})
            if chat.get('type') not in ('channel','supergroup'):
                continue
            cid = str(chat['id'])
            row.update(chat_name=chat.get('title',''), chat_type=chat['type'], bot_api_chat_id=cid,
                       group_channel_id=str(-int(cid)-10**12) if int(cid)<-10**12 else '',
                       status='chat_resolved_message_unverified' if row['message_id'] else 'chat_resolved_message_link_required')
    for row in rows:
        if row['group_channel_id'] and row['message_id']:
            row['numeric_message_url'] = 'https://t.me/c/'+row['group_channel_id']+'/'+row['message_id']
    return rows

def read_input(name, data):
    if len(data)>MAX_BYTES:
        raise ValueError('File exceeds 10 MB.')
    ext = os.path.splitext(name)[1].lower()
    if ext in ('.docx','.xlsx'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(x.file_size for x in z.infolist())>50*MAX_BYTES:
                raise ValueError('Expanded file too large.')
    if ext=='.pdf':
        from pypdf import PdfReader
        pdf = PdfReader(io.BytesIO(data))
        if len(pdf.pages)>100: raise ValueError('PDF exceeds 100 pages.')
        return '\n'.join((p.extract_text() or '')+'\n'+'\n'.join(str(a.get_object().get('/A',{}).get('/URI','')) for a in p.get('/Annots',[])) for p in pdf.pages)
    if ext=='.docx':
        from docx import Document
        d=Document(io.BytesIO(data))
        return '\n'.join([p.text for p in d.paragraphs]+[c.text for t in d.tables for r in t.rows for c in r.cells]+[str(r.target_ref) for r in d.part.rels.values() if r.is_external])
    if ext=='.xlsx':
        from openpyxl import load_workbook
        w=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
        out=[]
        for s in w:
            for row in s.iter_rows(values_only=True):
                out.extend(str(v) for v in row if v is not None)
                if len(out)>100000: raise ValueError('Workbook too large.')
        return '\n'.join(out)
    if ext in ('.txt','.csv','.json','.xml','.html','.md','.log',''):
        return data.decode('utf-8-sig')
    raise ValueError('Unsupported file type.')

def export(rows, fmt, fields=None):
    fields = fields or FIELDS
    if any(f not in FIELDS for f in fields): raise ValueError('Unknown field.')
    records=[{f:str(r.get(f,'')) for f in fields} for r in rows]
    def safe_cell(s): return "'"+s if s.startswith(('=','+','-','@','\t','\r')) and not re.fullmatch(r'-?[0-9]+',s) else s
    b=io.BytesIO()
    if fmt=='json':
        return json.dumps({'total_links':len(records),'records':records},ensure_ascii=False,indent=2).encode()
    if fmt=='txt':
        return '\n\n'.join('\n'.join(f'{k}: {v}' for k,v in r.items()) for r in records).encode()
    if fmt=='csv':
        s=io.StringIO(); w=csv.DictWriter(s,fieldnames=fields); w.writeheader()
        w.writerows({k:safe_cell(v) for k,v in r.items()} for r in records)
        return s.getvalue().encode('utf-8-sig')
    if fmt=='xlsx':
        from openpyxl import Workbook
        w=Workbook(); s=w.active; s.title='Telegram links'; s.append(fields); s.freeze_panes='A2'
        for r in records:
            s.append([safe_cell(r[f]) for f in fields])
            for c in s[s.max_row]: c.data_type='s'
        for col in s.columns: s.column_dimensions[col[0].column_letter].width=30
        w.save(b)
    elif fmt=='docx':
        from docx import Document
        d=Document(); d.add_heading('Telegram Link Records',0)
        for i,r in enumerate(records,1):
            d.add_heading(f'Record {i}',2)
            for k,v in r.items(): d.add_paragraph(f'{k}: {v}')
        d.save(b)
    elif fmt=='pdf':
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from xml.sax.saxutils import escape
        styles=getSampleStyleSheet(); story=[Paragraph('Telegram Link Records',styles['Title'])]
        for i,r in enumerate(records,1):
            story.append(Paragraph(f'Record {i}',styles['Heading2']))
            for k,v in r.items(): story.append(Paragraph(escape(k+': '+v),styles['BodyText']))
            story.append(Spacer(1,12))
        SimpleDocTemplate(b).build(story)
    else: raise ValueError('Unsupported format.')
    return b.getvalue()
