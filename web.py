import os, secrets, io
from flask import Flask, request, render_template, send_file, Response
from core import extract, read_input, export, FIELDS, MAX_BYTES
app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=MAX_BYTES+100000
@app.get('/health')
def health(): return 'OK'
@app.route('/',methods=['GET','POST'])
def index():
    pw=os.getenv('WEB_PASSWORD','')
    auth=request.authorization
    if not pw or not auth or not secrets.compare_digest(auth.password or '',pw):
        return Response('Authentication required',401,{'WWW-Authenticate':'Basic realm="TG Link Studio"'})
    rows=[]; error=''; text=request.form.get('links','')
    fields=request.form.getlist('fields') if request.method=='POST' else FIELDS
    if request.method=='POST':
        try:
            upload=request.files.get('file')
            if upload and upload.filename: text+='\n'+read_input(upload.filename,upload.read())
            rows=extract(text,resolve=request.form.get('resolve')=='1')
            if not rows: raise ValueError('No supported Telegram links found.')
            if request.form.get('action')=='download':
                fmt=request.form.get('format','json')
                return send_file(io.BytesIO(export(rows,fmt,fields)),download_name='telegram-links.'+fmt,as_attachment=True)
        except (ValueError, OSError): error='Input could not be processed. Check file format, size, and link count.'
        except Exception: error='Processing failed. Try a supported file or paste plain text.'
    return render_template('index.html',rows=rows,fields=FIELDS,selected=fields,links=text,error=error)

@app.get('/studio')
def visual_studio():
    from utility.handlers.menu import SECTIONS
    from utility.handlers.cards import INFO,GUIDES
    return render_template('studio.html',sections=SECTIONS,info=INFO,guides=GUIDES)

@app.get('/studio/art/<group>.jpg')
def studio_art(group):
    from utility.handlers.cards import art,GUIDES
    if group not in GUIDES: return Response(status=404)
    return Response(art(group),mimetype='image/jpeg',headers={'Cache-Control':'public, max-age=86400'})
