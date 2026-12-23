"""A small real project for the tests: real code, real tests, and a runner that writes JUnit XML without needing pytest."""
import subprocess
import sys
from pathlib import Path

import test_flow

RUNNER = '''\
import glob, importlib.util, os, sys, xml.sax.saxutils as x
sys.dont_write_bytecode = True      # the tests edit a file twice in one second, at one size: Python would run the old bytecode
sys.path.insert(0, os.getcwd())
rows = []
for path in sorted(glob.glob("tests/test_*.py")):
    module = os.path.basename(path)[:-3]
    try:
        spec = importlib.util.spec_from_file_location(module, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    except Exception as e:
        rows.append((module, "load", repr(e)))
        continue
    for name, fn in list(vars(m).items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                rows.append((module, name, None))
            except Exception as e:
                rows.append((module, name, repr(e)))
with open(".tracespec-junit.xml", "w", encoding="utf-8") as f:
    f.write("<testsuite>")
    for c, n, err in rows:
        f.write("<testcase classname=%s name=%s>" % (x.quoteattr(c), x.quoteattr(n)))
        f.write("" if err is None else "<failure message=%s/>" % x.quoteattr(err))
        f.write("</testcase>")
    f.write("</testsuite>")
'''

CART = '''\
def total(items):
    """The sum of the items, with 10% off above 100."""
    if any(i < 0 for i in items):
        raise ValueError("negative price")
    result = sum(items)
    return result * 0.9 if result > 100 else result
'''

STRONG = '''\
from shop.cart import total


def test_AC1_sum():
    assert total([1, 2]) == 3
    assert total([100]) == 100
    assert total([101]) == 90.9
    assert total([0]) == 0
    try:
        total([-1])
    except ValueError:
        return
    raise AssertionError("a negative price was accepted")


def test_AC2_gift_card():
    assert total([200]) == 180
'''

WEAK = '''\
from shop.cart import total


def test_AC1_sum():
    assert total([1, 2]) > 0


def test_AC2_gift_card():
    assert total([200]) is not None
'''


class RealEnv(test_flow.Env):
    """Env with code that runs and tests that test it."""

    def __init__(self, tmp, tests=STRONG, code=CART):
        super().__init__(tmp)
        self.write("runtests.py", RUNNER)
        self.write("shop/__init__.py", "")
        self.write("shop/cart.py", code)
        self.write("tests/test_cart.py", tests)
        self.state["layout"]["testCmd"] = [sys.executable, "runtests.py"]
        self.save()

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))

    def read(self, rel):
        return (self.root / rel).read_text(encoding="utf-8")

    def replace(self, rel, old, new):
        text = self.read(rel)
        assert old in text, (rel, old)
        self.write(rel, text.replace(old, new))

    def files(self):
        """Every file of the project with its content, without git's own, the local cache and compiled Python."""
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in Path(self.root).rglob("*")
                if p.is_file() and not {".git", "cache", "__pycache__"} & set(p.parts)}

    def git_init(self):
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.root)], capture_output=True, check=True)
        self.write(".gitignore", ".tracespec/cache/\n.tracespec-junit.xml\n.tracespec-check.json\n__pycache__/\n")
        test_flow.commit(self.root, "start")

    def built_change(self, code="shop/cart.py::total"):
        """Change add-cart, approved, with its task done and its code recorded."""
        self.add_change("add-cart", test_flow.DELTA_1, test_flow.TASKS_OPEN)
        rc, out = self.approve("add-cart")
        assert rc == 0, out
        self.tasks_file("add-cart").write_text(test_flow.TASKS_DONE_1.rstrip("\n") + f" symbols: {code}\n")

    def archived_change(self):
        self.built_change()
        rc, out = self.run("--archive", "--ir-open", "0", "--change", "add-cart")
        assert rc == 0, out
