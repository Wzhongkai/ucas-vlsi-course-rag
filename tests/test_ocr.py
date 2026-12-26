"""纯离线测试。所有电路和题面即时绘制，不需要课程 PDF、数据库、账户或生成模型。"""
from contextlib import redirect_stdout,redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import patch
import json
import random
import re
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
import cv2
import numpy as np
from diagram_factory import selector,static_gate,rc_problem,inverters
import read_circuit
from circuit_reader import describe,parse_mux,timing,paths,passive
from cmos_image import verify_output
from mos_network import parse_static
from picture_text import decode,inspect_picture,as_text,normalize_ocr
from solvers import truth


def diagram(raw):
    return describe(cv2.cvtColor(decode(raw),cv2.COLOR_BGR2GRAY),[])


def label(text,x,y):
    return dict(text=text,box=[x-40,y-10,x+40,y+10],confidence=.99)


class WireTests(unittest.TestCase):
    def test_complementary_static_network_variants(self):
        # 绘图输入使用串联列表和并联元组，预期表达式独立给出，允许化简后等价。
        nets=[('A','!A'),(['A','B'],'!(A&B)'),(('R','S','T'),'!(R+S+T)'),
              ((['A','B'],'C'),'!(A&B+C)'),([('A','B'),('C','D')],'!((A+B)&(C+D))')]
        variants=[(1.,'tiro',1.5,'png'),(.75,'helv',1.5,'png'),(1.25,'tiro',1.4,'png'),
                  (1.4,'helv',1.8,'jpg'),(.9,'tibo',1.8,'png')]
        for net,answer in nets:
            for scale,font,width,fmt in variants:
                with self.subTest(net=net,font=font,scale=scale,fmt=fmt):
                    d=diagram(static_gate(net,scale,font,width,fmt=fmt))
                    self.assertEqual(d['kind'],'static')
                    self.assertEqual(parse_static(d['text'])['topology'],d['topology'])
                    self.assertIn('Out',d['nets'])
                    self.assertEqual(d['verified_rows'],2**len(set(re.findall('[A-Z]',answer))))
                    self.assertTrue(truth(d['expression'],answer).startswith('两式在所有输入上等价'))
                    self.assertEqual(verify_output(d['topology'],'Out='+answer)['different'],0)
                    self.assertGreater(verify_output(d['topology'],'Out=!('+answer+')')['different'],0)

    def test_selector_independent_labels_polarity_and_scale(self):
        for names in ['ABC','DEF','XYZ','JKL','KRT','QCS','FEN','BHD','ASZ','JHR']:
            for rev,nor,scale,ctrl,font in [(False,False,1,'P','tiro'),(True,True,1.3,'S','helv'),
                                            (True,False,.8,'W','tiro'),(False,True,.9,'M','tibo')]:
                with self.subTest(names=names,reverse=rev,nor=nor,scale=scale):
                    d=diagram(selector(rev,False,scale,ctrl,nor,names,font))
                    self.assertEqual(d['kind'],'mux')
                    upper=('+' if nor else '&').join(names[:2])
                    self.assertEqual(d['topology']['upper'],upper)
                    self.assertEqual(d['topology']['lower'],names[2])
                    self.assertEqual(d['topology']['en0'],ctrl if rev else '!'+ctrl)
                    self.assertEqual(d['topology']['en1'],'!'+ctrl if rev else ctrl)
                    self.assertEqual(parse_mux(d['text'])['expression'],d['expression'])
                    self.assertEqual(d['verified_rows'],2**len(set(names+ctrl)))
                    self.assertEqual(verify_output(d['topology'],'Out='+d['expression'])['different'],0)

    def test_ambiguous_network_never_guesses_formula(self):
        for kwargs in [dict(omit='B'),dict(cut=True),dict(pullup=['A','B'])]:
            d=diagram(static_gate(['A','B'],**kwargs))
            self.assertNotIn('expression',d)
            self.assertEqual(d['kind'],'partial')
        self.assertNotIn('expression',diagram(selector(missing=True)))
        with self.assertRaises(ValueError):
            parse_static('上拉导通 = !C\n下拉导通 = A+B')
        with self.assertRaises(ValueError):
            parse_mux('上路下拉=A\n下路下拉=B\n上路使能=S\n下路使能=S')

    def test_editable_connections(self):
        d=diagram(selector(control='Z'))
        new=d['text'].replace('上路下拉 = A&B','上路下拉 = X+Y').replace('上路使能 = !Z','上路使能 = Z').replace('下路使能 = Z','下路使能 = !Z')
        self.assertEqual(parse_mux(new)['expression'],'(Z)&!(X+Y)+(!Z)&!(C)')
        self.assertEqual(parse_static('上拉导通＝!X+!Y\n下拉导通=XY')['expression'],'!(X&Y)')

    def test_inverter_paths_require_real_wires(self):
        for n in [2,3,4,5]:
            for scale in [.8,1.4]:
                d=diagram(inverters(n,scale))
                self.assertEqual(d['path'],['INV']*n)
                self.assertEqual(d['branches'],[1]*n)
        self.assertIsNone(paths(decode(inverters(3,cut=True))[:,:,0]<210))

    def test_timing_requires_feedback(self):
        img=np.zeros((320,720),np.uint8)
        lines=[label('Reg1',140,200),label('Reg2',400,200),
               label('tmax=34ps tmin=7ps',270,200),label('min=8ps max=22ps',530,200)]
        self.assertEqual(timing(img>0,lines)['kind'],'partial')
        cv2.polylines(img,[np.array([[65,200],[65,60],[605,60],[605,200]])],False,255,2)
        result=timing(img>0,lines[::-1])
        self.assertEqual(result['nets'][0]['min'],'7ps')
        self.assertEqual(result['nets'][1]['max'],'22ps')
        self.assertIn('rmin=8ps',result['text'])

    def test_rc_requires_resistor_capacitor_and_ground(self):
        img=np.zeros((260,520),np.uint8)
        pts=[(30,60),(180,60)]+[(190+i*13,60+(-1)**i*14) for i in range(7)]+[(280,60),(445,60)]
        cv2.polylines(img,[np.array(pts)],False,255,2)
        for a,b in [((340,60),(340,139)),((302,139),(378,139)),
                    ((302,151),(378,151)),((340,151),(340,226))]:
            cv2.line(img,a,b,255,2)
        lines=[label('R=31kΩ',220,26),label('C=53fF',410,156)]
        self.assertIsNone(passive(img>0,lines))
        cv2.line(img,(300,226),(380,226),255,2)
        rc=passive(img>0,lines)
        self.assertEqual(rc['nets'],[['Vin','R','Vout'],['Vout','C','GND']])
        self.assertIn('53fF',rc['text'])


class LocalOcrTests(unittest.TestCase):
    def test_real_ocr_regenerates_values(self):
        rng=random.Random(128)
        for _ in range(4):
            r,c=rng.sample(range(14,97),2)
            scan=inspect_picture(rc_problem(r,c))
            text=re.sub(r'\s','',scan['editable'])
            self.assertIn('R='+str(r),text)
            self.assertIn('C='+str(c),text)
            self.assertTrue(all(len(row['box'])==4 for row in scan['lines']))
            self.assertNotIn('expression',scan['diagram'])

    def test_concentration_and_exponent_are_contextual(self):
        for exp in [14,16,17,19,20]:
            src=f'掺杂浓度 NA=10{exp}原子/cm3，tox=6x10-9m，Ls=Ld=8μm'
            val,edits=normalize_ocr(src)
            self.assertIn('NA=10^'+str(exp),val)
            self.assertIn('6×10^-9m',val)
            self.assertIn('Ls=LD=8μm',val)
            self.assertTrue(all(set(row)=={'before','after','reason'} for row in edits))
        self.assertEqual(normalize_ocr('总数为 1020，编号 1016')[0],'总数为 1020，编号 1016')

    def test_invalid_images_and_dark_theme(self):
        for data in (b'',b'not-a-png',cv2.imencode('.png',np.zeros((6,6),np.uint8))[1].tobytes()):
            with self.assertRaises(ValueError):
                inspect_picture(data)
        dark=255-decode(static_gate(['A','B']))
        data=cv2.imencode('.png',dark)[1].tobytes()
        self.assertEqual(diagram(data)['expression'],'!(A&B)')

    def test_cli_in_arbitrary_directory_without_databases(self):
        with tempfile.TemporaryDirectory(prefix='vlsi OCR ') as tmp:
            pic=Path(tmp)/'可变输入 47.png'
            pic.write_bytes(static_gate((['A','B'],'C')))
            output=Path(tmp)/'data.json'
            def run(*params):
                stdout=StringIO()
                with patch.object(sys,'argv',['read_circuit.py',str(pic),*params]),redirect_stdout(stdout),redirect_stderr(StringIO()):
                    code=read_circuit.main()
                    return code,stdout.getvalue()
            self.assertEqual(run('--json','-o',str(output))[0],0)
            raw=output.read_text('utf8')
            item=json.loads(raw)
            self.assertIn('!(A&B+C)',as_text(item))
            self.assertEqual(item['diagram']['verified_rows'],8)
            self.assertIn('下拉导通 = A&B+C',item['editable'])
            with patch('picture_text.inspect_picture',return_value=item):
                self.assertEqual(run('--input')[1].strip(),item['editable'])
                self.assertEqual(run('--raw')[1].strip(),item['raw'])
                self.assertNotEqual(run('--json','-o',str(output))[0],0)
                self.assertEqual(output.read_text('utf8'),raw)
                for _ in range(2):self.assertEqual(run('--save')[0],0)
                self.assertEqual(len(list(Path(tmp).glob('*.txt'))),2)


if __name__=='__main__':
    unittest.main()
