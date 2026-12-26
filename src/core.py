from pathlib import Path
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
import sqlite3,re,hashlib,unicodedata,os,json
BASE=Path(__file__).resolve().parents[1]
DB=BASE/'data'/'vlsi.sqlite3'
NAMES=['课程作业','导论与数字信号','器件','制造工艺','导线与互连','CMOS 反相器','组合逻辑','时序逻辑','功能设计','存储电路','版图设计']
KINDS={'method':'专题推导','homework':'作业解析','example':'计算变式','guide':'中文教程','page':'课件原页'}
MODEL='Xenova/bge-small-zh-v1.5@75c43b069aac4d136ba6bc1122f995fedcfd2781'
QINS='为这个句子生成表示以用于检索相关文章：'
def sha(blob):return hashlib.sha256(blob).hexdigest()
def read_db(path=DB):
    conn=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    conn.row_factory=sqlite3.Row
    return conn
def parse_ref(ref):
    c,p=ref.split('.');ns=p.split('-');return int(c),int(ns[0]),int(ns[-1])
def label(ref):
    c,a,b=parse_ref(ref)
    return f'第{c}讲 · {NAMES[c]} · P{a}'+(f'–{b}' if a!=b else '')
def hw_pages(id):
    i=int(id[1:3])
    return [1] if i<=11 else [1,2] if i==12 else [2] if i<=14 else [2,3] if i==15 else [3] if i<=17 else [4]
def htitle(id):
    return '作业第'+str(int(id[1:3]))+'题'+(' · '+id[3:].upper() if id[3:] else '')
def norm(s):
    s=unicodedata.normalize('NFKC',s).lower()
    return re.sub(r'[_{}\s$\\]','',s).replace('延迟','延时').replace('反向器','反相器').replace('噪声裕量','噪声容限').replace('噪声裕度','噪声容限').replace('噪音','噪声').replace('开关门限','开关阈值').replace('维持时间','保持时间').replace('密勒','米勒').replace('多米诺','domino').replace('波兹','booth').replace('偏斜','偏差').replace('制程','工艺')
class Encoder:
    def __init__(self):
        d=BASE/'model'
        self.tok=Tokenizer.from_file(str(d/'tokenizer.json'))
        opts=ort.SessionOptions();opts.intra_op_num_threads=min(5,os.cpu_count() or 2);opts.inter_op_num_threads=1
        opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session=ort.InferenceSession(str(d/'model.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])
        self.hash=sha((d/'model.onnx').read_bytes())+':'+sha((d/'tokenizer.json').read_bytes())
    def tokens(self,t):return len(self.tok.encode(t).ids)
    def encode(self,texts,query=False,progress=False):
        ids=[self.tok.encode((QINS if query else '')+s).ids for s in texts]
        if any(len(i)>512 for i in ids):raise ValueError('单段文字超过 512 个嵌入分词，请分段。')
        out=np.zeros((len(ids),512),np.float32)
        order=sorted(range(len(ids)),key=lambda i:len(ids[i]))
        for j in range(0,len(order),12):
            batch=order[j:j+12];n=max(len(ids[k]) for k in batch)
            x=np.zeros((len(batch),n),dtype=np.int64);mask=np.zeros_like(x)
            for i,k in enumerate(batch):
                x[i,:len(ids[k])]=ids[k];mask[i,:len(ids[k])]=1
            y=self.session.run(None,dict(input_ids=x,attention_mask=mask,token_type_ids=np.zeros_like(x)))[0][:,0,:]
            out[batch]=y/np.linalg.norm(y,axis=1,keepdims=True)
            if progress and (j%120==0 or j+12>=len(order)):print('向量进度',min(j+12,len(order)),len(order),flush=True)
        assert np.isfinite(out).all()
        return out
