"""本机读图。可直接运行 python read_circuit.py 题图.png 或者加 --json。"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))


def main():
    parser=argparse.ArgumentParser(description='电路图转文字，离线识别题干、元件、连接与逻辑关系。')
    parser.add_argument('image',type=Path,help='PNG、JPEG 或 WebP 题图')
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--json',action='store_true',help='包含坐标、置信度、连线和待核对项')
    group.add_argument('--input',action='store_true',help='只输出网页检索框中的可编辑题面')
    group.add_argument('--raw',action='store_true',help='只输出未经术语修正的 OCR 原文')
    parser.add_argument('-o','--output',type=Path,help='新建 UTF-8 文件，不覆盖已有文件')
    parser.add_argument('--save',action='store_true',help='在原图旁另存文本')
    args=parser.parse_args()
    try:
        from picture_text import inspect_picture,as_text
        if not args.image.is_file() or not 0<args.image.stat().st_size<=15*1024*1024:
            raise ValueError('请选择一张 15 MiB 以内的题图。')
        result=inspect_picture(args.image.read_bytes())
        if not (result['raw'] or result['figure']):
            raise ValueError('未识别到可靠的文字或连线，请用更清晰的题图重试。')
        text=(json.dumps(result,ensure_ascii=False,indent=2) if args.json else
              result['raw'] if args.raw else result['editable'] if args.input else as_text(result))
        if args.save and not args.output:
            suffix='.json' if args.json else '.txt'
            for i in range(1000):
                extra='' if not i else '-'+str(i)
                path=args.image.with_name(args.image.stem+'.读图'+extra+suffix)
                if not path.exists():
                    args.output=path
                    break
            else:
                raise ValueError('请用 -o 指定一个新的输出文件名。')
        if args.output:
            with args.output.open('x',encoding='utf8') as fp:
                fp.write(text+'\n')
            print('已保存至',args.output,file=sys.stderr)
        else:
            print(text)
        return 0
    except ImportError:
        print('请在项目的 Python 环境中安装 requirements.txt 中的依赖。',file=sys.stderr)
    except (OSError,RuntimeError,ValueError) as exc:
        print('未完成读图。',str(exc),file=sys.stderr)
    return 1


if __name__=='__main__':
    sys.exit(main())
