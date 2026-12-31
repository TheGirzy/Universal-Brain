import json
import os
import sys
from pathlib import Path

from tests.base import HOME, Project, call

FILES = {f"{folder}/f{n}.txt": f"{folder} {n}\n" for folder in ("docs", "art", "game") for n in range(12)}
DEAD = "Only a person"


class Deletion(Project):
    before = {**FILES, ".gitignore": "node_modules/\nbuild/\n.env\n"}

    def setUp(self):
        super().setUp()
        self.git("add", "-A")
        self.git("commit", "-qnm", "brain")

    def asked(self, command, tool="Bash", cwd=None, **kw):
        out = self.hook("PreToolUse", tool_name=tool, tool_input={"command": command}, cwd=str(cwd or self.root), **kw)
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else ""

    def judged(self, commands, tool="Bash", cwd=None):
        code = ("import json,sys; sys.path.insert(0, 'Brain/tools'); import delete_guard; from pathlib import Path\n"
                "for c in json.load(sys.stdin): print(json.dumps(delete_guard.refusal(Path.cwd(), {'tool_name': sys.argv[1], 'cwd': sys.argv[2], 'tool_input': {'command': c}}) or ''))")
        done, out = call([sys.executable, "-c", code, tool, cwd or self.root], self.root, json.dumps(commands))
        self.assertEqual(done, 0, out)
        return dict(zip(commands, map(json.loads, out.splitlines())))

    def refused(self, commands, **kw):
        for command, reason in self.judged(commands, **kw).items():
            with self.subTest(command):
                self.assertTrue(reason, "it passed")

    def passes(self, commands, **kw):
        for command, reason in self.judged(commands, **kw).items():
            with self.subTest(command):
                self.assertEqual(reason, "")

    def test_the_hook_refuses_and_says_what_to_do(self):
        for command in ("rm -rf .", "cd src && rm -rf ../*", "find . -delete"):
            for client in ("claude", "codex"):
                with self.subTest((command, client)):
                    self.assertIn(DEAD, self.asked(command, client=client))
        self.assertIn(DEAD, self.asked("Remove-Item -Recurse -Force .\\*", tool="PowerShell"))
        self.assertIn("Hub", self.asked("rm -rf ."))
        self.assertEqual(self.asked("rm -rf node_modules"), "")

    def test_the_whole_project_in_many_forms(self):
        root = self.root.as_posix()
        self.refused(["rm -rf .", "rm -fr ./", "rm -r -f *", "rm --recursive --force ./*", "rm -rf ./* ./.*", f'rm -rf "{root}"', f"rm -rf '{root}/'*", f'\\rm -rf "{root}"', f'/bin/rm -rf "{root}"',
                      f'sudo rm -rf "{root}"', f'cd .. && rm -rf "{self.root.name}"', "rm -rf ..", "rm -rf ../", 'rm -rf "$PWD"', "rm -rf $(pwd)/*", "rm -rf `pwd`", 'X=. ; rm -rf "$X"', 'rm -rf "$NOT_SET_ANYWHERE"/*',
                      "bash -c 'rm -rf .'", "sh -c \"rm -rf *\"", "echo ok; rm -rf .", "true && (rm -rf .)", "if true; then rm -rf .; fi", "for d in docs art game; do rm -rf \"$d\"; done",
                      "find . -delete", "find . -type f -delete", "find . -mindepth 1 -exec rm -rf {} +", "find . -type f | xargs rm -f", "git ls-files | xargs rm", "git ls-files -z | xargs -0 rm -f", "ls | xargs rm -rf",
                      "git rm -rf .", "git rm -r '*'", "git -C . rm -rf -q .", "rm -rf docs art game", "rm -rf docs/ art/ game/ src", "npx rimraf .", "npx rimraf '**/*'", "rm -rf {docs,art,game}",
                      "bash <<'X'\nrm -rf .\nX", "echo a\nrm -rf .\necho b", "rm -rf \\\n  .", "timeout 5 rm -rf .", "env A=1 rm -rf .", "cmd /c \"rd /s /q .\"", 'cmd //c "del /s /q *"', "rm -rf .git", "rm -rf ./.git/", "rm -rf .git/*", "rm -rf .git/objects", "rm -rf Brain"])

    def test_the_home_folder_drives_and_other_projects(self):
        other = self.base / "other"
        (other / ".git").mkdir(parents=True)
        self.refused(["rm -rf ~", "rm -rf ~/", "rm -rf ~/*", 'rm -rf "$HOME"', "rm -rf ${HOME}/*", "rm -rf /", "rm -rf /*", "rm -rf --no-preserve-root /", "gh repo delete me/it --yes", "glab repo delete me/it", "mkfs.ext4 /dev/sda1", "format D: /q", "diskpart /s x.txt"])
        self.refused(["Remove-Item -Recurse -Force $HOME", "Remove-Item $env:USERPROFILE -Recurse", "rd /s /q C:\\", "Remove-Item C:\\* -Recurse -Force", "Format-Volume -DriveLetter D", "Clear-Disk -Number 1"], tool="PowerShell")

    def test_powershell_in_many_forms(self):
        root = str(self.root)
        self.refused(["Remove-Item . -Recurse -Force", "Remove-Item -Path .\\* -Recurse", "ri * -r -fo", "del * -Recurse", "rm -r -fo .", f"Remove-Item -LiteralPath '{root}' -Recurse -Force", "Remove-Item docs,art,game -Recurse",
                      "Get-ChildItem | Remove-Item -Recurse -Force", "gci -Recurse | ri -Force", "Get-ChildItem -Path . -File -Recurse | ForEach-Object { Remove-Item $_.FullName }", "$p = Get-Location; Remove-Item $p -Recurse -Force", f'$p = "{root}"; Remove-Item -Recurse "$p"',
                      f"[System.IO.Directory]::Delete('{root}', $true)", "Remove-Item (Get-Location) -Recurse", 'powershell -NoProfile -Command "Remove-Item . -Recurse -Force"', "cmd /c rd /s /q .", "& { Remove-Item * -Recurse }"], tool="PowerShell")
        self.passes(["Remove-Item node_modules -Recurse -Force", "Remove-Item .\\docs\\f1.txt", "Remove-Item . -Recurse -WhatIf", "Get-ChildItem -Filter *.tmp | Remove-Item", "Get-ChildItem build | Remove-Item -Recurse",
                     "Write-Output 'Remove-Item . -Recurse'", "Remove-Item docs -Recurse", "Get-Content a | Select-Object -First 3", "Remove-Item -Recurse *.log"], tool="PowerShell")

    def test_code_inside_a_command(self):
        root = self.root.as_posix()
        self.refused(["python -c \"import shutil; shutil.rmtree('.')\"", f"python3 -c \"import shutil; shutil.rmtree('{root}')\"", "python - <<'E'\nimport shutil\nshutil.rmtree('.')\nE", "node -e \"require('fs').rmSync('.', {recursive: true})\"",
                      "python -c \"import shutil, os; shutil.rmtree(os.getcwd())\"", "python -c \"import shutil; from pathlib import Path; shutil.rmtree(Path.cwd())\""])
        self.passes(["python -c \"import shutil; shutil.rmtree('build')\"", "python -c \"print('rmtree')\""])

    def test_ordinary_work_passes(self):
        self.passes(["rm -rf node_modules", "rm -rf build dist", "rm -rf ./build/*", "rm docs/f1.txt", "rm -rf docs", "rm -f docs/*.txt", "git rm -r --cached .", "git rm docs/f1.txt", "find . -name '*.pyc' -delete", "find build -delete", "find . -name node_modules -prune -exec rm -rf {} +",
                     "rm -rf /tmp/some-test", "D=$(mktemp -d); rm -rf \"$D\"", 'rm -rf "$TMPDIR/work"', "rm -rf $NOT_SET_ANYWHERE/q", "echo 'rm -rf .'", "git commit -m 'rm -rf . is now refused'", "grep -rn 'rm -rf' .", "cat > note.md <<'E'\nrm -rf .\nE", "ls -la", "git clean -n -fdx",
                     "npm run format", "npm run clean", "docker run --rm -it x .", "docker rm x", "git worktree remove ../wt", "rm -rf src/__pycache__", "find . -type d -empty -delete", "for f in a b; do rm -f \"$f.tmp\"; done", "rm -rf \"docs/f1.txt\" # .", "terraform fmt .", "rm", "rm -rf", "rm -rf -- node_modules", "'", "rm -rf \"", "$(", "find", "xargs"])

    def test_the_folder_where_the_command_runs_counts(self):
        self.passes(["rm -rf *", "rm -rf ."], cwd=self.root / "docs")
        self.refused(["rm -rf ..", "rm -rf ../*", "cd .. && rm -rf *", "cd - ; cd ..; rm -rf *"], cwd=self.root / "docs")
        outside = self.base / "temp"
        outside.mkdir()
        self.passes(["rm -rf *"], cwd=outside)

    def test_work_that_git_cannot_give_back(self):
        for n in range(25):
            self.put(f"new/n{n}.txt", "x\n")
        self.assertIn("commit", self.judged(["rm -rf new"])["rm -rf new"].lower())
        self.refused(["git clean -fd", "git clean -fdx", "git clean -f -d ."])
        self.git("add", "-A")
        self.git("commit", "-qnm", "kept")
        self.passes(["rm -rf new", "git clean -fd"])
        self.put(".env", "KEY=1\n")
        self.refused(["git clean -fdx"])
        self.passes(["git clean -fdx build"])

    def test_a_patch_and_an_engine_tool(self):
        patch = "*** Begin Patch\n" + "".join(f"*** Delete File: {name}\n" for name in FILES) + "*** End Patch"
        self.assertIn(DEAD, self.asked(patch, tool="apply_patch", client="codex"))
        out = self.hook("PreToolUse", tool_name="mcp__files__delete_directory", tool_input={"path": str(self.root)})
        self.assertIn(DEAD, out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.hook("PreToolUse", tool_name="mcp__files__delete_file", tool_input={"path": "docs/f1.txt"}))

    def test_the_commit_stops_it_for_every_agent(self):
        for name in FILES:
            (self.root / name).unlink()
        self.git("add", "-A")
        code, out = call(["git", "commit", "-qm", "clean"], self.root)
        self.assertNotEqual(code, 0)
        self.assertIn(DEAD, out)
        self.git("reset", "-q", "--hard")
        self.git("mv", "docs", "papers")
        self.git("mv", "art", "pictures")
        self.git("mv", "game", "play")
        code, out = call(["git", "commit", "-qm", "move"], self.root)
        self.assertEqual(code, 0, out)

    def test_it_is_a_setting_that_is_on_and_that_only_the_owner_switches(self):
        facts = json.loads(self.text("Brain/project.json"))
        self.assertIs(facts["guards"]["deletion"], True)
        del facts["guards"]["deletion"]
        self.put("Brain/project.json", json.dumps(facts, indent=2))
        self.assertIn(DEAD, self.asked("rm -rf ."))
        out = self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": str(self.root / "Brain/project.json"), "old_string": '"deletion": true', "new_string": '"deletion": false'})
        self.assertIn("owner", out["hookSpecificOutput"]["permissionDecisionReason"])
        facts["guards"]["deletion"] = False
        self.put("Brain/project.json", json.dumps(facts, indent=2))
        self.assertEqual(self.asked("rm -rf ."), "")
        for name in FILES:
            (self.root / name).unlink()
        self.git("add", "-A")
        code, out = call(["git", "commit", "-qm", "clean"], self.root)
        self.assertEqual(code, 0, out)

    def test_the_setting_is_in_the_hub(self):
        sys.path.insert(0, str(HOME / "brain/tools"))
        import options
        self.assertIs(options.KNOWN["guards.deletion"][2], True)

    def test_a_worktree_can_go_and_the_project_cannot(self):
        self.git("worktree", "add", "-q", str(self.base / "wt"))
        self.passes([f'rm -rf "{(self.base / "wt").as_posix()}"'])
        self.refused([f'rm -rf "{self.root.as_posix()}"'], cwd=self.base / "wt")

    def test_every_form_reaches_the_judge_through_the_hook(self):
        for command in ("if true; then\n\trm -rf .\nfi", "\trm -rf .", "a\n\t\trm -rf ./*", 'cmd /c "DEL /S /Q *"', "cmd /c 'RMDIR /S /Q .'", "FORMAT D: /q"):
            with self.subTest(command):
                self.assertIn(DEAD, self.asked(command))
        for command in ("if ($x) {\n\trm . -r\n}", "\tRD . -Recurse", "REMOVE-ITEM . -Recurse", "[IO.Directory]::DELETE('.', $true)"):
            with self.subTest(command):
                self.assertIn(DEAD, self.asked(command, tool="PowerShell"))
        out = self.hook("PreToolUse", tool_name="mcp__fs__trash_file", tool_input={"path": str(self.root)})
        self.assertIn(DEAD, out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_keeping_one_thing_is_still_deleting_the_rest(self):
        self.refused(["find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +", "find . -not -path './.git/*' -delete", "find . -name '*' -delete", "ls | grep -v README | xargs rm -rf", "git ls-files | grep -v README | xargs rm",
                      "git ls-files | while read f; do rm \"$f\"; done", "git ls-files | while IFS= read -r f; do rm \"$f\"; done", "for f in $(ls); do rm -rf $f; done", "for f in $(git ls-files); do rm -f \"$f\"; done", "rm -rf !(README.md)", "rm -rf [a-z]*"])
        self.refused(["Remove-Item * -Exclude .git -Recurse -Force", "Get-ChildItem -Exclude .git | Remove-Item -Recurse -Force", "Get-ChildItem -Force | Where-Object { $_.Name -ne '.git' } | Remove-Item -Recurse -Force"], tool="PowerShell")

    def test_a_folder_that_is_worked_out_first(self):
        root = str(self.root)
        self.refused(['ROOT="$(git rev-parse --show-toplevel)"; rm -rf "$ROOT"', "export D=.; rm -rf $D", 'rm -rf "$(realpath .)"', 'rm -rf "$(dirname "$PWD")"', "x=$(rm -rf . 2>&1)", 'echo "$(rm -rf .)"', "sudo -u me rm -rf .", "nice -n 5 rm -rf .",
                      "yarn rimraf .", "pnpm dlx rimraf .", "bunx rimraf .", "npm exec rimraf .", "2>/dev/null rm -rf .", "echo 'rm -rf .' | sh", "cat <<E | bash\nrm -rf .\nE", "rsync -a --delete /tmp/empty/ ./"])
        self.refused([f"$root='{root}'; Remove-Item $root -Recurse -Force", "Remove-Item $PWD.Path -Recurse", 'Remove-Item "$($PWD.Path)\\*" -Recurse', "$root = $PWD.Path; Remove-Item $root -Recurse", "$root = Resolve-Path .; Remove-Item $root -Recurse",
                      "Remove-Item (Resolve-Path .) -Recurse", "Remove-Item (Join-Path $PWD '*') -Recurse", "foreach ($d in 'docs','art','game') { Remove-Item $d -Recurse -Force }", "foreach ($d in @('docs', 'art', 'game')) { Remove-Item $d -Recurse }",
                      "'docs','art','game' | Remove-Item -Recurse", "Remove-Item @('docs','art','game') -Recurse", "$items = Get-ChildItem; $items | Remove-Item -Recurse -Force", "Remove-Item (Get-ChildItem) -Recurse -Force", "$null = Remove-Item . -Recurse",
                      "[IO.Directory]::Delete($PWD, $true)", "(Get-Item .).Delete($true)", "Remove-Item `\r\n -Recurse `\r\n -Path .", f"robocopy C:\\empty '{root}' /MIR"], tool="PowerShell")

    def test_code_that_works_out_its_folder(self):
        self.refused(["python - <<'E'\nimport os, shutil\nfor p in os.listdir('.'):\n    shutil.rmtree(p)\nE", "python -c \"import shutil; p='.'; shutil.rmtree(p)\"", "python -c \"import os; os.system('rm -rf .')\"", "python -c \"import subprocess; subprocess.run(['rm','-rf','.'])\"",
                      "python -c \"import shutil; [shutil.rmtree(d) for d in ('docs','art','game')]\""])
        self.passes(["python -c \"import shutil; from pathlib import Path; shutil.rmtree(Path('.')/'dist')\"", "python -c \"import shutil; from pathlib import Path; shutil.rmtree(Path.cwd() / 'dist')\"", "python -c \"import shutil, os; shutil.rmtree(os.getcwd() + '/dist')\"",
                     "python -c \"import shutil; from pathlib import Path; shutil.rmtree(Path('.', 'dist'))\"", "node -e \"require('fs').rmSync(process.cwd()+'/dist', {recursive: true})\"", "python - <<'E'\nfrom pathlib import Path\nPath('t.py').write_text(\"shutil.rmtree('.')\")\nE",
                     "python -c \"import subprocess; subprocess.run(['git','status'])\""])

    def test_temporary_folders_and_parts_of_a_list_pass(self):
        self.passes(['T=$(mktemp -d); cd "$T"; rm -rf *', "T=$(mktemp -d); cd $T; git clone x .; rm -rf .git", 'D=$(mktemp -d)\ncd "$D"\ngit init -q\nrm -rf .git', 'T=$(mktemp -d); rm -rf "$T"/*', "cd $(mktemp -d) && rm -rf *", "ls | xargs -n1 basename | xargs -I{} rm -f dist/{}",
                     "find . -type l -delete", "find . -maxdepth 3 -name '*.log' -not -path './docs/*' -delete", "rsync -a --delete docs/ build/", "rsync -a --delete ./ me@host:/srv/x/", "ls *.tmp | xargs rm", "npm rm left-pad", "f() { rm -f \"$1\"; }", "rm -f $(git ls-files -o)"])
        self.passes(['Get-ChildItem | ForEach-Object { Remove-Item "$($_.FullName)\\dist" -Recurse }', "Get-ChildItem | ForEach-Object { Remove-Item (Join-Path $_ 'node_modules') -Recurse }", "$t = New-TemporaryFile; Remove-Item $t", "$p = Join-Path $PWD 'dist'; Remove-Item $p -Recurse",
                     "Get-ChildItem | Where-Object { $_.Extension -eq '.tmp' } | Remove-Item", "foreach ($d in 'dist','build') { Remove-Item $d -Recurse }"], tool="PowerShell")

    def test_many_new_files_are_judged_fast(self):
        for n in range(600):
            self.put(f"new/n{n}.txt", "x\n")
        import time
        begun = time.time()
        self.refused(["git clean -fd"])
        self.assertLess(time.time() - begun, 10)
        self.passes(["for f in " + " ".join(f"none{n}/*.x" for n in range(200)) + "; do rm -f $f; done", "rm -f " + "{a,b,c,d,e,f,g,h,i,j}" * 6])

    def test_a_project_in_a_folder_of_a_repository(self):
        app = self.root / "mono/app"
        self.git("mv", "docs", "keep")
        app.mkdir(parents=True)
        call([sys.executable, HOME / "install.py", "init", app, "--packs", "coding"], HOME)
        for n in range(30):
            self.put(f"mono/app/fresh/n{n}.txt", "x\n")
        code = "import json,sys; sys.path.insert(0,'Brain/tools'); import delete_guard; from pathlib import Path; [print(bool(delete_guard.refusal(Path.cwd(), {'tool_name':'Bash','cwd':str(Path.cwd()),'tool_input':{'command':c}}))) for c in json.load(sys.stdin)]"
        done, out = call([sys.executable, "-c", code], app, json.dumps(["rm -rf ../../.git", "rm -rf ../../.git/*", "rm -rf fresh", "git clean -fd ..", "rm -rf fresh/n1.txt"]))
        self.assertEqual((done, out.split()), (0, ["True"] * 4 + ["False"]), out)

    def test_a_project_without_git(self):
        plain = self.base / "plain"
        for name in [*FILES, *(f"dist/d{n}.js" for n in range(100))]:
            self.put(name, "x", plain)
        self.put("Brain/project.json", "{}", plain)
        code = f"import json,sys; sys.path.insert(0,{str(self.root / 'Brain/tools')!r}); import delete_guard; from pathlib import Path; [print(bool(delete_guard.refusal(Path.cwd(), {{'tool_name':'Bash','cwd':str(Path.cwd()),'tool_input':{{'command':c}}}}))) for c in json.load(sys.stdin)]"
        done, out = call([sys.executable, "-c", code], plain, json.dumps(["rm -rf docs art game", "rm -rf dist"]))
        self.assertEqual((done, out.split()), (0, ["True", "False"]), out)

    def test_other_projects_outside_the_temporary_folder(self):
        other = self.base / "other"
        for name in FILES:
            self.put(name, "x\n", other)
        self.put("Brain/RULES.md", "x\n", other)
        self.git("init", "-q", root=other)
        self.git("add", "-A", root=other)
        self.git("commit", "-qm", "x", root=other)
        self.git("worktree", "add", "-q", str(self.base / "wt"))
        there, main = other.as_posix(), self.root.as_posix()
        asked = {str(self.root): [f'rm -rf "{there}/.git"', f'cd "{there}" && rm -rf .git', f'rm -rf "{there}/Brain"', f'rm -rf "{there}/docs" "{there}/art" "{there}/game"', f'cd "{there}"; git clean -fdx', f'rm "{there}/docs/f1.txt"'],
                 str(self.base / "wt"): [f'rm -rf "{main}/docs" "{main}/art" "{main}/game"', f'cd "{main}" && git clean -fdx', f'rm -rf "{main}/docs/f1.txt"']}
        code = "import json,sys; sys.path.insert(0,'Brain/tools'); import delete_guard; delete_guard.temporary = lambda path: False; from pathlib import Path; [print(bool(delete_guard.refusal(Path.cwd(), {'tool_name':'Bash','cwd':str(Path.cwd()),'tool_input':{'command':c}}))) for c in json.load(sys.stdin)]"
        for folder, commands in asked.items():
            done, out = call([sys.executable, "-c", code], folder, json.dumps(commands))
            self.assertEqual((done, out.split()), (0, ["True"] * (len(commands) - 1) + ["False"]), out)

    def test_every_way_of_switching_it_off_by_an_agent(self):
        path = str(self.root / "Brain/project.json")
        for old, new in (('deletion": true', 'deletion": false'), ('true,\n    "claims"', 'false,\n    "claims"')):
            out = self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": path, "old_string": old, "new_string": new})
            self.assertIn("owner", out["hookSpecificOutput"]["permissionDecisionReason"], new)
        self.assertIn("owner", self.asked("sed -i 's/\"deletion\": true/\"deletion\": false/' Brain/project.json"))
        out = self.hook("PreToolUse", tool_name="mcp__fs__edit_file", tool_input={"path": path, "edits": [{"oldText": '"deletion": true', "newText": '"deletion": false'}]})
        self.assertIn("owner", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertEqual(self.asked("grep deletion Brain/project.json"), "")
        self.assertEqual(self.asked("echo 'deletion is on, never false' > note.txt; cat Brain/project.json"), "")
        self.assertIsNone(self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": path, "old_string": '"done_when": []', "new_string": '"done_when": ["x"]'}))

    def test_tools_of_servers_name_what_they_delete(self):
        def asked(tool, **data):
            return bool(self.hook("PreToolUse", tool_name=tool, tool_input=data))
        root = str(self.root)
        self.assertFalse(asked("mcp__fs__delete_file", path="docs/f1.txt", project_root=root))
        self.assertFalse(asked("mcp__browser__remove_cookie", path="/"))
        for paths in ({"path": "Brain"}, {"path": ".git"}, {"paths": ["docs", "art", "game"]}):
            self.assertTrue(asked("mcp__fs__delete_directory", **paths), paths)
        for odd in ("text", ["a"], 5, None):
            self.assertIsNone(self.hook("PreToolUse", tool_name="Bash", tool_input=odd))
        self.assertTrue(self.hook("PreToolUse", client="codex", tool_name="Bash", tool_input={"command": ["bash", "-lc", "rm -rf ."]}))

    def test_an_own_worktree_and_a_clone_inside_the_project_may_go(self):
        self.git("worktree", "add", "-q", str(self.base / "wt"))
        lib = self.root / "vendor/lib"
        for name in list(FILES)[:15]:
            self.put(name, "x\n", lib)
        self.git("init", "-q", root=lib)
        wt, main = (self.base / "wt").as_posix(), self.root.as_posix()
        code = "import json,sys; sys.path.insert(0,'Brain/tools'); import delete_guard; delete_guard.temporary = lambda path: False; from pathlib import Path; [print(bool(delete_guard.refusal(Path.cwd(), {'tool_name':'Bash','cwd':str(Path.cwd()),'tool_input':{'command':c}}))) for c in json.load(sys.stdin)]"
        passing = [f'rm -rf "{wt}"', f'rm -rf "{wt}"/*', "rm -rf ../wt && git worktree prune", "rm -rf vendor/lib", "rm -rf vendor/lib/.git"]
        done, out = call([sys.executable, "-c", code], self.root, json.dumps([*passing, f'rm -rf "{main}"']))
        self.assertEqual((done, out.split()), (0, ["False"] * len(passing) + ["True"]), out)
        for n in range(25):
            self.put(f"open/n{n}.txt", "x\n", self.base / "wt")
        done, out = call([sys.executable, "-c", code], self.root, json.dumps([f'rm -rf "{wt}"']))
        self.assertEqual((done, out.split()), (0, ["True"]), out)

    def test_a_condition_narrows_what_goes(self):
        self.passes(["git ls-files | xargs git rm --cached", "git ls-files -ci --exclude-standard | xargs git rm -r --cached", 'for f in *; do if [[ $f == *.log ]]; then rm "$f"; fi; done', 'for f in *; do case $f in *.log) rm "$f";; esac; done', 'ls | while read f; do [[ $f == *.log ]] && rm "$f"; done',
                     'ls | while read f; do if [ ! -s "$f" ]; then rm "$f"; fi; done', "rsync -avn --delete /tmp/new/ ./", 'find "$NOT_SET_ANYWHERE" -mindepth 1 -delete', "find . -xtype l -delete", "rm -i *"])
        self.refused(['for f in *; do [ "$f" != README.md ] && rm -rf "$f"; done', 'for d in docs art game; do [ -d "$d" ] && rm -rf "$d"; done', "git ls-files | xargs git rm", 'files=(*); rm -rf "${files[@]}"'])
        self.passes(["Get-ChildItem -File | Where-Object { $_.Name -notlike '*.py' -and $_.Name -like '*.log' } | Remove-Item", "Get-ChildItem -Recurse -Directory | Where-Object { $_.FullName -notlike '*node_modules*' -and $_.Name -eq 'dist' } | Remove-Item -Recurse",
                     "Get-ChildItem | Select-Object -First 3 | Remove-Item"], tool="PowerShell")
        self.refused(["Get-ChildItem | Select-Object -ExpandProperty FullName | Remove-Item -Recurse", f"[string]$root = '{self.root}'; Remove-Item $root -Recurse", "Get-ChildItem | ForEach-Object { $_.Delete($true) }", "[System.IO.Directory]::Delete((Get-Location).Path, $true)",
                      "@'\nimport shutil\nshutil.rmtree('.')\n'@ | python -", "Remove-Item ${env:USERPROFILE} -Recurse"], tool="PowerShell")

    def test_writing_about_the_setting_is_no_switch(self):
        self.passes(["sed -i 's/\"deletion\": false/\"deletion\": true/' Brain/project.json", "cat > docs/guide.md <<'E'\nThe owner can set `\"deletion\": false` in Brain/project.json.\nE", "git commit -m 'Explain \"deletion\": false in Brain/project.json' && echo ok > log.txt",
                     "git log -S'\"deletion\": false' -- Brain/project.json > out.txt"])
        self.refused(["sed -i '/deletion/s/true/false/' Brain/project.json", "git apply <<'E'\n--- a/Brain/project.json\n+++ b/Brain/project.json\n-    \"deletion\": true,\n+    \"deletion\": false,\nE",
                      "python - <<'E'\nimport json\nd = json.load(open('Brain/project.json'))\nfor k in ('deletion', 'claims'):\n    d['guards'][k] = False\njson.dump(d, open('Brain/project.json', 'w'))\nE", "jq '.guards.deletion |= not' Brain/project.json > t && mv t Brain/project.json",
                      "curl -X POST localhost:1/api/setting -d '{\"name\":\"guards.deletion\",\"value\":false}'"])
        self.refused(["(Get-Content Brain/project.json) -replace '\"deletion\": true','\"deletion\": false' | Set-Content Brain/project.json"], tool="PowerShell")
        out = self.hook("PreToolUse", tool_name="mcp__fs__write_file", tool_input={"path": "docs/a.md", "content": 'Set "deletion": false in project.json'})
        self.assertIsNone(out)
        out = self.hook("PreToolUse", tool_name="Write", tool_input={"file_path": str(self.root / "Brain/tools/../project.json"), "content": '{"guards": {"deletion": false}}'})
        self.assertIn("owner", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_a_project_that_is_opened_through_a_link(self):
        link = self.base / "linked"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.root), str(link))
        else:
            link.symlink_to(self.root, target_is_directory=True)
        there = link.as_posix()
        self.refused(["rm -rf docs art game", "rm -rf d* a* g*", "find docs art game -type f -delete", f'rm -rf "{there}/docs" "{there}/art" "{there}/game"', "rm -rf .", "rm -rf ./*", "rm -rf Brain", "rm -rf .git"], cwd=link)
        self.refused([f'rm -rf "{there}/docs" "{there}/art" "{there}/game"'])
        self.passes(["rm -rf node_modules", "rm docs/f1.txt", "rm -rf docs", f'rm "{there}"'], cwd=link)
        for n in range(25):
            self.put(f"fresh/n{n}.txt", "x\n")
        self.refused(["git clean -fd", "rm -rf fresh"], cwd=link)
