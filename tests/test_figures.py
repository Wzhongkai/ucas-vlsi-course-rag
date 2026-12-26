"""自绘网络、断线、时钟极性及教材版本隔离。核心测试无需课件、图片或模型。"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from diagram_geometry import geometry
from exam_input import normalize
from exam_models import compute
from figure_evidence import read
from logic_drawing import trace_gates
from picture_text import normalize_ocr
from solvers import truth


def network(invert=False):
    """自绘多级组合门，不使用数据库或题目截图。"""
    gray = np.full((284, 542), 255, dtype=np.uint8)
    labels = []

    def wire(*pts):
        cv2.polylines(gray, [np.array(pts, np.int32)], False, 0, 2, cv2.LINE_AA)

    def gate(x, y):
        wire((x+48, y-30), (x, y-30), (x, y+30), (x+48, y+30))
        cv2.ellipse(gray, (x+48, y), (30,30), 0, -90, 90, 0, 2, cv2.LINE_AA)

    for i, y in enumerate((80, 200)):
        gate(140, y)
        for j, v in enumerate((y-16, y+16)):
            wire((60, v), (140, v))
            labels.append(dict(text='ABCD'[i*2+j], box=[30,v-9,51,v+9], confidence=.99))
        pin = 124+i*32
        wire((218, y), (280, y), (280, pin), (348, pin))
    gate(348, 140)
    if invert:
        cv2.circle(gray, (433, 140), 7, 0, 2, cv2.LINE_AA)
    wire((440 if invert else 426, 140), (519, 140))
    return gray, labels


class FigureTests(unittest.TestCase):
    def test_dark_layout_requires_detail_and_correct_index(self):
        from document_tone import build, find
        gray = np.full((168, 204), 70, dtype=np.uint8)
        for j in range(6):
            cv2.rectangle(gray, (20+j*13, 13+j*10), (180-j*9, 150-j*9), 137, 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'features.npz'
            self.assertEqual(build(path,[({'id':'chip'},gray)],'edition-a'),1)
            self.assertEqual(find(gray,path,'edition-a')[0][0],'chip')
            self.assertFalse(find(gray,path,'edition-b'))
            self.assertFalse(find(np.full_like(gray,80),path,'edition-a'))

    def test_new_gate_network(self):
        with patch('figure_evidence._safe_atlas', return_value=None):
            for inv in (True, False):
                gray, labels = network(inv)
                result = read(gray, labels)
                features = result['geometry']
                self.assertEqual(result['kind'], 'partial')
                self.assertFalse(result.get('verified_rows'))
                self.assertEqual(len(features['connections']), 2)
                self.assertEqual(features['gates'][-1]['type'], 'NAND' if inv else 'AND')
                expr = features['candidate_expression']
                target = '!(A&B&C&D)' if inv else 'A&B&C&D'
                self.assertTrue(truth(expr, target).startswith('两式在所有输入上等价'))
                self.assertTrue(result['review'])
                json.dumps(result, ensure_ascii=False)

    def test_ambiguous_gate_input(self):
        for mode in ('gap', 'cross', 'blank', 'conflict'):
            with self.subTest(mode=mode):
                gray, labels = network()
                if mode == 'gap':
                    gray[114:132,293:304] = 255
                elif mode == 'cross':
                    cv2.line(gray, (307,60), (307,205), 0, 2)
                elif mode == 'blank':
                    labels = []
                else:
                    labels.append(dict(labels[0], text='X'))
                graph = trace_gates(gray, labels)
                self.assertNotIn('candidate_expression', graph)
                self.assertIn('?', graph['text'])
                if mode == 'cross':
                    self.assertTrue(graph['uncertain'])

    def test_junction_types_and_coordinates(self):
        ink = np.zeros((260, 450), np.uint8)
        cv2.line(ink, (40,120), (409,120), 1, 2)
        for x,y in [(100,120), (200,40), (310,40)]:
            cv2.line(ink, (x,y), (x,213), 1, 2)
        cv2.circle(ink, (310,120), 6, 1, -1)
        features = geometry(ink, [], [20,20,420,240])
        self.assertEqual([t for _,_,t in features['junctions']], ['T','cross','dot'])
        self.assertTrue(all(abs(n[0]-x)<=2 for n,x in zip(features['junctions'],[100,200,310])))

    def test_unnumbered_step_wave(self):
        gray = np.full((240, 420), 255, np.uint8)
        for y,dy in ((85,-45), (135,45)):
            cv2.polylines(gray, [np.int32([(30,y),(170,y),(170,y+dy),(381,y+dy)])], False, 0, 2)
        with patch('figure_evidence._safe_atlas', return_value=None):
            result = read(gray, [])
        self.assertEqual(result.get('waves'), ['↑','↓'])
        self.assertNotIn('ns', result['text'])

    def test_signal_edit_decides_phase(self):
        template = ('第一级 NMOS 传输管栅接 {}CLK，输出经反馈反相器保持。\n'
                    '第二级 NMOS 传输管栅接 {}CLK，同样有反馈反相器。')
        for a,b,edge in [('', '!', '下降沿'), ('!', '', '上升沿'), ('', '', None)]:
            result = compute('latch', {}, normalize(template.format(a,b)))
            if edge:
                self.assertEqual(result['outputs']['触发边沿']['value'], edge)
            else:
                self.assertTrue(result['issues'])
                self.assertFalse(result['outputs'])
        self.assertFalse(compute('latch', {}, '仅有一个 CLK')['outputs'])

    def test_contextual_ocr(self):
        text, edits = normalize_ocr('寄存器 te-4,\nmin=2ns，tc-q,max=4ns')
        self.assertEqual(text, '寄存器 tcq,min=2ns，tcq,max=4ns')
        self.assertTrue(edits)
        self.assertEqual(normalize_ocr('te-4,min=2ns')[0], 'te-4,min=2ns')
        self.assertIn('εr=3.45', normalize_ocr('相对介电常数 E\n=3.45')[0])
        self.assertIn('Ld=1.5μm，Ls=LD=5μm', normalize_ocr('漏区 Ld=1.5μm，Ls=LD=5μm')[0])

    def test_empty_or_unknown_shelf(self):
        gray, labels = network()
        with patch('figure_evidence.book_sources', return_value={}), \
             patch('figure_evidence._safe_atlas', return_value=None) as load:
            self.assertEqual(read(gray, labels)['kind'], 'partial')
            load.assert_called_once_with('exercises')
        self.assertFalse(read(np.full_like(gray, 255), []).get('expression'))


@unittest.skipUnless((ROOT/'data'/'solutions.sqlite3').is_file() and
                     (ROOT/'notes'/'figures'/'exercises.npz').is_file(), '需要作业原图和索引')
class ChangedFigures(unittest.TestCase):
    @staticmethod
    def picture(key):
        with closing(sqlite3.connect((ROOT/'data'/'solutions.sqlite3').as_uri()+'?mode=ro', uri=True)) as conn:
            data = conn.execute('SELECT blob FROM assets WHERE key=?',(key,)).fetchone()[0]
        return cv2.imdecode(np.frombuffer(data, np.uint8), 0)

    @patch('figure_evidence.book_sources', return_value={})
    def test_reference_does_not_override_edits(self, _):
        for key, (x,y,r,b) in [
                ('16-3',(511,83,537,91)), ('16-3',(511,541,535,548)),
                ('16-3',(496,235,513,250)), ('16-3',(241,103,262,127)),
                ('16-3',(560,230,584,259)), ('17-1',(548,30,614,39)),
                ('20-1',(353,141,382,167))]:
            with self.subTest(key=key, region=(x,y)):
                gray = self.picture(key)
                gray[y:b,x:r] = 255
                if key == '20-1':
                    cv2.putText(gray, '27', (355,163), cv2.FONT_HERSHEY_SIMPLEX, .68, 0, 1, cv2.LINE_AA)
                doc = read(gray, [])
                self.assertFalse(doc.get('references'))
                self.assertFalse(doc.get('verified_rows'))
                self.assertNotIn('fmax=25ns', doc['text'])
                self.assertTrue(doc.get('review'))


if __name__ == '__main__':
    unittest.main()
