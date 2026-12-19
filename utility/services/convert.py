import io, sys, zipfile
from pathlib import Path
from PIL import Image, ImageOps
from pypdf import PdfReader,PdfWriter
from media import convert

def image(path):
    with Image.open(path,formats=['PNG','JPEG','WEBP','ICO']) as src:
        if src.width*src.height>16000000 or getattr(src,'is_animated',False): raise ValueError()
        im=ImageOps.exif_transpose(src).convert('RGBA')
        im.info.clear()
        return im

def rgb(im):
    bg=Image.new('RGB',im.size,'white')
    bg.paste(im,mask=im.getchannel('A'))
    return bg

def process(mode,files,root):
    def out(ext): return root/('result.'+ext)
    src=files[0]
    if mode=='rename':
        if len(files)>1:
            thumb=rgb(image(files[1]))
            thumb.thumbnail((300,300))
            thumb.save(root/'thumb.jpg',quality=72)
        return src
    if mode in ('zip','txt','docx','chat'):
        target=out('txt' if mode=='chat' else mode)
        target.write_bytes(convert(mode,src.name,src.read_bytes()))
        return target
    if mode=='docpdf':
        from fpdf import FPDF
        text=src.read_text('utf-8-sig') if src.suffix=='.txt' else convert('txt',src.name,src.read_bytes()).decode()
        if len(text)>120000 or not text.strip(): raise ValueError()
        pdf=FPDF()
        for font in ('NotoSans','NotoSansDevanagari'):
            path=next(Path('/usr/share/fonts').rglob(font+'-Regular.ttf'))
            pdf.add_font(font,fname=str(path))
        pdf.set_font('NotoSans',size=11)
        pdf.set_fallback_fonts(['NotoSansDevanagari'])
        pdf.set_text_shaping(True)
        pdf.add_page()
        pdf.multi_cell(0,6,text)
        pdf.output(str(out('pdf')))
        return out('pdf')
    if mode in ('merge','split','pdfsmall'):
        writer=PdfWriter()
        count=0
        for path in files:
            reader=PdfReader(path)
            if reader.is_encrypted or not len(reader.pages): raise ValueError()
            count+=len(reader.pages)
            if count>100: raise ValueError()
            if mode=='split':
                with zipfile.ZipFile(out('zip'),'w',zipfile.ZIP_DEFLATED) as z:
                    for i,page in enumerate(reader.pages,1):
                        w=PdfWriter()
                        w.add_page(page)
                        buf=io.BytesIO()
                        w.write(buf)
                        z.writestr(f'page-{i:03}.pdf',buf.getvalue())
                return out('zip')
            for page in reader.pages:
                added=writer.add_page(page)
                if mode=='pdfsmall': added.compress_content_streams()
        writer.write(out('pdf'))
        if mode=='pdfsmall' and out('pdf').stat().st_size>=src.stat().st_size: return src
        return out('pdf')
    if mode=='imagespdf':
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.lib.utils import ImageReader
        pdf=Canvas(str(out('pdf')))
        for path in files:
            im=rgb(image(path))
            w,h=im.size
            scale=800/max(w,h)
            pdf.setPageSize((w*scale,h*scale))
            pdf.drawImage(ImageReader(im),0,0,w*scale,h*scale)
            pdf.showPage()
        pdf.save()
        return out('pdf')
    im=image(src)
    if mode in ('low','medium','high'):
        edge,quality={'low':(2560,90),'medium':(1920,75),'high':(1280,52)}[mode]
        im.thumbnail((edge,edge))
        rgb(im).save(out('jpg'),quality=quality,optimize=True)
        return out('jpg')
    if mode=='ico':
        im=ImageOps.pad(im,(256,256),color=(0,0,0,0))
    if mode=='jpg': im=rgb(im)
    if mode=='strip': mode='png'
    if mode not in ('jpg','png','webp','ico'): raise ValueError()
    im.save(out(mode),quality=92)
    return out(mode)

if __name__=='__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(300*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CPU,(30,31))
    resource.setrlimit(resource.RLIMIT_FSIZE,(45*1024**2,)*2)
    root=Path(sys.argv[2])
    print(process(sys.argv[1],sorted(root.glob('input-*')),root).name)
