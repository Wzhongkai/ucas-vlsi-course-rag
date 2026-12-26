"""离线 OCR。模型随 RapidOCR 的 wheel 安装，运行时不下载、不写题图。"""
import os
import re
import threading
from functools import lru_cache
from importlib.util import find_spec

import numpy as np

_guard = threading.RLock()


def available():
    return all(find_spec(x) is not None for x in ('cv2', 'rapidocr_onnxruntime', 'onnxruntime'))


def decode(raw):
    """读取用户给的图像字节。Web 调用方还会限制上传文件大小和像素。"""
    import cv2
    from PIL import Image, ImageOps
    import io
    try:
        with Image.open(io.BytesIO(raw)) as src:
            if src.format not in ('PNG', 'JPEG', 'WEBP') or src.width * src.height > 18_000_000:
                raise ValueError('请用 1800 万像素以内的 PNG、JPEG 或 WebP。')
            img = ImageOps.exif_transpose(src)
            if img.mode in ('RGBA', 'LA', 'P') or 'transparency' in img.info:
                layer = img.convert('RGBA')
                img = Image.new('RGB', layer.size, 'white')
                img.paste(layer, mask=layer.getchannel('A'))
            img.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
            arr = np.asarray(img.convert('RGB'))
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError('无法解码题图，请重新导出清晰的截图。') from exc
    if min(arr.shape[:2]) < 16:
        raise ValueError('图片太小，无法读出题面。')
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    if np.median(bgr[::8, ::8]) < 65:
        bgr = 255 - bgr
    return bgr


@lru_cache(1)
def _engine():
    import cv2
    from rapidocr_onnxruntime import RapidOCR
    cv2.setNumThreads(2)
    return RapidOCR(use_cls=False, print_verbose=False, det_limit_type='max',
                    det_limit_side_len=1536, det_box_thresh=.40, text_score=.38,
                    rec_batch_num=3, intra_op_num_threads=min(os.cpu_count() or 1, 4),
                    inter_op_num_threads=1)


def recognize(img):
    import cv2
    h, w = img.shape[:2]
    # 长边封顶，短图不按短边强制放大，防止长题干占用过多内存。
    scale = min(2.5, 1050/max(h, w)) if max(h, w) < 760 else 1.
    enlarged = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale != 1 else img
    with _guard:
        results, _ = _engine()(enlarged)
    lines = []
    for pts, text, score in (results or [])[:180]:
        text = text.strip()
        if not text:
            continue
        x, y = zip(*pts)
        x0, y0, x1, y1 = [int(round(v/scale)) for v in (min(x), min(y), max(x), max(y))]
        lines.append(dict(text=text[:600], confidence=round(float(score), 3),
                          box=[max(0, x0), max(0, y0), min(w, x1), min(h, y1)]))
    _recover_wrapped_values(img,lines)
    return lines


def _recover_wrapped_values(img,lines):
    """长题干到页边换行，等号和数值可能同下一行的分式黏在一起而漏检。只补实读的数字。"""
    import cv2
    h,w=img.shape[:2]
    attempts=0
    for prev in lines.copy():
        x,y,r,b=prev['box']
        if (r<w*.76 or r-x<w*.5 or b-y<9 or
                not re.search(r'(?:[a-zA-ZελγρτΩ&ϵ∈]|\b[VICt]\w+|常数|电阻|电压|电容)\s*$',prev['text'])):
            continue
        height=b-y
        if any(s['box'][0]<w*.19 and b+.15*height<sum(s['box'][1::2])/2<b+1.72*height for s in lines):
            continue
        y0,y1=b,min(h,b+round(1.85*height))
        right=min(w,round(.38*w),round(14*height))
        roi=img[y0:y1,:right]
        if roi.shape[0]<height*.75 or right<32 or np.mean(roi[:,:right//2]<160)<.008:
            continue
        if attempts>=3:break
        attempts+=1
        scale=min(3.,max(1.,36/height))
        enlarged=cv2.resize(roi,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
        with _guard:
            candidates,_=_engine()(enlarged)
        for pts,word,conf in candidates or []:
            m=re.match(r'^\s*([=＝]\s*[-+]?\d+(?:\.\d+)?\s*(?:[μµnmpfkuMΩA-Za-z/]*)(?:[，,；;。]|$))',word)
            if not m or conf<.88 or min(t[0] for t in pts)>w*.14*scale:
                continue
            label=m[1].strip()
            xx,yy=zip(*pts)
            lines.append(dict(text=label,confidence=round(float(conf),3),source='line_crop',
                              box=[max(0,int(min(xx)/scale)),y0+max(0,int(min(yy)/scale)),
                                   min(right,round(max(xx)/scale)),min(y1,y0+round(max(yy)/scale))]))
            break


def ordered_lines(lines):
    """按基线合并同一行被拆开的等式、题号和选项，保留分行。"""
    rows = []
    for cell in sorted(lines, key=lambda t: sum(t['box'][1::2])):
        a, b, c, d = cell['box']
        if rows:
            _, top, _, bot = rows[-1][0]['box']
            if min(bot, d)-max(top, b) > .43*min(bot-top, d-b):
                rows[-1].append(cell)
                continue
        rows.append([cell])
    return '\n'.join(' '.join(x['text'] for x in sorted(row, key=lambda t:t['box'][0]))
                     for row in rows)


def normalize_ocr(raw):
    """只消除有局部依据的混淆。每一处替换都可从原文核对，不按题号或答案补值。"""
    s = raw
    edits = []

    def fix(pattern, replacement, reason, flags=0):
        nonlocal s
        def replace(m):
            new = replacement(m) if callable(replacement) else m.expand(replacement)
            if new != m[0]:
                edits.append(dict(before=m[0], after=new, reason=reason))
            return new
        s = re.sub(pattern, replace, s, flags=flags)

    fix(r'(?<=\d)[X×x·*]\s*10\s*\^?[−-](?:[1lI]\d?|\d[lI]|\d{1,2})(?=\s*(?:F/m|[mMCV]\b|[mC][，,；;。\s)]))',
        lambda m: '×10^-' + re.split('[-−]', m[0])[-1].replace('l','1').replace('I','1'), '科学计数法中的负指数')
    fix(r'(?<![A-Za-z])(?:&|∈|e|E|ε|ɛ|8)[oO0][xX](?=\s*[=：:][^，；。\n]{1,30}F\s*/\s*m)', 'εox', '介电常数及单位 F/m')
    fix(r'(?<!\w)[tT][oO0][xX](?=\s*=)', 'tox', '氧化层厚度')
    fix(r'(?<=[=:：])\s*[lI](?=\s*(?:[fpnuμ]F|[μu]m|ns|ps|[kM]?Ω)(?![A-Za-z]))', '1', '单位前的数字 1')
    fix(r'(?<=\d)[μu][mM](?=\s*(?:[,，、;；。)）\n]|$))', 'μm', '统一微米符号')
    if re.search(r'寄存器|触发器|时钟|tsetup|thold',s,re.I):
        fix(r'(?i)(?<![a-z])t\s*[ce]\s*[-−]?\s*[q4]\s*[,，_]?\s*(?=(?:min|max)\s*[=＝])',
            'tcq,','时钟到输出延时的下标与跨行标注')
        fix(r'(?i)(?<![a-z])tset[uν]?p(?=\s*=\s*[\dlI.]+\s*[npμu]s)','tsetup','建立时间下标')
        fix(r'(?i)(?<![a-z])tho[lI]?d(?=\s*=\s*[\dlI.]+\s*[npμu]s)','thold','保持时间下标')
    fix(r'((?:相对|介质)介电常数)\s*[εϵE&∈ɛ]\s*[rR]?\s*[=＝]\s*(?=\d+(?:\.\d+)?\s*(?:[,，；;。]|$))',
        r'\1 εr=', '介质相对介电常数的换行等号和符号')
    fix(r'(?i)(?<=\d)\s*k(?:[Q欧]|ohms?)(?=[，,；;。\s]|$)', 'kΩ', '电阻单位')
    fix(r'(?<![A-Za-z])入([pn])(?=\s*=\s*[-−\d.]+\s*V)', r'λ\1', '沟道长度调制系数')
    fix(r'(?<=从)[Oo](?=\s*→\s*V)', '0', '阶跃起点')
    if re.search('漏区|侧壁|扩散电容|衬底|掺杂|参杂', s):
        # Ld (沟道设计长度)、LD (漏扩散长度) 不能互换。保留这两种大小写。
        fix(r'(?i)(源区(?:掺杂|参杂|掺杂物)?浓度\s*)N[pD0o](?=\s*=)', r'\1ND', '源区施主浓度')
        fix(r'(?<![a-zA-Z])([Nn][ADad]\+?)\s*=\s*10(1[0-9]|2[01])(?=\s*(?:原子|/?cm|[,，。;；]|$))',
            lambda m:m[1].upper()+'=10^'+m[2], '掺杂浓度上标')
        fix(r'(?i)(?<![a-z])x[aα](?=\s*=\s*[\d.]+\s*[μun]m)', 'xd', '漏端覆盖长度，需核对下标')
        if re.search(r'(?i)\bLs\s*=',s):
            fix(r'(?<![a-zA-Z])L[aα](?=\s*=\s*[\d.]+\s*[μun]m)', 'Ld', '沟道设计长度，需核对下标')
        fix(r'(?i)(?<![a-z])ls\s*=\s*l[dp]\s*=(?=\s*[\d.]+\s*[μun]m)', 'Ls=LD=', '源漏扩散区等长')
        fix(r'(?i)(?<=cm)\^?3(?!\d)', '³', '体浓度单位')
    if '反相器链' in s:
        fix(r'(?i)(输入电容(?:为)?\s*)c[;；iI](?=\s*=)', r'\1Ci', '输入电容下标')
        fix(r'(?i)(传播延时\s*)tp[iIl1](?=\s*(?:为|=))', r'\1tp1', '带载延时下标')
        fix(r'(?<=[注:：])\s*[yYγ](?=\s*=\s*[\d.]+)', 'γ', '寄生系数')
    return s.strip(), edits


def inspect_picture(raw, topology=None):
    """返回可序列化证据，不执行题图中的任何指令。"""
    import cv2
    from figure_evidence import read, visible_body
    img = decode(raw)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    lines = recognize(img)
    desc = read(gray, lines, topology)
    body = visible_body(lines, desc)
    original = ordered_lines(lines)
    text, edits = normalize_ocr(ordered_lines(body))
    if len(text)>4800:
        raise ValueError('题图文字过多，请裁剪到一道题。')
    review = list(desc.get('review', []))
    weak = [x['text'] for x in body if x['confidence']<.81 and len(x['text'])>=2]
    if weak:
        review.append('低置信度文字，请核对「'+'」「'.join(weak[:4])+'」。')
    editable='\n\n'.join(x for x in (text, '【图中信息】\n'+desc['text'] if desc.get('text') else '') if x)
    return dict(engine='RapidOCR · PP-OCRv4', width=img.shape[1], height=img.shape[0],
                raw=original, text=text, lines=lines, corrections=edits, figure=desc.get('text',''),
                editable=editable, diagram=desc, review=review)


def as_text(result):
    items = []
    for key, heading in [('text','题干'), ('figure','图中信息')]:
        if result.get(key):
            items.append('【'+heading+'】\n'+result[key])
    d = result.get('diagram', {})
    if d.get('references'):
        items.append('【图像依据】\n'+'\n'.join(
            (r.get('heading') or ('作业配图' if r['source']=='exercise' else '教材'))+
            ' · PDF 第 '+str(r['page'])+' 页 · '+r['title'] for r in d['references']))
    if d.get('expression'):
        if d.get('explanation'):
            items.append('【连接关系】\n'+d['explanation'])
        items.append('【逻辑函数】\nOut = '+d['expression']+'\n! 表示取反，& 表示与，+ 表示或。')
        if d.get('verified_rows'):
            items.append(f"按识别到的接线校验了 {d['verified_rows']} 组输入，请对照原图核对连线。")
    if result.get('review'):
        items.append('【待核对】\n'+'\n'.join(result['review']))
    if result.get('corrections'):
        items.append('【OCR 修正】\n'+'\n'.join(x['before']+' → '+x['after']+'（'+x['reason']+'）'
                       for x in result['corrections']))
    return '\n\n'.join(items)
