"""Windows 源码包的首次启动准备。便携版无需执行。"""
from importlib import metadata
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def pending(requirements):
    """已满足该项目锁定版本时，避免离线启动仍去访问包仓库。"""
    for line in requirements.read_text(encoding='utf-8-sig').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        name, sep, version = line.partition('==')
        if not sep:
            return True
        try:
            if metadata.version(name.strip()) != version.strip():
                return True
        except metadata.PackageNotFoundError:
            return True
    return False


def main():
    if sys.version_info[:2] != (3, 12) or struct.calcsize('P') != 8:
        sys.exit('已有环境需要 Python 3.12 64 位。请用新目录安装，现有环境已保留。')
    if sys.prefix == sys.base_prefix or Path(sys.prefix).resolve() != (ROOT / '.venv').resolve():
        sys.exit('请从项目目录双击“启动知识库.cmd”，依赖只安装到项目的 .venv 中。')
    requirements = ROOT / 'requirements.txt'
    if pending(requirements):
        print('正在安装 OCR、向量检索与计算依赖。首次配置需要联网。', flush=True)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check',
                        '-r', str(requirements)], cwd=ROOT, check=True)
    print('正在校验课程库和检索模型。缺少检索模型时将下载约 95 MB。', flush=True)
    return subprocess.call([sys.executable, '-B', '-X', 'utf8', 'run.py', '--prepare'], cwd=ROOT)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit('环境准备未完成。' + str(exc))
