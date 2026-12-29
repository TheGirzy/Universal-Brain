import json

from tests.base import Project


class Cover(Project):
    before = {"src/shop.py": "def price():\n    return 1\n", "tests/test_shop.py": "from src.shop import price\n\n\ndef test_price():\n    assert price() == 1\n",
              "src/lonely.py": "def alone():\n    return 1\n", "tests/test_gone.py": "import re\n\n\n@unittest.skip('later')\ndef test_nothing():\n    assert re\n"}

    def commit(self, good, *names):
        self.git("add", "--", *names)
        code, out = self.brain("pre-commit")
        self.assertEqual(code == 0, good, out)
        self.git("commit", "--no-verify", "-qm", "x")
        return out

    def test_new_code_needs_a_test_in_reach(self):
        self.put("src/till.py", "def total():\n    return 2\n")
        out = self.commit(False, "src/till.py")
        self.assertIn("src/till.py: new code (total)", out)
        self.put("src/till.py", "def total():\n    return 3\n")
        self.commit(True, "src/till.py")
        self.put("src/stock.py", "def count():\n    return 2\n")
        self.put("tests/test_stock.py", "from src.stock import count\n\n\ndef test_count():\n    assert count() == 2\n")
        self.commit(True, "src/stock.py", "tests/test_stock.py")
        self.put("src/stock.py", "def count():\n    return 2\n\n\ndef more():\n    return 3\n")
        self.commit(True, "src/stock.py")
        self.put("src/prices.py", "LIMIT = 3\n")
        self.commit(True, "src/prices.py")

    def test_other_kinds_of_tests_and_moved_code_count(self):
        code = "pub fn total() -> i32 {\n    2\n}\n"
        for n, (name, text) in enumerate({"tests/integration.rs": "fn a() {}\n", "cypress/e2e/login.cy.ts": "it('x')\n", "tests/conftest.py": "a = 1\n", "shop/tests/vat_checks.py": "a = 1\n", "src/it/java/ShopIT.java": "class ShopIT {}\n"}.items()):
            self.put(f"src/part{n}.rs", code.replace("total", f"total{n}"))
            self.put(name, text)
            self.commit(True, f"src/part{n}.rs", name)
        self.put("src/inline.rs", code.replace("total", "inline") + "#[cfg(test)]\nmod tests {\n    #[test]\n    fn a() {}\n}\n")
        self.commit(True, "src/inline.rs")
        self.put("make.ps1", "function Make-It {\n    1\n}\n")
        self.commit(True, "make.ps1")
        self.put("src/lonely.py", "LEFT = 1\n")
        self.put("src/elsewhere.py", "def alone():\n    return 1\n")
        self.commit(True, "src/lonely.py", "src/elsewhere.py")

    def test_an_exception_with_a_reason_and_the_switch(self):
        facts = json.loads(self.text("Brain/project.json"))
        self.assertTrue(facts["guards"]["tests"])
        self.put("Brain/project.json", json.dumps({**facts, "tests": {"without": {"src/effects/**": "judged by eye"}}}))
        self.put("src/effects/glow.py", "def glow():\n    return 2\n")
        self.commit(True, "src/effects/glow.py")
        self.put("Brain/project.json", json.dumps({**facts, "tests": {"without": ["src/effects/**"]}}))
        self.assertIn("tests.without", self.bad("doctor"))
        self.put("Brain/project.json", json.dumps({**facts, "guards": {**facts["guards"], "tests": False}}))
        self.put("src/other.py", "def other():\n    return 2\n")
        self.commit(True, "src/other.py")

    def test_a_test_that_uses_something_gone_is_named(self):
        self.put("src/shop.py", "def cost():\n    return 1\n")
        out = self.good("tests", "--list")
        self.assertIn("tests/test_shop.py names price, which is gone", out)
        (self.root / "src/shop.py").unlink()
        self.assertIn("names price", self.good("tests", "--list"))

    def test_the_audit(self):
        out = self.good("tests", "--audit")
        bare, rest = out.split("Tests that name no code")
        self.assertIn("src/lonely.py", bare)
        self.assertNotIn("src/shop.py", bare)
        self.assertIn("tests/test_gone.py", rest)
        self.assertIn("switched off", rest)
        self.assertIn("Pipeline: none", rest)
        self.put(".github/workflows/x.yml", "on: push\n")
        self.assertIn("Pipeline: .github/workflows/x.yml", self.good("tests", "--audit"))
