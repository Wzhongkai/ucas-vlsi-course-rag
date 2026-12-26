"""把读图的多种证据合并为可编辑、可复算的文字。来源信息单列，防止参考页码参与参数绑定。"""
from functools import lru_cache
import re
import sqlite3
import zipfile
from contextlib import closing

from diagram_geometry import geometry, outline_report, waveform_text
from figure_index import BASE, INDEX, Query, area, common, disjoint, load


def _reference(hit):
    row = hit['card']
    ref = {key: row[key] for key in ('id','title','source','page','chapter','number','heading','caption','reviewed')
           if row.get(key)}
    ref.update(bounds=hit['bounds'], agreement=hit['score'])
    if hit['changed']:
        ref['different'] = True
    if hit.get('texture'):
        ref['texture'] = True
    if hit.get('also'):
        ref['also'] = [dict(id=c['id'], page=c['page'], chapter=c['chapter'], number=c.get('number',''),
                            heading=c['heading']) for c in hit['also'][:5]
                       if c['id']!=row['id']]
    return ref


def _document(hit):
    """生成器件、端口、网络和时序结构。逻辑函数由接线推导并检查，卡片不存作业答案。"""
    from circuit_reader import mux_record, selector_record, domino_record
    from mos_network import static_record
    row = hit['card']
    result = {k: row[k] for k in ('kind','labels','devices','nets','width','path','branches','clocks',
                                  'waves','wires','values','features','ports','axes') if k in row}
    kind = row['kind']
    lines = [row['text']] if row.get('text') else []
    if kind == 'mux' and 'selector' in row:
        result.update(mux_record(row['selector']))
        lines.append(result['text'])
    elif kind == 'selector':
        result.update(selector_record(row['select'],row['low'],row['high']))
        lines.append(result['text'])
    elif kind == 'static':
        result.update(static_record(row['pun'], row['pdn']))
        lines.append(result['text'])
    elif kind == 'domino' and 'eval' in row:
        result.update(domino_record(row['eval']))
        lines.append(result['text'])
    elif kind == 'effort' and 'branches' in row:
        lines += ['逻辑努力主路径 path=['+','.join(row['path'])+']',
                  '分支比 b=['+','.join(map(str,row['branches']))+']']
    elif kind == 'timing' and 'nets' in row:
        for tag, prefix, n in zip(('正向','反馈'), ('f','r'), row['nets']):
            lines.append(f"{tag} {n['source']} → 组合逻辑 → {n['target']}，"
                         f"{prefix}max={n['max']}，{prefix}min={n['min']}。")
    result.update(text='\n'.join(lines), bounds=hit['bounds'], references=[_reference(hit)])
    return result


def _illustration(doc, hit, gray, lines):
    """没有核过接线的插图仅提供实测图形及标签。书上的邻段、公式、示例数值不作题设。"""
    from circuit_reader import describe
    row = hit['card']
    if row.get('reviewed'):
        return doc
    features = doc['geometry']
    caption = row.get('caption','')
    lines_in = [s for s in lines if inside(s['box'],hit['bounds'])]
    facts = []
    if hit.get('texture'):
        # 深色显微图、掩膜和芯片版图的明暗边缘不能当成电路连线或波形。
        doc['kind'] = 'layout' if row.get('kind')=='layout' else 'illustration'
        doc['verified'] = False
        labels = '、'.join(s['text'] for s in features['labels'][:16])
        doc['text'] = '按灰度纹理定位到教材插图，图内接线尚未确认。'
        if row.get('topic'):
            doc['text'] += '\n原图主题（据图注）'+row['topic']+'。'
        if labels:
            doc['text'] += '\n可见标注（OCR）'+labels
        return doc
    if row.get('topic'):
        facts.append('关联主题（据原书图注）'+row['topic']+'。')
    elif caption and not re.search(r'[\d=]', caption):
        facts.append('原书图注（OCR）'+caption[:68])
    if (row['kind']=='waveform' or re.search('波形|时序|timing|waveform',caption,re.I)) and features['edges']:
        facts.append(waveform_text(features['edges']))
    if row['kind'] in ('table','chart','curve','code'):
        from picture_text import ordered_lines
        cells = [s for s in lines_in if s['confidence'] >= .73]
        if cells:
            facts.append('图内可见文字（按行，OCR）\n'+ordered_lines(cells[:64])[:800])
    else:
        x,y,r,b = hit['bounds']
        part = gray[y:b,x:r]
        if (min(part.shape)>=52 and row['kind'] not in ('layout','waveform') and
                max(len(features['vertical']),len(features['horizontal'])) < 150):
            local = [dict(s,box=[a-(x if j%2==0 else y) for j,a in enumerate(s['box'])])
                     for s in lines_in]
            # 只有从当前截图独立复原出互补接线的静态网络、传输门才附逻辑函数。
            live = describe(part.copy(),local)
            if live.get('topology') and live.get('verified_rows'):
                doc.update({k:v for k,v in live.items() if k not in ('bounds','devices','text')})
                facts.append(live['text'])
            elif not hit['changed'] or row.get('kind') in ('logic','network','latch','dynamic'):
                graph = _add_graph(features,part,local,(x,y))
                if graph:
                    facts.append(graph['text'])
        report = outline_report(features)
        if report:
            facts.append(report)
        elif features['labels']:
            facts.append('图内可见标注（OCR）'+'、'.join(s['text'] for s in features['labels'][:20]))
    if not features['labels'] and not features['edges'] and not features.get('gates') and len(features['horizontal'])+len(features['vertical'])<5:
        if features['regions']:
            facts.append(f"图内有 {len(features['regions'])} 个较大轮廓，无法从轮廓直接确认接线和数值。")
    if not facts:
        facts.append('已定位教材插图，当前截图无法确定具体接线或数值。')
    doc['text'] = '\n'.join(facts)
    doc['verified'] = bool(doc.get('verified_rows'))
    if not doc['verified'] and (features.get('gates') or row['kind'] in
                                ('network','pass','logic','latch','dynamic','circuit')):
        doc['review'] = ['已定位原图，尚未逐条确认接线。请核对反相标记和交点。']
    return doc


def _add_graph(features,gray,lines,offset=(0,0)):
    if len(features['horizontal'])<3 or len(features['horizontal'])>140:
        return
    from logic_drawing import trace_gates
    graph = trace_gates(gray, lines, offset=offset)
    if graph:
        features.update(gates=graph['gates'],connections=graph['connections'])
        if graph.get('candidate_expression'):
            features['candidate_expression'] = graph['candidate_expression']
    return graph


def _join(docs):
    if len(docs) == 1:
        return docs[0]
    # 同一幅图里的多个视图分别保留。不要把左右不同电路的上下拉接成一张网。
    parts = sorted(docs, key=lambda d: d['bounds'][1])
    if min(d['bounds'][3] for d in parts) > max(d['bounds'][1] for d in parts):
        parts.sort(key=lambda d: d['bounds'][0])
    text = '\n'.join('图'+str(i)+'　'+d['text'] for i,d in enumerate(parts,1))
    reviews = list(dict.fromkeys(msg for d in parts for msg in d.get('review',[])))
    kinds = {d['kind'] for d in parts}
    kind = ('bus' if kinds == {'bus','section'} else 'partial' if 'partial' in kinds else 'multiple')
    if sum(bool(d.get('topology')) for d in parts)>1:
        reviews.append('包含多个不同的电路，请分图核对或裁剪到要计算的电路。')
    return dict(kind=kind, text=text, panels=parts, review=reviews,
                references=[r for d in parts for r in d.get('references',[])])


def _safe_atlas(name):
    path = INDEX / (name+'.npz')
    if not path.is_file():
        return None
    try:
        return load(path)
    except (OSError, ValueError, EOFError, KeyError, zipfile.BadZipFile):
        # 纯笔记模式、导入新的教材期间以及不完整的便携拷贝仍可按当前图识别。
        return None


@lru_cache(2)
def _digests(database, modified):
    with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro', uri=True)) as db:
        return dict(db.execute('SELECT chapter,digest FROM books'))


def book_sources():
    database = BASE/'data'/'textbooks.sqlite3'
    try:
        return _digests(database, database.stat().st_mtime_ns)
    except (OSError, sqlite3.Error):
        return {}


def _read_atlas(q, *, books=True):
    hw = _safe_atlas('exercises')
    results = hw.search(q, local=False) if hw else []

    def covered(candidates, query):
        if not query.rects:
            return True
        full = area(query.rects[0])
        return any(not t['changed'] and area(t['bounds']) > .79*full for t in candidates)

    # 先做小索引轮廓检索。明显是完整作业图时无需加载教材或计算局部关键点。
    if covered(results,q):
        return results, q.ink
    shelf = book_sources() if books else {}
    atlas = _safe_atlas('textbooks') if shelf else None
    scan = Query(q.gray,scan=True) if atlas else None

    def illustrations(local):
        def current(card):
            return shelf.get(card['chapter']) == card['digest']
        if not atlas:
            return []
        hits = []
        for hit in atlas.search(scan, strict=False, local=local):
            if current(hit['card']):
                copies = atlas.copies.get(hit['card']['id'], [])
                if hit.get('also') or len(copies)>1:
                    alternatives = [*hit.get('also',[]),*copies]
                    hit['also'] = list({c['id']:c for c in alternatives if current(c)
                                       and c['id']!=hit['card']['id']}.values())
                hits.append(hit)
        return hits

    if atlas:
        located = illustrations(False)
        if covered(located, scan) and located:
            return located, scan.ink
        if not results and not any(not t['changed'] for t in located):
            try:
                textured = atlas.texture(q.gray)
            except (OSError,ValueError,EOFError,KeyError,zipfile.BadZipFile):
                textured = None
            if textured and shelf.get(textured['card']['chapter'])==textured['card']['digest']:
                return [textured],scan.ink
    if hw:
        results = hw.search(q)
    if atlas and not covered(results, q):
        # 同一张图中可能并排放了作业和教材的两个独立子图。
        results = disjoint(results + illustrations(True))
    return results, scan.ink if scan else q.ink


def diagram_regions(doc):
    items = doc.get('panels') or [doc]
    return [p['bounds'] for p in items if 'bounds' in p]


def inside(box, region):
    x, y, r, b = box
    l, t, u, v = region
    # OCR 的框可能比字形宽。中心及交叠比例同时满足才移除，避免吞掉旁边的题干。
    return (2*l-6 <= x+r <= 2*u+6 and 2*t-6 <= y+b <= 2*v+6 and
            common(box, (l-4,t-4,u+4,v+4)) >= .43*max(1, area(box)))


def visible_body(lines, doc):
    if doc.get('references'):
        rects = diagram_regions(doc)
        return [l for l in lines if not any(inside(l['box'], b) for b in rects)]
    region = doc.get('bounds')
    if not region:
        return lines
    return [l for l in lines if
            (not re.fullmatch(r'VDD|VSS|GND|Out',l['text'],re.I) and
             ((l['box'][1]+l['box'][3])/2 < region[1] or (l['box'][1]+l['box'][3])/2 > region[3]
              or re.search('[一-龥]{3}',l['text'])))]


def read(gray, lines, topology=None):
    from circuit_reader import describe
    if topology and 'evaluate' in topology:
        from circuit_reader import domino_record
        return domino_record(topology['evaluate'])
    if topology and 'select' in topology:
        from circuit_reader import selector_record
        return selector_record(topology['select'],topology['low'],topology['high'])
    if topology and 'pdn' in topology:
        from mos_network import static_record
        return static_record(topology['pun'],topology['pdn'])
    if topology:
        return describe(gray, lines, topology)
    q = Query(gray)
    hits, mask = _read_atlas(q) if q.rects else ([],q.ink)
    # 对只编了目录的插图，局部差异仍可用于定位。只读截图实测内容，不接收旧图的电路和参数。
    valid = [hit for hit in hits if not hit['changed'] or (
        hit['card']['source']=='book' and not hit['card'].get('reviewed') and
        (hit['score']>=.92 or hit.get('texture')))]
    if valid:
        docs = []
        for hit in valid:
            doc = _document(hit)
            ink = mask if hit['card']['source']=='book' else q.ink
            doc['geometry'] = geometry(ink, lines, hit['bounds'])
            if hit['card']['source']=='book':
                doc = _illustration(doc, hit, gray, lines)
                if hit['changed']:
                    doc['different'] = True
                    doc.setdefault('review', []).append('深色图按灰度纹理定位，未据此判断内部连线。'
                        if hit.get('texture') else '局部笔画存在差异，教材仅供定位，标注按当前图读取。')
            docs.append(doc)
        result = _join(docs)
        if len(valid) < len(hits):
            result.setdefault('review', []).append('另有相似图局部不同，已保留原始标注，未套用参考图的连接。')
        return result
    result = describe(gray, lines)
    if hits:
        # 对变式仅允许根据当前图重新得到的连接。相似图的标注、题号、工具参数均不进入输入框。
        # 门的相对位置未变时，断开的导线不能仅凭布局识别结果重新补上。
        same = any(result.get('topology') and result['topology']==_document(h).get('topology')
                   for h in hits if h['card'].get('reviewed') or h['card']['source']=='exercise')
        if same or result['kind'] in ('text','partial') or result['kind'] not in {h['card']['kind'] for h in hits}:
            result = dict(kind='partial', text='图中有局部差异，请核对标签、连线与控制极性。')
        result.setdefault('review', []).append('截图和资料图有差异，未套用资料图的参数或连线。')
        result['different'] = True
        related = [_reference(hit) for hit in hits if hit['card']['source']=='book' and hit['score']>.92]
        if related:
            result['related'] = related
    if result['kind'] in ('text','partial') and q.rects:
        evidence = geometry(q.ink, lines)
        edges = evidence['edges']
        plots = (len(edges) >= 2 and len(evidence['horizontal']) <= 4*len(edges)+4 and
                 len(evidence['vertical']) <= len(edges)+2 and len(evidence['junctions']) <= 1)
        graph = _add_graph(evidence,gray,lines)
        if graph:
            result['kind'] = 'partial'
            result['text'] = '\n'.join(x for x in (result.get('text'),graph['text']) if x)
            result.setdefault('review', []).append('门编号和连接来自当前像素。请核对各门输入和反相圆圈后提交。')
        elif plots and not hits:
            result = dict(kind='waveform', text=waveform_text(edges), waves=[e['direction'] for e in edges])
        else:
            # 不能把一页文字里的横线或表格推断成 MOS 网络。
            report = outline_report(evidence)
            if report and (result['kind']=='partial' or (len(lines)<16 and
                    (len(evidence['junctions']) >= 2 or len(evidence['rings']) >= 1))):
                result['kind'] = 'partial'
                if result.get('text'):
                    result['text'] += '\n'+report.split('OCR 标注')[0].strip()
                else:
                    result['text'] = report
                if not result.get('review'):
                    result['review'] = ['只确认了局部图形，请核对连线、信号名与反相标记。']
        if result['kind']!='text':
            result['geometry'] = evidence
    elif result['kind']!='text':
        result['geometry'] = geometry(q.ink, lines, result.get('bounds'))
    return result
