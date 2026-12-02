"""Offline behavioral regression checks; no generation calls or platform writes."""
import json, tempfile, subprocess, sys, zipfile
from pathlib import Path
from PIL import Image, ImageDraw

CLI=Path(__file__).with_name('sticker.py')
def run(p,cmd,ok=True):
    r=subprocess.run([sys.executable,str(CLI),cmd,str(p)],capture_output=True,text=True)
    assert (r.returncode==0)==ok,(cmd,r.stdout,r.stderr)
    return r.stdout

with tempfile.TemporaryDirectory(prefix='sticker-regression-') as td:
    p=Path(td)
    for d in ('static_raw','assets_raw','sheets'):(p/d).mkdir()
    pack={'name':'测试小猪','intro':'离线验收用','copyright':'测试者','character':'character.png',
          'ip_name':'测试角色','ip_version':'1','guidelines_version':'2026-11-14','type':'static',
          'background':'transparent','reward_enabled':False,'reward_line':'请小猪吃颗糖吧',
          'stickers':[{'word':f'情绪{i}','action':f'raises arm {i}'} for i in range(8)]}
    def save(): (p/'pack.json').write_text(json.dumps(pack,ensure_ascii=False),encoding='utf-8')
    save()
    for i in range(8):
        im=Image.new('RGBA',(480,480));ImageDraw.Draw(im).ellipse((50+i*8,50,400,410),fill=(245,150,170,255));im.save(p/'static_raw'/f'{i+1:02d}.png')
    im.save(p/'character.png')
    for k in ('cover','icon'):im.save(p/'assets_raw'/f'{k}.png')
    Image.new('RGB',(750,400),'#55bbaa').save(p/'assets_raw/banner.png')
    assert '4x4' not in run(p,'prompts')
    run(p,'plan');run(p,'build')
    assert not (p/'交付给客户.zip').exists()
    # Opaque source must fail despite transparent configuration.
    original=(p/'static_raw/01.png').read_bytes()
    Image.new('RGB',(240,240),'white').save(p/'static_raw/01.png')
    assert '透明' in run(p,'build',False)
    (p/'static_raw/01.png').write_bytes(original)
    # Missing essential asset blocks construction.
    banner=(p/'assets_raw/banner.png').read_bytes();(p/'assets_raw/banner.png').unlink()
    run(p,'build',False);(p/'assets_raw/banner.png').write_bytes(banner)
    cover=(p/'assets_raw/cover.png').read_bytes()
    Image.new('RGB',(300,300),'white').save(p/'assets_raw/cover.png')
    run(p,'build',False);(p/'assets_raw/cover.png').write_bytes(cover)
    pack['reward_enabled']=True;save();run(p,'build',False)
    pack['reward_enabled']=False;save()
    run(p,'build')
    # Any unrebuilt source mutation invalidates state.
    (p/'static_raw/01.png').write_bytes(original+b'changed')
    run(p,'check',False);(p/'static_raw/01.png').write_bytes(original)
    # Stale output retained locally, excluded from explicit package manifest.
    (p/'submit/表情图/old.gif').write_bytes(b'old')
    run(p,'check')
    report=json.loads((p/'检查报告.json').read_text(encoding='utf-8'))
    review={'status':'passed','reviewer':'synthetic-test','files':report['files'],
        'checks':dict.fromkeys(('identity','edges','content','assets','animation_or_static'),'passed'),
        'resolved_warnings':report['warnings'],'notes':'Synthetic fixture assertions only, not production visual approval.'}
    (p/'目视复核.json').write_text(json.dumps(review),encoding='utf-8')
    run(p,'release')
    with zipfile.ZipFile(p/'交付给客户.zip') as z:
        assert z.testzip() is None and not any('old.gif' in n for n in z.namelist())
        assert 'submit/封面图.png' in z.namelist() and len([n for n in z.namelist() if n.startswith('submit/表情图/')])==8
    pack['name']='测试更新';save();run(p,'release',False)
    # Actual dynamic path still constructs distinct frames and an infinite loop.
    pack['type']='dynamic';save()
    for i in range(8):
        sheet=Image.new('RGBA',(960,960))
        d=ImageDraw.Draw(sheet)
        for n in range(16):
            x=(n%4)*240;y=(n//4)*240
            offset=abs(8-n)*5
            d.ellipse((x+30+offset,y+40,x+150+offset,y+195),fill=(245,130,160,255))
        sheet.save(p/'sheets'/f'{i+1:02d}.png')
    assert '4x4' in run(p,'prompts')
    run(p,'build')
    gif=Image.open(p/'submit/表情图/01.gif')
    assert gif.n_frames>1 and gif.info['loop']==0
    gif.close()
    pack['stickers'][0]['source']='gif';save()
    (p/'gif_raw').mkdir()
    imported=p/'gif_raw/01.gif'
    frames=[]
    for offset in (0,30,60):
        frame=Image.new('RGBA',(240,240))
        ImageDraw.Draw(frame).ellipse((40+offset,40,125+offset,160),fill=(245,130,160,255))
        frames.append(frame)
    frames[0].save(imported,save_all=True,append_images=frames[1:],duration=[40,60,460],loop=0,disposal=2)
    assert 'gif_raw/01.gif' in run(p,'plan')
    assert 'gif_raw/01.gif' in run(p,'prompts')
    run(p,'build')
    assert (p/'submit/表情图/01.gif').read_bytes()==imported.read_bytes()
    imported.write_bytes(imported.read_bytes()+b'changed')
    run(p,'check',False)
    # Fully transparent PNG also fails the nonempty-subject check.
    pack['type']='static';save();Image.new('RGBA',(240,240)).save(p/'static_raw/01.png')
    run(p,'build',False)
print('PASS: static/dynamic routing, alpha/empty detection, missing assets, stale hashes, manifest ZIP, optional rewards.')
