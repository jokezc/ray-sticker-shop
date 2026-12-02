"""Local static/dynamic album planning, validation and explicit release."""
import hashlib
import html
import json
import time
import zipfile
from pathlib import Path
from PIL import Image, ImageOps, ImageStat

SPECS = {
    'cover': ('封面图.png', (240,240), 500000, True),
    'icon': ('聊天面板图标.png', (50,50), 100000, True),
    'banner': ('详情页横幅.png', (750,400), 500000, False),
    'reward_guide': ('赞赏引导图.png', (750,560), 500000, False),
    'reward_thanks': ('赞赏致谢图.png', (750,750), 500000, False),
}

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def write(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

def prompt(pack, s):
    return ('One single full-body chat sticker of the exact approved reference character. '
            'Preserve face, proportions, ears, colors, clothing and texture. '
            f'Style: {pack.get("style", "")}. Pose: {s["action"]}. '
            + ('Actual transparent alpha background, no floor shadow, no painted checkerboard. '
               if pack.get('background','transparent')=='transparent' else 'Opaque white background. ')
            + (f'Caption exactly: "{s["caption"]}". ' if s.get('caption') else 'No text. ')
            + ('White sticker outline. ' if pack.get('outline')=='white' else 'No white outline. ')
            + 'Complete subject with comfortable margin, no border or watermark.')

def assets(pack):
    return [k for k in SPECS if pack.get('reward_enabled',False) or not k.startswith('reward_')]

def expected(pack):
    ext='png' if pack['type']=='static' else 'gif'
    return [f'表情图/{i:02d}.{ext}' for i in range(1,len(pack['stickers'])+1)] + [SPECS[k][0] for k in assets(pack)]

def sticker_source(pack, index, sticker):
    if pack['type']=='static':
        return f'static_raw/{index:02d}.png'
    if sticker.get('source')=='gif':
        return f'gif_raw/{index:02d}.gif'
    return f'sheets/{index:02d}.png'

def config_errors(pack):
    errors=[]
    for key in ('name','intro','copyright','character','ip_name','ip_version','guidelines_version'):
        if not isinstance(pack.get(key),str) or not pack[key].strip(): errors.append(f'缺少非空字段 {key}')
    if pack['type'] not in ('static','dynamic'): errors.append('type必须static或dynamic')
    if pack['background'] not in ('transparent','white'): errors.append('background必须transparent或white')
    if not isinstance(pack.get('reward_enabled',False),bool): errors.append('reward_enabled必须布尔值')
    if pack.get('reward_enabled') and not pack.get('reward_line'): errors.append('赞赏开启但缺引导语')
    stickers=pack.get('stickers')
    if not isinstance(stickers,list) or not 8<=len(stickers)<=24: errors.append('专辑需8–24张')
    elif any(not isinstance(s,dict) or not isinstance(s.get('word'),str) or not s['word'] or not isinstance(s.get('action'),str) or not s['action'] for s in stickers): errors.append('每张需非空word和action')
    elif pack['type']=='dynamic' and any(s.get('source','sheet') not in ('sheet','gif') or (s.get('source')=='gif' and 'keep_frames' in s) for s in stickers): errors.append('动态source必须sheet或gif；gif输入不支持keep_frames')
    return errors

def plan(a, m):
    p,pack=m.load_pack(a.pack)
    errors=config_errors(pack)
    raw=[sticker_source(pack,i,s) for i,s in enumerate(pack.get('stickers',[]),1)] if not errors else []
    raw += [f'assets_raw/{k}.png' for k in assets(pack)]
    result={'config_errors':errors,'required_sources':raw,'missing':[s for s in raw if not (p/s).is_file()],
            'outputs':expected(pack),'reusable_character':pack.get('character'),
            'account_assets':'艺术家头像/主页横幅按缺项补；角色卡及锚图从正式IP复用',
            'status':'planned'}
    write(p/'素材清单.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return result

def state(p,pack):
    paths=[p/'pack.json',p/pack['character']]
    paths += [p/sticker_source(pack,i,s) for i,s in enumerate(pack['stickers'],1)]
    paths += [p/'assets_raw'/f'{k}.png' for k in assets(pack)]
    paths += [p/'submit'/n for n in expected(pack)]
    return {str(f.relative_to(p)):digest(f) for f in paths if f.is_file()}

def build(a,m):
    p,pack=m.load_pack(a.pack)
    write(p/'交付状态.json',{'status':'draft','platform_status':'pending'})
    errors=config_errors(pack)
    if errors: raise ValueError('; '.join(errors))
    inputs=[p/pack['character']]+[p/sticker_source(pack,i,s) for i,s in enumerate(pack['stickers'],1)]
    inputs += [p/'assets_raw'/f'{k}.png' for k in assets(pack)]
    missing=[str(f) for f in inputs if not f.is_file()]
    if missing: raise FileNotFoundError('缺素材，未构建：'+', '.join(missing))
    for k in ('cover','icon'):
        with Image.open(p/'assets_raw'/f'{k}.png') as im:
            failures=[];alpha_errors(im,k+'源图',failures,[])
            if failures: raise ValueError('; '.join(failures))
    (p/'submit/表情图').mkdir(parents=True,exist_ok=True)
    rows=[]
    for i,s in enumerate(pack['stickers'],1):
        src=p/sticker_source(pack,i,s)
        if pack['type']=='static':
            dst=p/'submit/表情图'/f'{i:02d}.png'
            im=Image.open(src).convert('RGBA')
            # Preserve square source layout; fit rectangular sources without distortion.
            if im.width!=im.height:
                side=max(im.size); canvas=Image.new('RGBA',(side,side));canvas.paste(im,((side-im.width)//2,(side-im.height)//2));im=canvas
            im.resize((240,240),Image.Resampling.LANCZOS).save(dst,optimize=True)
        else:
            dst=p/'submit/表情图'/f'{i:02d}.gif'
            if s.get('source')=='gif':
                dst.write_bytes(src.read_bytes())
            else:
                m.build_gif(src,dst,pack.get('frame_ms',120),pack['background'],s.get('keep_frames'))
        rows.append(dst)
    for k in assets(pack):
        fn,size,limit,alpha=SPECS[k]
        m._fit_png(p/'assets_raw'/f'{k}.png',size,p/'submit'/fn,limit,alpha)
    m._contact_sheet(rows,pack,p/'预览.png')
    m._listing(pack,p)
    previews(p,pack)
    write(p/'构建记录.json',{'files':state(p,pack),'ip_name':pack['ip_name'],'ip_version':pack['ip_version'],
                            'character_sha256':digest(p/pack['character']),'status':'built-not-released'})
    print('已构建草稿；运行check、完成目视记录，再运行release。未生成最终交付包。')
    return check(a,m)

def alpha_errors(im,tag,errors,warnings):
    a=im.convert('RGBA').getchannel('A');hist=a.histogram();n=im.width*im.height
    clear=sum(hist[:9]);solid=sum(hist[128:])
    if clear < 4: errors.append(f'{tag} 无有效透明区域')
    if solid < 4: errors.append(f'{tag} 主体为空或几乎全透明')
    edge=[a.getpixel((x,0)) for x in range(im.width)]+[a.getpixel((x,im.height-1)) for x in range(im.width)]
    edge += [a.getpixel((0,y)) for y in range(im.height)]+[a.getpixel((im.width-1,y)) for y in range(im.height)]
    if sum(v<9 for v in edge)<len(edge)*.5: errors.append(f'{tag} 透明未覆盖足够画布边缘，可能有底或裁切')
    if clear/n<.02: warnings.append(f'{tag} 透明面积较小，需目视核查')

def evaluate(p,pack,m):
    errors=config_errors(pack);warnings=[]
    if errors:return {'errors':errors,'warnings':warnings,'files':{}}
    # Reuse existing length, loop, similarity and asset checks; returns via sys.exit.
    import contextlib,io
    capture=io.StringIO()
    with contextlib.redirect_stdout(capture):
        try:m._legacy_check(type('Args',(),{'pack':str(p)})())
        except SystemExit:pass
    for line in capture.getvalue().splitlines():
        if line.startswith('FAIL '):errors.append(line[5:])
        if line.startswith('WARN '):warnings.append(line[5:])
    exp=expected(pack)
    actual=[f.relative_to(p/'submit').as_posix() for f in (p/'submit').rglob('*') if f.is_file()]
    extra=sorted(set(actual)-set(exp))
    if extra:warnings.append('未列入当前清单的旧文件，不会打包：'+', '.join(extra))
    for name in exp:
        f=p/'submit'/name
        if not f.is_file():continue
        try:
            im=Image.open(f)
            if name.startswith('表情图/'):
                if pack['background']=='transparent':
                    for i in range(getattr(im,'n_frames',1)):
                        im.seek(i);alpha_errors(im,f'{name}帧{i+1}',errors,warnings)
            else:
                spec=next(v for v in SPECS.values() if v[0]==name)
                if im.format!='PNG':errors.append(f'{name} 实际格式不是PNG')
                if spec[3]:alpha_errors(im,name,errors,warnings)
                if f.stat().st_size>spec[2]:errors.append(f'{name} 超过体积上限')
        except (OSError,ValueError) as exc:errors.append(f'{name} 无法读取：{exc}')
    files=state(p,pack)
    built=p/'构建记录.json'
    if not built.exists():errors.append('缺构建记录，先build')
    elif json.loads(built.read_text(encoding='utf-8'))['files']!=files:errors.append('输入/配置/导出已改变，请重新build与复核')
    return {'errors':errors,'warnings':list(dict.fromkeys(warnings)),'files':files,
            'machine_status':'passed' if not errors else 'failed',
            'visual_status':'pending','platform_status':'pending'}

def check(a,m):
    p,pack=m.load_pack(a.pack)
    try:result=evaluate(p,pack,m)
    except (OSError,ValueError,KeyError,TypeError) as exc:result={'errors':[str(exc)],'warnings':[],'files':{},'machine_status':'failed'}
    write(p/'检查报告.json',result)
    if result['errors']:
        write(p/'交付状态.json',{'status':'invalid','platform_status':'pending','errors':result['errors']})
    for e in result['errors']:print('FAIL',e)
    for w in result['warnings']:print('WARN',w)
    print(f"结果：{len(result['errors'])}个失败，{len(result['warnings'])}个需复核。目视与平台审核另行记录。")
    if result['errors']:raise SystemExit(1)
    return result

def previews(p,pack):
    meaning_lines=['# 逐图含义', '', '|文件|含义词|表达含义|适用场景|', '|---|---|---|---|']
    for i, sticker in enumerate(pack['stickers'], 1):
        ext='png' if pack['type']=='static' else 'gif'
        cells=[f'{i:02d}.{ext}', sticker['word'], sticker.get('meaning',sticker['word']), sticker.get('usage','待补充')]
        meaning_lines.append('|'+ '|'.join(str(v).replace('|','／').replace('\n',' ') for v in cells)+'|')
    (p/'逐图含义.md').write_text('\n'.join(meaning_lines)+'\n',encoding='utf-8')
    cards=[]
    for name in expected(pack):
        safe=html.escape(name)
        cards.append(f'<figure><img src="submit/{safe}"><figcaption>{safe}</figcaption></figure>')
    (p/'预览.html').write_text('<!doctype html><meta charset="utf-8"><title>'+html.escape(pack['name'])+'</title><style>body{font:16px sans-serif;background:#eee;padding:24px}main{display:flex;flex-wrap:wrap}figure{margin:12px;padding:12px}img{max-width:360px;max-height:240px;background:#fff}.dark img{background:#242424}</style><h1>'+html.escape(pack['name'])+'</h1><button onclick="document.body.classList.toggle(\'dark\')">切换背景</button><p>包含表情与配套素材；需检查形象、错字、裁切及透明边缘。</p><main>'+''.join(cards)+'</main>',encoding='utf-8')
    (p/'上传说明.md').write_text('# 上传顺序\n\n上传submit/表情图各独立文件，随后上传封面、聊天图标和横幅。文案照上架文案.md填写。赞赏图仅开通时使用。pack.json不上传。\n\n必需文件：\n'+''.join('- '+n+'\n' for n in expected(pack)),encoding='utf-8')

def release(a,m):
    p,pack=m.load_pack(a.pack)
    result=check(a,m)
    write(p/'交付状态.json',{'status':'awaiting_visual_review','platform_status':'pending'})
    visual=p/'目视复核.json'
    if not visual.exists():raise ValueError('缺目视复核.json，实际查看后填写，见references/workflow.md')
    review=json.loads(visual.read_text(encoding='utf-8'))
    if review.get('files')!=result['files'] or review.get('status')!='passed' or not review.get('reviewer'):
        raise ValueError('目视记录未通过或已过期，必须针对当前文件复核')
    if result['warnings'] and review.get('resolved_warnings')!=result['warnings']:raise ValueError('需逐项记录当前警告的复核结果')
    for field in ('identity','edges','content','assets','animation_or_static'):
        if review.get('checks',{}).get(field)!='passed':raise ValueError('缺目视项目：'+field)
    previews(p,pack)
    result['visual_status']='passed';write(p/'检查报告.json',result)
    members=['submit/'+n for n in expected(pack)]+['上架文案.md','预览.html','预览.png','上传说明.md','检查报告.json','目视复核.json','构建记录.json']
    members += ['逐图含义.md']
    if (p/'生图记录.md').is_file(): members.append('生图记录.md')
    # Package only explicit current members; never include stale files from submit.
    target=p/'交付给客户.zip';temp=p/'交付给客户.partial.zip'
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
        for name in members:z.write(p/name,name)
    with zipfile.ZipFile(temp) as z:
        if z.testzip() is not None or set(z.namelist())!=set(members):raise ValueError('压缩包验证失败')
        for name in members:
            if hashlib.sha256(z.read(name)).hexdigest()!=digest(p/name):raise ValueError('包内外文件不同：'+name)
    if target.exists():target.replace(p/f'交付历史-{time.time_ns()}.zip')
    temp.replace(target)
    write(p/'交付状态.json',{'status':'released','zip_sha256':digest(target),'files':result['files'],'platform_status':'pending'})
    print('已交付：',target,'；技术及目视检查完成，平台审核待定。')
