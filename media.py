"""Bounded, in-memory conversion worker. No network or account login."""
import io, json, sys, zipfile, os
from pathlib import Path

def convert(mode, name, data):
    out=io.BytesIO()
    if mode=='zip':
        suffix=Path(name).suffix.lower()
        if not suffix[1:].isascii() or not suffix[1:].isalnum() or len(suffix)>12: suffix='.bin'
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            z.writestr('file'+suffix,data)
    elif mode in ('small','balanced','jpg','png','webp','imagepdf'):
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(data),formats=['JPEG','PNG','WEBP']) as src:
            if src.width*src.height>16000000 or getattr(src,'is_animated',False): raise ValueError()
            im=ImageOps.exif_transpose(src)
            if mode in ('small','balanced'):
                edge=1280 if mode=='small' else 2048
                im.thumbnail((edge,edge))
            if mode in ('jpg','imagepdf','small','balanced'):
                rgba=im.convert('RGBA')
                im=Image.new('RGB',rgba.size,'white')
                im.paste(rgba,mask=rgba.getchannel('A'))
            im.info.clear()
            fmt={'png':'PNG','webp':'WEBP','imagepdf':'PDF'}.get(mode,'JPEG')
            im.save(out,format=fmt,quality={'small':55,'balanced':78}.get(mode,92),optimize=True)
    else:
        ext=Path(name).suffix.lower()
        if mode=='chat':
            obj=json.loads(data)
            messages=obj['messages']
            if not isinstance(messages,list) or not messages: raise ValueError()
            lines=[]
            for m in messages:
                body=m.get('text','')
                if isinstance(body,list):
                    body=''.join(x if isinstance(x,str) else x.get('text','') for x in body)
                lines.append(f"[{m.get('date','')}] {m.get('from') or m.get('actor','')}: {body or '[media or service event]'}")
            text='\n'.join(lines)
        elif ext=='.txt':
            text=data.decode('utf-8-sig')
        elif ext=='.docx':
            from docx import Document
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist())>30000000: raise ValueError()
            doc=Document(io.BytesIO(data))
            text='\n'.join([p.text for p in doc.paragraphs]+['\t'.join(c.text for c in r.cells) for t in doc.tables for r in t.rows])
        elif ext=='.pdf':
            from pypdf import PdfReader
            pdf=PdfReader(io.BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages)>100: raise ValueError()
            text='\n'.join(p.extract_text() or '' for p in pdf.pages)
        else: raise ValueError()
        if not text.strip() or len(text)>1000000: raise ValueError()
        if mode=='docx':
            from docx import Document
            d=Document()
            d.add_paragraph(text)
            d.save(out)
        elif mode in ('txt','chat'): out.write(text.encode())
        else: raise ValueError()
    return out.getvalue()

if __name__=='__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(320*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CPU,(14,15))
    sys.stdout.buffer.write(convert(sys.argv[1],sys.argv[2],sys.stdin.buffer.read()))
