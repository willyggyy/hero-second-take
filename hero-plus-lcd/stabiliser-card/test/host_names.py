import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import build
def names():
    from pycparser import c_parser
    c = build.cc.Compiler(c_parser.CParser().parse(build.source())); return c.enums
