import argparse
import contextlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

from common import ROOT, read_json

HOME = Path.home()
OWN_PRICES = "Brain/own/prices.json"


def price_list():
    found = json.loads((Path(__file__).resolve().parent / "prices.json").read_text(encoding="utf-8"))
    with contextlib.suppress(ValueError):
        found.update({name: rate for name, rate in read_json(ROOT / OWN_PRICES, {}).items() if isinstance(rate, dict)})
    return found


PRICES = price_list()
DAY = 86400
WAIT_LIMIT = 6 * 3600
CACHE_LIFE = 3600
WRITTEN = "new text, written to the cache"
FEW_ERRORS = 3


def sessions_folder(root=ROOT, home=HOME):
    return home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root))


def moment(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def costs(model, usage):
    rate = PRICES.get(re.sub(r"-\d{8}$", "", model))
    if rate is None:
        return None
    if context(usage) > 100_000:
        rate = rate.get("over_100k", rate)
    split = usage.get("cache_creation") or {}
    written = usage.get("cache_creation_input_tokens") or 0
    hour = split.get("ephemeral_1h_input_tokens") or 0
    return {
        "read again from the cache": (usage.get("cache_read_input_tokens") or 0) * rate["read"] / 1e6,
        WRITTEN: ((written - hour) * rate["write_5m"] + hour * rate["write_1h"]) / 1e6,
        "new text, not cached": (usage.get("input_tokens") or 0) * rate["input"] / 1e6,
        "written by the model": (usage.get("output_tokens") or 0) * rate["output"] / 1e6,
    }


def context(usage):
    return sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


def size(content):
    if isinstance(content, str):
        return len(content)
    if not isinstance(content, list):
        return 0
    return sum(len(c.get("text") or "") for c in content if isinstance(c, dict))


def tool_label(name, given):
    if name in ("Bash", "PowerShell"):
        script = re.search(r"Brain[/\\]tools[/\\]brain\.py\"?\s+([\w-]+)", str(given.get("command", "")))
        return f"{name}: brain.py {script[1]}" if script else name
    if name in ("Agent", "Task"):
        return f"Agent: {given.get('subagent_type') or 'general-purpose'}"
    if name == "Skill":
        return f"Skill: {given.get('skill')}"
    return name


def read_entries(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as lines:
            for line in lines:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict):
                    yield entry
    except OSError:
        return


class Part:
    def __init__(self):
        self.cost = 0.0
        self.requests = 0
        self.output = 0
        self.context = 0
        self.peak = 0
        self.runs = set()
        self.compactions = 0
        self.first = []


class Tool:
    def __init__(self):
        self.calls = 0
        self.seconds = 0.0
        self.longest = 0.0
        self.chars = 0
        self.errors = 0


class Report:
    def __init__(self):
        self.roles = defaultdict(Part)
        self.sessions = defaultdict(Part)
        self.models = defaultdict(Part)
        self.tools = defaultdict(Tool)
        self.reads = defaultdict(Counter)
        self.first = None
        self.kinds = Counter()
        self.writes = Counter()
        self.titles = {}
        self.unpriced = set()

    @property
    def total(self):
        return sum(p.cost for p in self.roles.values())


def write_reason(last, at, compacted, whole):
    if compacted:
        return "after a compaction"
    if last is None:
        return "start of a run" if whole else "first request in this period of an older run"
    return "after a pause of more than an hour" if at - last > CACHE_LIFE else "added during the work"


def add_file(report, path, session, role, start, end):
    usages, calls, seen, reasons = {}, {}, set(), {}
    last, compacted = None, False
    run, whole = path.stem, True
    for entry in read_entries(path):
        if entry.get("type") == "custom-title" and role == "main session":
            report.titles[session] = str(entry.get("customTitle"))
        at = moment(entry.get("timestamp"))
        if at is None or not start <= at < end:
            whole = whole and (at is None or at >= start)
            continue
        report.first = min(report.first or at, at)
        kind = entry.get("type")
        if entry.get("subtype") == "compact_boundary":
            report.sessions[session].compactions += 1
            report.roles[role].compactions += 1
            compacted = True
        message = entry.get("message")
        if not isinstance(message, dict):
            continue
        blocks = message.get("content") if isinstance(message.get("content"), list) else []
        if kind == "assistant":
            if message.get("usage"):
                if message.get("id") not in usages:
                    reasons[message.get("id")] = write_reason(last, at, compacted, whole)
                    compacted = False
                last = at
                usages[message.get("id")] = (message.get("model") or "", message["usage"])
            for block in blocks:
                if block.get("type") == "tool_use" and block.get("id") not in seen:
                    seen.add(block["id"])
                    given = block.get("input") if isinstance(block.get("input"), dict) else {}
                    calls[block["id"]] = (tool_label(block["name"], given), at)
                    if block["name"] == "Read" and given.get("file_path"):
                        report.reads[given["file_path"].replace("\\", "/")][run] += 1
        elif kind == "user":
            for block in blocks:
                if block.get("type") != "tool_result" or block.get("tool_use_id") not in calls:
                    continue
                label, began = calls.pop(block["tool_use_id"])
                tool = report.tools[label]
                took = min(max(at - began, 0), WAIT_LIMIT)
                tool.calls += 1
                tool.seconds += took
                tool.longest = max(tool.longest, took)
                tool.chars += size(block.get("content"))
                tool.errors += bool(block.get("is_error"))
    if usages and whole:
        report.roles[role].first.append(context(next(iter(usages.values()))[1]))
    for name, (model, usage) in usages.items():
        kinds = costs(model, usage)
        if kinds is None:
            if context(usage):
                report.unpriced.add(model)
            kinds = {}
        report.kinds.update(kinds)
        report.writes[reasons[name]] += kinds.get(WRITTEN, 0)
        spent = sum(kinds.values())
        for part in (report.roles[role], report.sessions[session], report.models[model]):
            part.cost += spent
            part.requests += 1
            part.output += usage.get("output_tokens") or 0
            part.context += context(usage)
            part.peak = max(part.peak, context(usage))
            part.runs.add(run)


def agent_type(path):
    try:
        return json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8")).get("agentType") or "unknown"
    except (OSError, ValueError, AttributeError):
        return "unknown"


def collect(folder, start, end):
    report = Report()
    for path in sorted(folder.glob("*.jsonl")):
        if path.stat().st_mtime >= start:
            add_file(report, path, path.stem, "main session", start, end)
    for path in sorted(folder.glob("*/subagents/**/*.jsonl")):
        if path.stat().st_mtime >= start:
            add_file(report, path, path.relative_to(folder).parts[0], f"agent {agent_type(path)}", start, end)
    return report


def compare_note(old, start):
    if old.first is None:
        return "There are no records of the window before it: there is nothing to compare with."
    if old.first - start > DAY:
        day = datetime.fromtimestamp(old.first).date().isoformat()
        return f"The window before it is not complete: its records start on {day}. Its numbers show no trend."
    return None


def span(seconds):
    return f"{seconds / 3600:.1f} h" if seconds >= 3600 else f"{seconds / 60:.1f} min" if seconds >= 60 else f"{seconds:.0f} s"


def share(value, total):
    return f"{100 * value / total:.0f}%" if total else "-"


def table(title, head, rows):
    return ["", f"## {title}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(c).replace("|", "/") for c in row) + " |" for row in rows)]


def part_row(name, part, total, before=None):
    row = [name, f"{part.cost:.2f}", share(part.cost, total), len(part.runs), part.requests,
           f"{part.context / max(part.requests, 1) / 1000:.0f}K", f"{part.peak / 1000:.0f}K", part.compactions]
    if before is not None:
        row.append(f"{before.cost / len(before.runs):.2f} -> {part.cost / len(part.runs):.2f}" if before.runs and part.runs else "-")
    return row


def by_cost(parts):
    return sorted(parts.items(), key=lambda item: -item[1].cost)


def render(now, old, days, top, note):
    total, before = now.total, old.total
    out = [f"# Process report: last {days} days", "",
           f"Cost {total:.2f} USD at list prices (a measure to compare, not a bill). Window before it: {before:.2f} USD."]
    if note:
        out.append(note)
    if now.unpriced:
        out.append(f"No price for: {', '.join(sorted(now.unpriced))}. Add it to {OWN_PRICES}, in the form of Brain/tools/prices.json; until then it counts as 0.")
    head = ["", "Cost", "Share", "Runs", "Requests", "Mean context", "Peak", "Compactions"]
    out += table("By kind of token", ["Kind", "Cost", "Share"],
                 [[k, f"{v:.2f}", share(v, total)] for k, v in now.kinds.most_common()])
    out += table("Why text was written to the cache", ["Moment", "Cost", "Share"],
                 [[k, f"{v:.2f}", share(v, total)] for k, v in now.writes.most_common()])
    out += table("By role", ["Role", *head[1:], "Cost per run, before -> now", "Context at the first request"],
                 [part_row(k, p, total, old.roles.get(k, Part())) + [f"{median(p.first) / 1000:.0f}K" if p.first else "-"]
                  for k, p in by_cost(now.roles)])
    out += table("By model", ["Model", *head[1:-1]], [part_row(k, p, total)[:-1] for k, p in by_cost(now.models) if p.cost])
    out += table("Most expensive sessions, with their agents", ["Session", *head[1:]],
                 [part_row(f"{now.titles.get(k, '')[:60]} ({k[:8]})", p, total) for k, p in by_cost(now.sessions)[:top]])
    slow = sorted(now.tools.items(), key=lambda item: -item[1].seconds)[:top]
    columns = ["Tool", "Calls", "Total", "Mean", "Longest", "Errors", "Result text"]

    def tool_row(name, tool):
        return [name, tool.calls, span(tool.seconds), span(tool.seconds / tool.calls), span(tool.longest),
                f"{tool.errors} ({share(tool.errors, tool.calls)})", f"{tool.chars / 1000:.0f}K chars"]

    out += table("Tools by time", columns, [tool_row(*item) for item in slow])
    out += ["", "Time runs from the call to its result: it includes waiting for a queue, a permission or the owner, and calls that ran at the same time.",
            "A command that starts brain.py counts for that script, with everything else in the same command. Errors that a tool returns as normal text are not counted."]
    large = sorted(now.tools.items(), key=lambda item: -item[1].chars)[:top]
    out += table("Tools by text sent back to the model", columns, [tool_row(*item) for item in large])
    failed = sorted((i for i in now.tools.items() if i[1].errors >= FEW_ERRORS), key=lambda item: -item[1].errors)[:top]
    out += table("Tools by errors", columns, [tool_row(*item) for item in failed])
    reads = sorted(now.reads.items(), key=lambda item: -sum(item[1].values()))[:top]
    out += table("Files read most, by the Read tool only", ["File", "Reads", "By how many runs"], [[k, sum(c.values()), len(c)] for k, c in reads])
    return "\n".join(out) + "\n"


def build(folder, end, days, top):
    middle, start = end - days * DAY, end - 2 * days * DAY
    old = collect(folder, start, middle)
    return render(collect(folder, middle, end), old, f"{days:g}", top, compare_note(old, start))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="brain.py report")
    parser.add_argument("--days", type=float, default=14)
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--folder", type=Path, default=sessions_folder())
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        print(f"no session records in {args.folder}")
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(build(args.folder, time.time(), args.days, args.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
