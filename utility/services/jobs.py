import asyncio, os, sys, tempfile, time
from pathlib import Path
from utility.utils.files import suffix,safe_name

async def convert(mode,root):
    child=await asyncio.create_subprocess_exec(sys.executable,'-m','utility.services.convert',mode,str(root),
        env={'LANG':'C.UTF-8','PYTHONPATH':os.pathsep.join(sys.path),'OPENBLAS_NUM_THREADS':'1','HOME':str(root),'TMPDIR':str(root)},stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
    try:
        data,_=await asyncio.wait_for(child.communicate(),50)
        if child.returncode: raise ValueError('Invalid file')
        result=root/data.decode().strip()
        if result.parent!=root or not result.is_file() or not 0<result.stat().st_size<=45*1048576: raise ValueError()
        return result
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()

async def process(tg,uid,state,mid):
    mode=state['mode']
    with tempfile.TemporaryDirectory(prefix='tgstudio-') as tmp:
        root=Path(tmp)
        total=0
        last=0
        items=state['items']
        for i,item in enumerate(items):
            async def progress(n,size):
                nonlocal last
                if time.monotonic()-last>3:
                    last=time.monotonic()
                    await tg.edit(uid,mid,f'Downloading {i+1}/{len(items)} · {n*100//size if size else 0}%')
            path=root/(f'input-{i:02}'+suffix(item.get('file_name','photo.jpg')))
            await tg.download(item,path,state['limit']-total,progress)
            total+=path.stat().st_size
        await tg.edit(uid,mid,'Processing…')
        if mode=='save':
            result=root/'message.txt'
            result.write_text(state['body'],encoding='utf-8')
        else: result=await convert(mode,root)
        name=state.get('name','studio-'+mode+result.suffix)
        if mode=='rename' and not suffix(name)==result.suffix: name+=result.suffix
        await tg.edit(uid,mid,'Uploading…')
        await tg.deliver(uid,result,safe_name(name),root/'thumb.jpg',f'{total/1024:.1f} KB → {result.stat().st_size/1024:.1f} KB')
