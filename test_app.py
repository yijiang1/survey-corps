from datetime import datetime
from pathlib import Path
from app import SCOUT, channel, lib_enrich, clean_scores, clean_settings, clean_suggestion, parse_arxiv, parse_youtube_page
now = datetime(2026, 10, 17, 9, 0)
assert clean_suggestion('x {"labels": ["A", " B ", "", "C", "D"], "due": "2026-10-20T17:00"} y', now) == {"labels": ["A", "B", "C"], "due": "2026-10-20T17:00", "title": "", "actions": []}
assert clean_suggestion('{"title": " Review draft ", "actions": ["only one"]}', now) == {"labels": [], "due": "", "title": "Review draft", "actions": []}  # 1 action = no split
assert clean_suggestion('{"actions": ["Send slides", "", "Book room"]}', now)["actions"] == ["Send slides", "Book room"]
assert clean_suggestion('{"labels": [], "due": "2026-10-01T17:00"}', now)["due"] == ""  # past
assert clean_suggestion('{"due": "next friday"}', now)["due"] == ""                      # malformed
assert clean_suggestion("no json", now) == {"labels": [], "due": "", "title": "", "actions": []}
assert clean_scores('ok [{"i": 0, "score": 12, "why": "x"}, {"i": "1", "score": 3}, {"score": 5}, {"i": 2, "score": "?"}]') == {0: (10.0, "x", []), 1: (3.0, "", [])}
assert clean_scores('[{"i": 0, "score": 7, "why": "a", "labels": ["ptychography", "Made Up", "AI"]}]', ["Ptychography", "AI"]) == {0: (7.0, "a", ["AI", "Ptychography"])}
assert clean_scores(None) == {} and clean_scores("[oops") == {}
assert clean_scores('[{"i": 0, "score": 7, "why": "a"}, {"i": 1, "score": 4, "wh') == {0: (7.0, "a", [])}  # truncated reply
a = parse_arxiv(b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2610.01234v2</id>
<title>A  new\n ptychography</title><published>2026-10-15T00:00:00Z</published><summary> abc </summary>
<author><name>A</name></author><author><name>B</name></author><author><name>C</name></author><author><name>D</name></author></entry></feed>''')
assert a == [{"id": "arxiv:2610.01234", "src": "arXiv", "title": "A new ptychography", "url": "https://arxiv.org/abs/2610.01234",
              "date": "2026-10-15", "by": "A, B, C et al.", "text": "abc"}], a

# Argo down -> task marked for retry; Argo back -> retry fills it in and clears the mark
import tempfile
import app
app.DB = Path(tempfile.mkdtemp()) / "todos.json"
app.config = lambda: {"argo_user": "x", "argo_url": "http://127.0.0.1:9/"}  # nothing listens here: connection refused
t = {**app.blank(), "title": "review draft by fri", "body": "review draft by fri", "sender": "", "date": "", "eml": False}
app.save([t])
app.enrich(t)
assert app.load()[0]["retry"] == "enrich" and app.argo_ok is False and not +app.busy  # busy count released on failure
def back(prompt, max_tokens, **kw):
    app.argo_ok = True
    return '{"title": "Review draft", "labels": ["Review"], "due": ""}'
app.argo = back
app.retry_argo()
x = app.load()[0]
assert "retry" not in x and x["title"] == "Review draft" and x["labels"] == ["Review"] and x["body"] == "", x
c = clean_settings({"scout_profile": "  ", "scout_keywords": [" a  b ", "", 3], "scout_hours": "99"})
assert c == {"scout_keywords": ["a b", "3"], "scout_arxiv_keywords": [], "scout_youtube": [], "scout_profile": SCOUT["scout_profile"],
             "scout_hours": 48}, c
assert clean_settings({"scout_hours": "x"})["scout_hours"] == 3
assert channel("UCMLtBahI5DMrt0NPvDSoIRQ   MLST  ") == "UCMLtBahI5DMrt0NPvDSoIRQ MLST"  # ids are kept without a lookup
import json
from datetime import timedelta
lock = {"lockupViewModel": {"contentType": "LOCKUP_CONTENT_TYPE_VIDEO", "contentId": "abc", "metadata": {"lockupMetadataViewModel": {
    "title": {"content": "Agents  rule"}, "metadata": {"contentMetadataViewModel": {"metadataRows": [{"metadataParts": [
        {"text": {"content": "1K"}, "accessibilityLabel": "1 thousand views"}, {"text": {"content": "2w ago"}, "accessibilityLabel": "2 weeks ago"}]}]}}}}}}
page = '<meta property="og:title" content="Chan &amp; Co"><script>var ytInitialData = ' + json.dumps({"a": [lock, {"x": 1}]}) + ';</script>'
v = parse_youtube_page(page)
assert [(x["id"], x["title"], x["by"]) for x in v] == [("yt:abc", "Agents rule", "Chan & Co")], v
assert v[0]["date"] == (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")

# Library: Argo's suggestion is validated, groups/labels edits cascade to items, folders are split into projects
assert app.clean_lib_suggestion('x {"summary": " A  tool ", "group": "x", "labels": ["Py", "", "' + "x" * 30 + '"]}') == {
    "summary": "A tool", "labels": ["Py"]}
assert app.clean_lib_suggestion("nope") == {"summary": "", "labels": []}
x = {"folder": False, "path": "/a/b.PDF", "peek": "Abstract. We show"}
assert app.auto_type(x) == "Papers" and app.auto_type({**x, "peek": "Invoice"}) == "Docs" and app.auto_type({**x, "path": "/a/c.h5"}) == "Data"
assert app.auto_type({**x, "folder": True}) == "Folders" and app.auto_type({**x, "src": "YouTube"}) == "Videos"
lib = {"groups": ["A", "B"], "labels": {"X": 40}, "items": [{"group": "A", "labels": ["X", "Y"]}, {"group": "B", "labels": ["Y"]}]}
app.lib_meta(lib, {"op": "rename_group", "name": "A", "to": "B"})  # merge
assert lib["groups"] == ["B"] and [x["group"] for x in lib["items"]] == ["B", "B"]
app.lib_meta(lib, {"op": "rename_label", "name": "X", "to": "Y"})
assert lib["labels"] == {"Y": 40} and [x["labels"] for x in lib["items"]] == [["Y"], ["Y"]]
app.lib_meta(lib, {"op": "delete_group", "name": "B"}); app.lib_meta(lib, {"op": "delete_label", "name": "Y"})
assert lib["groups"] == [] and lib["items"] == [{"group": "", "labels": []}, {"group": "", "labels": []}] and lib["labels"] == {}
root = Path(tempfile.mkdtemp())
app.LIB = root / "library.json"
(root / "proj1").mkdir(); (root / "proj1" / "README.md").write_text("# Ptycho recon"); (root / "proj2").mkdir(); (root / ".hidden").mkdir()
app.lib_enrich = lambda i: None
new, skipped = app.lib_add([str(root), str(root / "nope"), ""], split=True)
assert sorted(x["name"] for x in new) == ["proj1", "proj2"] and skipped == [f"{root / 'nope'}: not found"], (new, skipped)
assert "README.md" in new[0]["peek"] and "# Ptycho recon" in new[0]["peek"]
assert app.lib_add([str(root / "proj1")])[1] == ["proj1: already in the Library"]
# Settings: saved to config.json, blank text = default, blank token keeps the old one, token never read back
import tempfile
app.CONFIG = Path(tempfile.mkdtemp()) / "config.json"
app.config = lambda: __import__("json").loads(app.CONFIG.read_text()) if app.CONFIG.exists() else {}  # undo earlier patch
app.set_settings({"argo_user": " bob ", "retry_minutes": "30", "github_token": "tok", "bogus": 1, "argo_model": app.MODEL})
c = app.get_settings()
assert (c["argo_user"], c["retry_minutes"], c["github_token"], c["github_token_set"]) == ("bob", 30, "", True), c
assert "argo_model" not in app.config() and "bogus" not in app.config()  # default values aren't stored
app.set_settings({"github_token": "", "retry_minutes": 9999, "argo_user": ""})
assert app.config() == {"retry_minutes": 1440, "github_token": "tok"}, app.config()
app.set_settings({"clear_github_token": True})
assert "github_token" not in app.config()
print("ok")
# Pets: routines parse and fire once a day; /api/pets sums it up
app.set_settings({"routines": "fri 17 task: what did I finish?\nweekdays 9 scout: top 3\nsun 25 task: bad hour\nnonsense"})
assert [(r["days"], r["hour"], r["pet"]) for r in app.routines()] == [("fri", 17, "task"), ("weekdays", 9, "scout")]
app.RAN = Path(tempfile.mkdtemp()) / "ran.json"
fri5 = datetime(2026, 10, 23, 17, 30)
assert [r["pet"] for r in app.due_routines(fri5)] == ["task", "scout"] and app.due_routines(fri5) == []  # once a day
assert app.due_routines(datetime(2026, 10, 24, 18)) == []                                              # saturday: neither
app.FEED = Path(tempfile.mkdtemp()) / "feed.json"
app.save([{**app.blank(), "title": "x", "due": "2020-01-01T00:00"}])
s = app.pets()
assert s["overdue"] == 1 and s["routines"][0] == {"line": "fri 17 task: what did I finish?", "pet": "task"}
app.say("scout", "Scout", "2 new picks")
assert app.pets()["bubbles"][-1]["text"] == "2 new picks" and app.pets(after=app.bubbles[-1]["id"])["bubbles"] == []
seen = []
app.argo = lambda prompt, n, **kw: seen.append(prompt) or "Friday."
assert app.ask_task({**app.blank(), "title": "Beamtime", "body": "Slot is Friday", "sender": "Bob", "date": "", "eml": True}, "when?") == "Friday."
assert "Question: when?" in seen[-1] and "Slot is Friday" in seen[-1] and "email" in seen[-1]
app.ask_task({**app.blank(), "title": "Fix the GUI", "note": "use Qt", "sender": "", "date": "", "body": "", "eml": False}, "how?")  # a plain task: its notes count
assert "Task: Fix the GUI" in seen[-1] and "My notes: use Qt" in seen[-1]
doc = Path(tempfile.mkdtemp()) / "plan.md"
doc.write_text("intro\n" + "x" * 5000 + "\nThe budget is $40k.")
app.ask_lib(app.lib_item(doc), "budget?")  # reads past the 3000-char peek
assert "$40k" in seen[-1] and "Name: plan.md" in seen[-1]
print("ok")

# shared labels: renaming cascades; agentic search runs tools then resolves refs, never leaking hidden paths
lib = {"groups": [], "labels": {}, "items": [{"labels": ["Ptycho", "B"]}, {"labels": ["B"]}]}
app.relabel(lib["items"], "Ptycho", "Ptychography")
assert [x["labels"] for x in lib["items"]] == [["B", "Ptychography"], ["B"]]
assert app.readable(app.HOME / ".ssh") is None and app.readable(app.HOME / "Library") is None and app.readable(app.HOME) is None
t = {**app.blank(), "title": "Beamtime proposal", "body": "draft due", "sender": "Bob", "date": "", "eml": True, "labels": ["Beamtime"]}
app.save([t])
turns = iter(['{"search": "beamtime proposal"}', '{"read": "task:%s"}' % t["id"],
              '{"answer": "Bob sent it.", "refs": ["task:%s", "/nope", "%s"]}' % (t["id"], app.HOME / ".ssh")])
seen = []
app.argo = lambda prompt, n, **kw: seen.append(prompt) or next(turns)
r = app.lib_ask("where is the beamtime proposal?")
assert r["answer"] == "Bob sent it." and [x["ref"] for x in r["refs"]] == ["task:" + t["id"]], r
assert r["steps"][0] == "Searched “beamtime proposal”" and "draft due" in seen[2] and "Beamtime proposal" in seen[1]
app.argo = lambda prompt, n, **kw: None
assert app.lib_ask("x?") is None
# a reply repeating its action (seen from Argo) is still that action, not shown as the answer
turns = iter(['<invoke name="json">\n```json\n{"spotlight": "zzqq"}\n```\nOops.\n{"spotlight": "zzqq"}', '{"answer": "none", "refs": []}'])
app.argo = lambda prompt, n, **kw: next(turns)
assert app.lib_ask("ptycho papers?") == {"answer": "none", "refs": [], "steps": ["Spotlight “zzqq”"]}
assert app.first_json('x {bad} {"a": 1} {"b": 2}') == {"a": 1} and app.first_json("no json [1]") is None
print("ok")

# links in the Library: read by Scout's link reader, deduped by address; a bad link is skipped with why
app.LIB = Path(tempfile.mkdtemp()) / "library.json"
app.link_item = lambda url: {"id": "yt:abc", "src": "YouTube", "title": "Ptycho talk", "url": url, "by": "Ch", "date": "2026-10-19", "text": ""}
app.argo = lambda prompt, n, **kw: None
new, skipped = app.lib_add(["https://www.youtube.com/watch?v=abc", "www.youtube.com/watch?v=abc"])
assert [(x["name"], x["src"], x["path"], x["peek"]) for x in new] == [("Ptycho talk", "YouTube", "https://www.youtube.com/watch?v=abc", "Ch\n2026-10-19")], new
assert skipped == ["Ptycho talk: already in the Library"], skipped
def boom(url): raise OSError("offline")
app.link_item = boom
assert app.lib_add(["https://example.com"])[1] == ["https://example.com: couldn't read that link (offline)"]
# old groups -> automatic types; the user's own group survives
import json
app.LIB.write_text(json.dumps({"groups": ["Projects", "Papers", "Mine"], "labels": {}, "items": [
    {"group": "Projects", "folder": True, "path": "/p", "peek": "", "labels": []},
    {"group": "Mine", "folder": False, "path": "/a.py", "peek": "", "labels": []},
    {"group": "", "folder": False, "path": "/b.key", "peek": "", "labels": []}]}))
m = app.load_lib()
assert m["groups"] == app.TYPES + ["Mine"] and [x["group"] for x in m["items"]] == ["Folders", "Mine", "Slides"] and m["v"] == 2, m
print("ok")

# one-time Scout relabel: only unlabeled 5+ items, never over the user's labels, retried until Argo answers
app.FEED = Path(tempfile.mkdtemp()) / "feed.json"
it = lambda i, score, labels: {"id": i, "src": "arXiv", "title": i, "by": "", "text": "", "score": score, "why": "w", "labels": labels}
app.save_feed({"last": "", "errors": [], "seen": [], "items": [it("a", 8, []), it("b", 3, []), it("c", 7, ["Mine"])]})
app.argo = lambda prompt, n, **kw: None
app.relabel_scout()
assert "relabeled" not in app.load_feed()  # Argo down: try again next launch
seen = []
app.argo = lambda prompt, n, **kw: seen.append(prompt) or '[{"i": 0, "score": 2, "labels": ["mine", "Made Up"]}]'
app.relabel_scout()
f = app.load_feed()
assert [(x["labels"], x["score"], x["why"]) for x in f["items"]] == [(["Mine"], 8, "w"), ([], 3, "w"), (["Mine"], 7, "w")], f
assert f["relabeled"] and len(seen) == 1 and "0. [arXiv] a" in seen[0] and "\n1. " not in seen[0]  # only "a" asked
app.relabel_scout()
assert len(seen) == 1  # done once
print("ok")

# 📚 on a Scout card: into the Library with its labels, once
app.LIB = Path(tempfile.mkdtemp()) / "library.json"
app.lib_enrich = lambda i: None
x = {"id": "arxiv:1", "src": "arXiv", "title": "P", "url": "https://arxiv.org/abs/1", "by": "A", "date": "2026-01-01", "text": "abs", "labels": ["Mine"]}
assert app.feed_to_lib(x) and not app.feed_to_lib(x)
[y] = app.load_lib()["items"]
assert (y["path"], y["name"], y["labels"], y["group"]) == (x["url"], "P", ["Mine"], "Papers"), y
print("ok")

# Related: Argo links an item to candidates it picks; keeps links you made, never re-adds one you removed
assert app.clean_related('[{"i": 1, "why": " uses  its data "}, {"i": 1}, {"i": 9}, {"i": "x"}, {"i": 0}]', 3) == [(1, "uses its data"), (0, "")]
assert app.clean_related(None, 3) == [] and len(app.clean_related(",".join('{"i": %d}' % i for i in range(9)), 9)) == 4
t = {**app.blank(), "title": "Ptychography beamtime email", "body": "data for the ptychography paper", "sender": "Bob", "date": "", "eml": True}
app.save([t])
lib = app.load_lib()
z = {**lib["items"][0], "id": "zzz", "name": "Ptycho analysis", "path": "/x", "peek": "ptychography code", "labels": []}
lib["items"].append(z)
app.save_lib(lib)
cfg, app.config = app.config, lambda: {"argo_user": "x", "argo_url": "http://127.0.0.1:9/"}
seen = []
app.argo = lambda prompt, n, **kw: seen.append(prompt) or "None of the candidates fit: []"
app.lib_relate("zzz")
assert app.load_lib()["items"][1]["related"] == [] and "Ptychography beamtime email" in seen[0] and "Ptycho analysis" in seen[0]
app.argo = lambda prompt, n, **kw: None  # Argo down: no "related" key, so retry_argo() tries it again
lib = app.load_lib(); del lib["items"][1]["related"]; app.save_lib(lib)
app.lib_relate("zzz")
assert "related" not in app.load_lib()["items"][1]
refs = lambda: [(r["ref"], r["by"]) for r in app.load_lib()["items"][1]["related"]]
pick = lambda: next(i for i, l in enumerate(seen[-1].split("Candidates:\n")[1].splitlines()) if "beamtime email" in l)
app.argo = lambda prompt, n, **kw: seen.append(prompt) or '[{"i": %d, "why": "its data"}]' % pick()
app.lib_relate("zzz")
assert refs() == [("task:" + t["id"], "argo")], refs()
lib = app.load_lib()
lib["items"][1]["related"] = [{"ref": "lib:" + y["id"], "why": "", "by": "me"}]  # yours stays
lib["items"][1]["unlinked"] = ["task:" + t["id"]]                                  # removed: not added back
app.save_lib(lib)
app.lib_relate("zzz")
assert refs() == [("lib:" + y["id"], "me")], refs()
app.config = cfg
print("ok")

# coding agents: Claude Code hook events -> states; dead pids dropped; Codex threads from the Codex app's thread list
import os, time as _t
said = []
app.say = lambda pet, title, text: said.append((title, text))
app.cc.clear()
app.CLAUDE = Path(tempfile.mkdtemp())  # no real transcripts
ev = lambda name, sid="s1", **kw: app.agent_event({"session_id": sid, "cwd": "/x/proj", "hook_event_name": name, **kw}, "cc", os.getpid())
ev("SessionStart"); ev("UserPromptSubmit")
app.agent_event({"session_id": "dead", "cwd": "/x/gone", "hook_event_name": "UserPromptSubmit"}, "cc", 999999)
app.CODEX = Path(tempfile.mkdtemp())
import sqlite3
db = sqlite3.connect(app.CODEX / "state_5.sqlite")
db.execute("create table threads (id, name, title, cwd, rollout_path, updated_at_ms, recency_at_ms, thread_source, archived)")
ms = int(_t.time() * 1000)
db.executemany("insert into threads values (?,?,?,?,?,?,?,?,?)", [
    ("t1", "", "Plan the house", "/y/cdx", "/nope.jsonl", ms, ms - 5, "user", 0),
    ("t2", "", "Guardian review", "/y/cdx", "", ms, ms, "guardian_review", 0),       # Codex's own subthread
    ("t3", "", "Old idea", "/y/cdx", "", ms, ms, "user", 1),                           # archived
    ("t4", "", "Last week", "/y/cdx", "", ms - 86400_000 * 7, 0, "user", 0)])          # outside the window
db.commit(); db.close()
assert app.agents() == [{"tool": "Claude Code", "where": "proj", "state": "working", "mins": 0, "open": app.app_of(os.getpid()), "host": "", "dir": "/x/proj"},
                        {"tool": "Codex", "where": "Plan the house", "state": "working", "mins": 0, "open": "codex://threads/t1", "host": "", "dir": "/y/cdx"}], app.agents()
assert app.app_of(os.getpid()).startswith("file:///") and app.app_of(os.getpid()).endswith(".app") and app.app_of(1) == ""
ev("Notification", notification_type="idle_prompt", message="Claude is waiting for your input")
ev("Notification", message="Claude needs your permission to use Bash")
ev("Stop")
_t.sleep(0.2)  # bubbles are said from a thread
assert app.cc["s1"]["state"] == "idle" and said == [("Claude Code", "Needs you in proj: Claude needs your permission to use Bash"),
                                                    ("Claude Code", "Finished in proj")], said
app.agent_event({"type": "agent-turn-complete", "thread-id": "t1", "cwd": "/y/cdx", "last-assistant-message": "Done."}, "codex"); _t.sleep(0.2)
assert said[-1] == ("Codex", "Finished in cdx: Done.")
n = len(said)
app.agent_event({"type": "agent-turn-complete", "thread-id": "t2", "cwd": "/y/cdx", "last-assistant-message": "ok"}, "codex")
app.agent_event({"type": "agent-turn-complete", "thread-id": "tx", "cwd": "/y/cdx", "last-assistant-message": '{"title":"x"}'}, "codex")
app.agent_event({"type": "agent-turn-complete", "thread-id": "t1", "cwd": "/y/cdx", "last-assistant-message": "Built."}, "codex")
_t.sleep(0.2)
assert said[n:] == [("Codex", "Finished in cdx: Built.")], said[n:]  # t2 (Codex's Guardian review) and tx (its unlisted title turn): silent
ev("SessionEnd")
assert "s1" not in app.cc and [a["tool"] for a in app.agents()] == ["Codex"]
assert app.agents(now=_t.time() + 120)[0]["state"] == "idle" and app.agents(now=_t.time() + 13 * 3600) == []
print("ok")

iso = lambda secs_ago: datetime.utcfromtimestamp(_t.time() - secs_ago).isoformat() + "Z"
# remote Claude Code (hooks on an SSH host, through the tunnel): no pid check, opens VS Code on that host
said.clear()
app.agent_event({"session_id": "r", "cwd": "/home/me/My Proj", "hook_event_name": "UserPromptSubmit"}, "cc", 4242, "me@gpu1.lab.gov")
app.agent_event({"session_id": "r", "cwd": "/home/me/My Proj", "hook_event_name": "Stop", "transcript_path": "/home/me/x.jsonl"}, "cc", 4242, "me@gpu1.lab.gov")
_t.sleep(0.2)
r = next(a for a in app.agents() if a["tool"] == "Claude Code @gpu1")
assert (r["where"], r["state"], r["open"]) == ("My Proj", "idle", "vscode://vscode-remote/ssh-remote+me@gpu1.lab.gov/home/me/My%20Proj"), r
assert said == [("Claude Code @gpu1", "Finished in My Proj")] and "cache" not in r, said
assert not any(a["tool"].startswith("Claude Code @") for a in app.agents(now=_t.time() + 13 * 3600))  # quiet too long: gone
app.agent_event({"session_id": "r2", "cwd": "/h/TomoX", "hook_event_name": "UserPromptSubmit"}, "cc", 1, "me@gpu1.lab.gov")
assert not any(a["tool"].startswith("Claude Code @") for a in app.agents(now=_t.time() + 13 * 3600))  # window closed mid-turn: gone too
app.cc.clear()
# ...and from remote_scan(): transcripts read over SSH; hosts sharing a home list each session once
rt = Path(tempfile.mkdtemp()) / "rt.jsonl"
rt.write_text(json.dumps({"type": "user", "cwd": "/h/TomoX", "entrypoint": "claude-vscode", "timestamp": iso(30)}) + "\n"
              + json.dumps({"type": "user", "cwd": "/h/talks", "timestamp": iso(30)}) + "\n"
              + json.dumps({"type": "ai-title", "aiTitle": "Radiation damage"}) + "\n")
info = app.transcript_info(rt)
assert (info["cwd"], info["title"]) == ("/h/TomoX", "Radiation damage"), info  # where it started; Claude's title
app.remote = {"me@a.x": [{"id": "rt", "mtime": _t.time(), **info}], "me@b.x": [{"id": "rt", "mtime": _t.time(), **info}]}
assert [(a["tool"], a["where"], a["state"], a["open"]) for a in app.agents() if "@" in a["tool"]] == [
    ("Claude Code @a", "Radiation damage", "working", "vscode://vscode-remote/ssh-remote+me@a.x/h/TomoX")]
app.remote["me@b.x"] = [{"id": "rt", "mtime": _t.time(), **info, "here": True}]  # b runs it: b wins over the first host
assert [a["tool"] for a in app.agents() if "@" in a["tool"]] == ["Claude Code @b"]
app.remote["me@b.x"] = [{"id": "rt", "mtime": _t.time(), **info}]
said.clear(); app.agent_event({"session_id": "rt", "cwd": "/h/talks", "hook_event_name": "Stop"}, "cc", 1, "me@a.x"); _t.sleep(0.2)
assert said == [("Claude Code @a", "Finished in Radiation damage (talks)")], said  # the bubble names the session too
assert [(a["where"], a["host"], a["dir"], a["open"]) for a in app.agents() if "@" in a["tool"]] == [
    ("Radiation damage", "a", "/h/TomoX", "vscode://vscode-remote/ssh-remote+me@a.x/h/TomoX")]  # hooked: title from the log
# a permission prompt answered (or auto mode switched on) fires no hook: the log moving on means it works again
app.agent_event({"session_id": "rt", "hook_event_name": "Notification", "message": "Claude needs your permission"}, "cc", 1, "me@a.x")
_t.sleep(0.2); assert [a["state"] for a in app.agents() if "@" in a["tool"]] == ["waiting"]  # log older than the prompt
app.remote["me@a.x"][0]["last"] = _t.time() + 30
assert [a["state"] for a in app.agents() if "@" in a["tool"]] == ["working"]
app.remote = {}; app.cc.clear()
print("ok")

# prompt cache: last API call + the TTL it wrote (1 h or 5 min); shown on idle sessions only
tr = Path(tempfile.mkdtemp()) / "s.jsonl"
call = lambda ts, m5, h1: json.dumps({"type": "assistant", "timestamp": ts, "message": {"usage": {
    "cache_creation": {"ephemeral_5m_input_tokens": m5, "ephemeral_1h_input_tokens": h1}}}})
tr.write_text(call("2026-10-20T04:00:00.000Z", 0, 900) + "\n" + json.dumps({"type": "user"}) + "\n")
t0 = datetime.fromisoformat("2026-10-20T04:00:00+00:00").timestamp()
assert app.cache_expiry(tr) == t0 + 3600
tr.write_text(call("2026-10-20T04:00:00.000Z", 0, 900) + "\n" + call("2026-10-20T04:10:00.000Z", 50, 0) + "\n")
assert app.cache_expiry(tr) == t0 + 600 + 300 and app.cache_expiry(tr.with_name("none.jsonl")) == 0
app.cc.clear()
app.agent_event({"session_id": "c", "cwd": "/x/p", "hook_event_name": "Stop", "transcript_path": str(tr)}, "cc", os.getpid())
_t.sleep(0.2)
mine = lambda **kw: next(a for a in app.agents(**kw) if a["tool"] == "Claude Code")
assert mine(now=t0 + 600 + 60)["cache"] == 4 and mine(now=t0 + 2000)["cache"] == 0
app.agent_event({"session_id": "c", "hook_event_name": "UserPromptSubmit"}, "cc", os.getpid())
assert "cache" not in mine()  # working: warm by definition
print("ok")

# Claude sessions without hooks (the desktop app's) come from their transcripts; closed ones and hooked ones don't repeat
d = app.CLAUDE / "proj"; d.mkdir()
(d / "desk.jsonl").write_text(json.dumps({"type": "user", "cwd": "/x/proj", "entrypoint": "claude-desktop"}) + "\n"
                              + json.dumps({"type": "system", "subtype": "stop_hook_summary"}) + "\n"
                              + json.dumps({"type": "custom-title", "customTitle": "My chat"}) + "\n"
                              + json.dumps({"type": "ai-title", "aiTitle": "Claude's guess"}) + "\n")  # re-written after a rename
(d / "oneshot.jsonl").write_text(json.dumps({"type": "user", "cwd": "/x/p", "entrypoint": "sdk-cli"}) + "\n")
(d / "gone.jsonl").write_text(json.dumps({"type": "user", "cwd": "/x/old", "entrypoint": "cli"}) + "\n")
iso = lambda secs_ago: datetime.utcfromtimestamp(_t.time() - secs_ago).isoformat() + "Z"
(d / "opened.jsonl").write_text(json.dumps({"type": "user", "timestamp": iso(3 * 86400), "cwd": "/x/o", "entrypoint": "claude-desktop"}) + "\n"
                                + json.dumps({"type": "cost-state"}) + "\n")  # only opened today: fresh mtime, old activity
(d / "ten.jsonl").write_text(json.dumps({"type": "user", "timestamp": iso(600), "cwd": "/x/ten", "entrypoint": "claude-desktop"}) + "\n"
                             + json.dumps({"type": "system", "subtype": "stop_hook_summary", "timestamp": iso(600)}) + "\n")
(d / "long.jsonl").write_text(json.dumps({"type": "user", "timestamp": iso(900), "cwd": "/x/long", "entrypoint": "claude-desktop"}) + "\n"
                              + json.dumps({"type": "api-request", "timestamp": iso(480)}) + "\n")  # 8 min writing a long reply
app.cc.clear(); app.cc_ended.add("gone")
assert [(a["where"], a["state"], a["mins"]) for a in app.agents() if a["tool"] != "Codex"] == [("My chat", "working", 0), ("long", "working", 8), ("ten", "idle", 10)]
assert [a["state"] for a in app.agents(now=_t.time() + 120) if a["tool"] == "Claude app"] == ["working", "idle", "idle"]
print("ok")

# cache warning: once per cache period, only in the last 5 minutes
said.clear(); app.cc.clear(); app.warned.clear()
app.agent_event({"session_id": "w", "cwd": "/x/p", "hook_event_name": "Stop", "transcript_path": str(tr)}, "cc", os.getpid())
_t.sleep(0.2); said.clear()
exp = app.cc["w"]["cached_until"]
app.warn_caches(now=exp - 600); app.warn_caches(now=exp - 240); app.warn_caches(now=exp - 120); app.warn_caches(now=exp + 10)
assert said == [("Claude Code", "p: cache expires in 4 min")], said
print("ok")

# desktop sessions open by their local_… id, looked up from the desktop app's session files
app.DESKTOP = Path(tempfile.mkdtemp()); (app.DESKTOP / "u" / "o").mkdir(parents=True)
(app.DESKTOP / "u" / "o" / "local_abc.json").write_text(json.dumps({"sessionId": "local_abc", "cliSessionId": "desk",
                                                                   "title": "My chat (fork)"}))
app.desktop_at = 0
assert app.desktop_session("desk") == {"id": "local_abc", "title": "My chat (fork)"} and app.desktop_session("nope") == {}
assert [a["open"] for a in app.agents() if a["where"] == "My chat (fork)"] == ["claude://claude.ai/epitaxy/local_abc"]  # sidebar title wins
# screenshot -> task: Argo's JSON fills title/sender/text, then the usual labels/due step runs; Argo down -> retry later
import struct, zlib
def png(w, h):
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + b"\xff" * 3 * w for _ in range(h)))) + chunk(b"IEND", b""))
app.SHOTS = Path(tempfile.mkdtemp())
cfg, app.config = app.config, lambda: {"argo_user": "x", "argo_url": "http://127.0.0.1:9/"}
(app.SHOTS / "big.png").write_bytes(png(3000, 200))
u = app.data_url(app.SHOTS / "big.png")
assert u.startswith("data:image/jpeg;base64,") and not list(app.SHOTS.glob("*.send.jpg")), u[:40]  # shrunk, temp removed
assert app.clean_shot('Sure: {"title": "Book travel", "text": "Flight by Fri"}') == {"title": "Book travel", "sender": "", "date": "", "text": "Flight by Fri"}
assert app.clean_shot("no json here") is None
t = {**app.blank(), "title": "Screenshot", "sender": "", "date": "", "body": "", "eml": False, "shot": ".png"}
(app.SHOTS / f"{t['id']}.png").write_bytes(png(2, 2))
app.save([t])
app.argo = lambda prompt, n, **kw: None
app.read_shot(t)
assert app.load()[0]["retry"] == "shot"
seen = []
app.argo = lambda prompt, n, **kw: seen.append(kw.get("image")) or '{"title": "Book travel", "sender": "Ann", "text": "Flight by Fri"}'
app.read_shot(t)
x = app.load()[0]
assert (x["title"], x["sender"], x["body"], "retry" in x) == ("Book travel", "Ann", "Flight by Fri", False), x
assert seen[0] == app.SHOTS / f"{t['id']}.png" and seen[1] is None  # image for the read, plain text for labels/due
app.config = cfg
# main model errors -> the backup model answers
import http.server, importlib, json, threading
importlib.reload(app)  # undo the earlier patches of app.argo / app.config
asked = []
class Fake(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"]
        asked.append(m)
        body = b'{"error": "no such model"}' if m == app.MODEL else b'{"choices": [{"message": {"content": "hi"}}]}'
        self.send_response(400 if m == app.MODEL else 200); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
app.config = lambda: {"argo_user": "x", "argo_url": f"http://127.0.0.1:{srv.server_port}/"}
assert app.argo("hello", 5) == "hi" and asked == [app.MODEL, app.BACKUP], asked
srv.shutdown()
# no deadline in an email -> due 17:00, 3 days after its Date header (or after it was added, if unreadable)
assert app.default_due({"date": "Tue, 20 Oct 2026 09:14:00 -0500", "added": "2026-10-24T10:00"}).startswith("2026-10-23T17:00")
assert app.default_due({"date": "Tue Oct 20, 2026 9:14 AM", "added": "2026-10-24T10:00"}) == "2026-10-23T17:00"  # screenshot-style
assert app.default_due({"date": "yesterday", "added": "2026-10-24T10:00"}) == "2026-10-27T17:00"
# dictation: only Argo's last <clean> block is typed (its asides never are); the raw transcript when it has none
app.argo_ok, app.argo = True, lambda *a, **kw: "<clean>Sent the slide.</clean>\nWait, keep the tense:\n<clean>Send the slides.</clean>"
assert app.dictated("um send the uh slides") == "Send the slides." and app.dictation["log"][0]["raw"] == "um send the uh slides"
assert app.dictation["log"][0]["text"] == "Send the slides."
asked = []
app.argo = lambda *a, **kw: asked.append(kw.get("model")) or "<clean>ok</clean>"
assert app.dictated("ok") == "ok" and asked == [app.DICTATE_MODEL], asked  # its own model, not the app-wide one
# mute while recording: only if the sound was on, and put back after; already muted -> left alone
sound, cmds = {"muted": "false"}, []
app.osa = lambda s: cmds.append(s) or (sound["muted"] if s.startswith("output muted") else "")
app.mute_for_dictation(True); app.mute_for_dictation(True); app.mute_for_dictation(False)
assert [c for c in cmds if c.startswith("set")] == ["set volume output muted true", "set volume output muted false"], cmds
sound["muted"], cmds[:] = "true", []
app.mute_for_dictation(True); app.mute_for_dictation(False)
assert not [c for c in cmds if c.startswith("set")], cmds
app.argo = lambda *a, **kw: "Here is the cleaned text: Send the slides."
assert app.dictated("um send the slides") == "um send the slides"
app.argo = lambda *a, **kw: None
assert app.dictated("hello") == "hello" and app.dictation["state"] == "ready"
# corrections from Recent: "heard → meant" lines (-> works too) go to Argo's prompt; junk lines are skipped
fixes = {"argo_user": "x", "argo_url": "http://127.0.0.1:9/", "dictate_fixes": "Taichi → PtyChi\nno arrow here\n  empad -> EMPAD \n → x"}
assert app.dict_fixes(fixes) == [("Taichi", "PtyChi"), ("empad", "EMPAD")], app.dict_fixes(fixes)
prompts, cfg = [], app.config
app.config, app.argo = lambda: fixes, lambda p, *a, **kw: prompts.append(p) or "<clean>PtyChi</clean>"
assert app.dictated("Taichi") == "PtyChi" and 'wrote "Taichi" for "PtyChi"' in prompts[0], prompts
app.config = cfg
print("ok")

import urllib.error
assert app.short_error(urllib.error.HTTPError("u", 403, "x", {}, None)) == "rate-limited"
assert app.short_error(urllib.error.URLError("[Errno 8] nodename")) == "no connection"
assert app.short_error(TimeoutError("The read operation timed out")) == "timed out"
print("ok")
# schedule screenshot -> calendar events: Argo's blocks are validated, re-imports of the same schedule replace or skip
assert app.clean_schedule('ok {"name": " Run 2026-3 ", "events": [{"title": "CSE Batteries", "days": [11, 16], "start": "2026-11-11", '
                          '"end": "2026-11-16", "kind": "beamtime"}, {"title": "Jeff out", "start": "2026-11-03", "end": "2026-11-02", '
                          '"kind": "no-beamtime"}, {"title": "Rad survey", "start": "2026-11-20", "kind": "bogus"}, {"title": "", "start": '
                          '"2026-11-01"}, {"title": "No dates"}, {"title": "Year", "start": "2026-01-01", "end": "2027-06-01"}, "junk"]}') == {
    "name": "Run 2026-3", "events": [
        {"title": "CSE Batteries", "start": "2026-11-11", "end": "2026-11-16", "kind": "beamtime"},
        {"title": "Jeff out", "start": "2026-11-02", "end": "2026-11-03", "kind": "no-beamtime"},     # swapped into order
        {"title": "Rad survey", "start": "2026-11-20", "end": "2026-11-20", "kind": "no-beamtime"}]}  # one day; unknown kind
assert app.clean_schedule("no json") == {"name": "", "events": []}
evs = []
app.edit_events(evs, {"add": [{"title": "A", "start": "2026-11-04", "end": "2026-11-05", "kind": "beamtime"},
                              {"title": "B", "start": "2026-11-06", "end": "2026-11-08"}], "src": "Run 3"})
app.edit_events(evs, {"add": [{"title": "A", "start": "2026-11-04", "end": "2026-11-05"}, {"title": "C", "start": "2026-12-01"}], "src": "Run 3"})
assert [e["title"] for e in evs] == ["A", "B", "C"] and evs[0]["src"] == "Run 3" and evs[1]["kind"] == "no-beamtime"  # A not added twice
app.edit_events(evs, {"update": {"id": evs[1]["id"], "end": "2026-11-09", "kind": "no-beamtime"}})
app.edit_events(evs, {"update": {"id": evs[1]["id"], "start": "not a date"}})  # rejected, nothing changes
assert (evs[1]["start"], evs[1]["end"], evs[1]["kind"]) == ("2026-11-06", "2026-11-09", "no-beamtime")
app.edit_events(evs, {"delete": evs[2]["id"]})
app.DB = Path(tempfile.mkdtemp()) / "todos.json"  # the reload above restored the real paths
app.EVENTS = Path(tempfile.mkdtemp()) / "events.json"; app.save_events(evs)
app.beamtime_tasks(); app.beamtime_tasks()  # one task per beamtime, however often it runs
bt = [x for x in app.load() if x.get("event")]
assert len(bt) == 1 and bt[0]["title"] == "A" and bt[0]["labels"] == ["Beamtime"] and bt[0]["due"] == "2026-11-04T09:00"
app.edit_events(evs, {"add": [{"title": "Other run", "start": "2027-01-05"}], "src": "Run 1"})
app.edit_events(evs, {"add": [{"title": "A2", "start": "2026-11-04", "end": "2026-11-06"}], "src": "Run 3", "replace": True})
assert [(e["title"], e["src"]) for e in evs] == [("Other run", "Run 1"), ("A2", "Run 3")], evs
seen = []
app.argo = lambda prompt, n, **kw: seen.append(kw) or '{"name": "Run", "events": [{"title": "X", "start": "2026-11-04", "end": "2026-11-05"}]}'
assert app.read_schedule(Path("s.png"))["events"][0]["end"] == "2026-11-05"
assert seen[0]["grow"] and seen[0]["image"] == Path("s.png") and seen[0]["model"] == app.SCHEDULE_MODEL
app.argo = lambda *a, **kw: None
assert app.read_schedule(Path("s.png")) is None
print("ok")
assert app.video_seconds('x"lengthSeconds":"3725"y') == 3725 and app.video_seconds("nothing") is None
print("ok")

# APS clearance form: answers go after their labels, X in the matching type's box, "invited" flips the NO
import io, re, zipfile
p = lambda s: f'<w:p><w:pPr/><w:r><w:t xml:space="preserve">{s}</w:t></w:r></w:p>'
cell = lambda s: f"<w:tc>{p(s)}</w:tc>"
doc = (f'<w:body><w:tbl><w:tr><w:tc><w:tbl><w:tr>{cell("")}{cell("Journal Article")}</w:tr><w:tr>{cell("    ")}{cell("Conference Paper")}</w:tr></w:tbl></w:tc></w:tr>'
       f'<w:tr w:hRule="exact">{cell("*Document Title: ")}</w:tr><w:tr>{cell("*First Author:")}</w:tr><w:tr>{cell("Journal Title: ")}</w:tr>'
       f'<w:tr>{cell("Was this Invited:   ")}{cell("")}<w:tc><w:p><w:r><w:t>x</w:t></w:r><w:r><w:t> NO</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body>')
blank = io.BytesIO()
with zipfile.ZipFile(blank, "w") as z:
    z.writestr("word/document.xml", doc)
    z.writestr("[Content_Types].xml", "<Types/>")
out = app.fill_aps(blank.getvalue(), {"type": "Conference Paper", "title": "A & B", "first_author": "Ann", "invited": True})
with zipfile.ZipFile(io.BytesIO(out)) as z:
    x = z.read("word/document.xml").decode()
    assert z.read("[Content_Types].xml") == b"<Types/>"
txt = re.findall(r"<w:t(?: [^>]*)?>([^<]*)", x)
assert "".join(txt).count("X") == 2 and txt.index("X") == txt.index("    ") + 1, txt  # X in Conference Paper's box only
assert "*Document Title: A &amp; B" in "".join(txt) and "*First Author: Ann" in "".join(txt), txt  # escaped, one space
assert txt[txt.index("Journal Title: ") + 1] == "Was this Invited:   ", txt  # no answer: left blank
assert "X YES" in txt and "x" not in txt and 'hRule="exact"' not in x, txt
# SSH gateway pill: on / connecting / off from `ssh -O check` + pgrep (cached), login through Terminal, stop = pkill + `ssh -O exit`
calls, scripts, codes, real_run, real_osa, real_config = [], [], {}, app.subprocess.run, app.osa, app.config
app.subprocess.run = lambda cmd, **kw: calls.append(cmd) or type("R", (), {"returncode": codes.get(cmd[0], 1)})()
app.osa = scripts.append
app.config = lambda: {}
app.gateway_switch(True)
assert app.gateway_state() == "off" and not calls and not scripts  # no gateway set: nothing runs
for bad in ("-oProxyCommand=x", "gw; touch x", "a b", "gw'"):
    app.config = lambda: {"ssh_gateway": bad}
    assert app.gateway() == "", bad  # it goes into a shell command
app.config = lambda: {"ssh_gateway": "gw"}
app.gateway_seen = (0.0, "off")
assert app.gateway_state() == "off"
codes["pgrep"] = 0; app.gateway_seen = (0.0, "off")
assert app.gateway_state() == "connecting" and app.gateway_state() == "connecting" and len(calls) == 4, calls  # cached
codes["ssh"] = 0; app.gateway_seen = (0.0, "off")
assert app.gateway_state() == "on"
app.gateway_switch(True)
assert app.gateway_login("gw") + " && exit ||" in scripts[0] and app.gateway_seen[0] == 0, scripts  # pill updates next poll
app.gateway_switch(False)
assert calls[-2:] == [["pkill", "-f", app.gateway_login("gw")], ["ssh", "-O", "exit", "gw"]], calls
# background ssh (remote_scan, tunnel) skips a host that jumps through the gateway while it's not logged in
route = {}
app.subprocess.run = lambda cmd, **kw: type("R", (), {"returncode": 1, "stdout": route.get(cmd[-1], "")})()
route.update(a="user x\nproxyjump gw\n", b="proxyjump me@gw:22\n", c="proxyjump other,gw\n", d="proxyjump gwx\n", e="",
             f="proxyjump a\n", g="proxyjump me@f:22,e\n", h="proxyjump e\n", i="proxyjump i\n")
route["me@f"] = route["f"]
for t, skip in (("a", True), ("b", True), ("c", True), ("d", False), ("e", False), ("f", True), ("g", True), ("h", False), ("i", False)):
    app.gateway_seen = (0.0, "off")
    assert app.gateway_needed(t) is skip, t
app.gateway_seen = (app.time.time(), "on")
assert not app.gateway_needed("a")  # logged in: go through it
app.config = lambda: {}
assert not app.gateway_needed("a")  # no gateway set: unchanged
app.config = real_config
app.subprocess.run, app.osa = real_run, real_osa
# Argo's address comes from Settings: no address (or not http/https) = off, whatever the username
for u, on in (("", False), ("ftp://x/y", False), ("https://", False), ("https://llm.example/v1/chat/completions", True)):
    app.config = lambda: {"argo_user": "x", "argo_url": u}
    assert app.argo_on() is on, u
app.config = lambda: {"argo_user": "x"}
assert not app.argo_on() and app.argo("hi", 5) is None
app.config = real_config
print("ok")

# Argo's labels: mapped onto existing ones (case, merged-away names), at most one brand-new label
_cfg = app.config
app.config = lambda: {"label_aliases": {"timesheet": "ANL"}}
ex = {"ANL": [], "Travel": []}
assert app.fit_labels(["anl", "Timesheet", "Travel"], ex) == ["ANL", "Travel"]
assert app.fit_labels(["New One", "Travel", "New Two"], ex) == ["Travel", "New One"]
app.config = _cfg
print("ok")

# Sketch pad: the PNG becomes an Images item; Argo sees the drawing and fills in its name, transcription, summary, labels
app.LIB, app.FILES = Path(tempfile.mkdtemp()) / "library.json", Path(tempfile.mkdtemp())
app.config = lambda: {"argo_user": "x", "argo_url": "http://127.0.0.1:9/"}
app.lib_relate = app.lib_enrich = lambda i: None  # no background pass: the test calls it
try:
    app.lib_sketch(b"GIF89a")
    assert False, "not a PNG"
except ValueError:
    pass
x = app.lib_sketch(b"\x89PNG fake")
assert x["group"] == "Images" and x["sketch"] and Path(x["path"]).read_bytes() == b"\x89PNG fake", x
seen = []
app.argo = lambda prompt, n, **kw: seen.append(kw.get("image")) or None  # Argo down: retried later, still unread
lib_enrich(x["id"])
assert app.load_lib()["items"][0]["retry"] and seen == [x["path"]]
app.argo = lambda prompt, n, **kw: seen.append(kw.get("image")) or \
    '{"summary": "Beamline layout idea", "labels": ["Ptycho"], "title": "New beamline layout", "text": "source -> mirror -> sample"}'
lib_enrich(x["id"])
y = app.load_lib()["items"][0]
assert (y["name"], y["peek"], y["summary"], y["labels"]) == ("New beamline layout", "source -> mirror -> sample", "Beamline layout idea", ["Ptycho"]), y
assert "retry" not in y and seen[-1] == x["path"]
app.argo = lambda prompt, n, **kw: seen.append(kw.get("image")) or '{"summary": "s"}'
lib_enrich(x["id"])
assert seen[-1] is None  # read once: later passes use the transcription, not the image
app.config = _cfg

# GitHub view: pages are followed, null repos/authors/checks survive, answers are cached, no login gives a readable error
import json
def ghr(name, **kw):
    none = {"totalCount": 0, "nodes": []}
    return {"name": name, "url": "u", "description": None, "isPrivate": True, "isFork": False, "isArchived": False, "stargazerCount": 0,
            "pushedAt": None, "owner": {"login": "me"}, "primaryLanguage": None, "pullRequests": none, "issues": none, **kw}
pr = {"number": 7, "title": "Fix", "url": "p", "updatedAt": "2026-12-01T00:00:00Z", "isDraft": True, "author": None,
      "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": "FAILURE"}}}]}}
pages = {None: ([ghr("a", pullRequests={"totalCount": 9, "nodes": [pr, {**pr, "commits": {"nodes": [{"commit": {"statusCheckRollup": None}}]}}]}), None], "c1"),
         "c1": ([ghr("b")], None)}
calls = []
def gql(url, headers=None, data=None):
    after = json.loads(data)["variables"]["after"]
    calls.append(after)
    nodes, nxt = pages[after]
    return json.dumps({"data": {"viewer": {"login": "me", "repositories": {"nodes": nodes, "pageInfo": {"hasNextPage": bool(nxt), "endCursor": nxt}}}}})
_fetch, _token, app.fetch, app.gh_token = app.fetch, app.gh_token, gql, lambda: "t"
g = app.github()
assert g["me"] == "me" and [r["name"] for r in g["repos"]] == ["a", "b"] and calls == [None, "c1"], g
assert g["repos"][0]["prs"]["n"] == 9 and [(e["by"], e["draft"], e["ci"]) for e in g["repos"][0]["prs"]["top"]] == [("ghost", True, "FAILURE"), ("ghost", True, "")]
app.github()
assert len(calls) == 2
app.gh_token = lambda: ""
try:
    app.github(fresh=True)
    assert False, "no login"
except ValueError as e:
    assert "gh auth login" in str(e)
app.fetch, app.gh_token = _fetch, _token

# labels on GitHub repos: shared with everything else, so renames and deletes reach them
lib = {"groups": [], "labels": {}, "items": []}
app.lib_meta(lib, {"op": "label_repo", "name": "me/a.b", "labels": [" work ", "game", "", "work"]})
assert lib["repos"] == {"me/a.b": {"labels": ["game", "work"]}}, lib
app.lib_meta(lib, {"op": "rename_label", "name": "game", "to": "Games"})
app.lib_meta(lib, {"op": "delete_label", "name": "work"})
assert lib["repos"]["me/a.b"]["labels"] == ["Games"], lib
app.save_lib(lib)
assert "Games" in app.all_labels()
app.lib_meta(lib, {"op": "label_repo", "name": "me/a.b", "labels": []})
app.lib_meta(lib, {"op": "label_repo", "name": "not a repo", "labels": ["x"]})
assert lib["repos"] == {}, lib
print("ok")

# Remote files: the script that runs on the host, run here instead of over ssh
import sys
_run, _cfg, _need = app.subprocess.run, app.config, app.gateway_needed
app.config, app.gateway_needed = lambda: {"remotes": ["me@a.x"]}, lambda t: False
app.subprocess.run = lambda cmd, **kw: _run([sys.executable, "-"], **kw)
d = Path(tempfile.mkdtemp()).resolve()
(d / "sub").mkdir(); (d / "it's \"é\".txt").write_text("hi\nthere"); (d / "x.bin").write_bytes(b"\0\n\1"); (d / "p.png").write_bytes(b"\x89PNG\n\0")
(d / "gone").symlink_to(d / "nowhere"); (d / "page.html").write_text("<script>"); os.mkfifo(d / "pipe")
v = app.remote_view("me@a.x", str(d))
assert [x["name"] for x in v["items"]] == ["sub", "gone", "it's \"é\".txt", "p.png", "page.html", "pipe", "x.bin"] and v["items"][0]["dir"], v
assert app.remote_view("me@a.x", str(d / "it's \"é\".txt"))["text"] == "hi\nthere"
assert app.remote_view("me@a.x", str(d / "x.bin"))["kind"] == "binary" and app.remote_view("me@a.x", str(d / "p.png"))["kind"] == "image"
assert app.remote_file("me@a.x", str(d / "p.png"), 99)[1] == b"\x89PNG\n\0"  # bytes intact, newline included
assert app.remote_view("me@a.x", str(d / "nope"))["error"] and app.remote_view("me@a.x", str(d / "pipe"))["error"]  # and no hang
(d / "obj.TIFF").write_bytes(b"II*\0")
assert app.remote_view("me@a.x", str(d / "obj.TIFF"))["kind"] == "image"
(d / "r.nxs").write_bytes(b"\x89HDF\r\n\x1a\n\0")  # known by its content, not its name; a damaged one gives a message
v = app.remote_view("me@a.x", str(d / "r.nxs"))
assert v["kind"] == "h5" and v["h5"]["error"], v
compile(app.H5_READ, "H5_READ", "exec")
v = app.remote_view("me@a.x", str(d / "page.html"))
assert (v["kind"], v["text"]) == ("html", "<script>") and ".svg" not in app.PREVIEW, v
# remote HTML is always served sandboxed, even opened outside the page's frame: its scripts must not get this app's origin
import http.client
srv = app.ThreadingHTTPServer(("127.0.0.1", 0), app.H)
app.threading.Thread(target=srv.serve_forever, daemon=True).start()
app.H.log_message = lambda *a: None
def raw(name):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_port)
    c.request("GET", "/api/files/raw?" + app.urllib.parse.urlencode({"host": "me@a.x", "path": str(d / name)}), headers={"Host": app.urlparse(app.ORIGIN).netloc})
    r = c.getresponse()
    return r.status, r.getheader("Content-Security-Policy"), r.read()
assert raw("page.html") == (200, "sandbox allow-scripts", b"<script>") and raw("p.png") == (200, None, b"\x89PNG\n\0") and raw("x.bin")[0] == 404
srv.shutdown()
for host, need in (("-oProxyCommand=x", False), ("me@a.x", True)):  # only configured hosts; never past a gateway that needs a login
    app.gateway_needed = lambda t: need
    try:
        app.remote_file(host, "/")
        assert False, host
    except ValueError:
        pass
app.subprocess.run, app.config, app.gateway_needed = _run, _cfg, _need
print("ok")

# Remote files: sorting, edits, file operations and transfers, with "ssh host cmd" run as "sh -c cmd" here
_ssh, _home, _dl, _stage = app.remote_ssh, os.environ["HOME"], app.DOWNLOADS, app.STAGE
app.remote_ssh = lambda t: ["/bin/sh", "-c"]
T = Path(tempfile.mkdtemp()).resolve()
os.environ["HOME"] = str(T / "home")  # the Trash goes here, not to the real one
app.DOWNLOADS, app.STAGE = T / "dl", T / "stage"
far, mac = T / "far", T / "mac"
for x in (T / "home", far, mac, app.DOWNLOADS):
    x.mkdir()
for i, (n, size) in enumerate({"s10.h5": 5, "s2.h5": 9, "a.txt": 1, "B.csv": 7}.items()):
    (far / n).write_bytes(b"x" * size); os.utime(far / n, (1000 + i, 1000 + i))
(far / "zdir").mkdir(); os.utime(far / "zdir", (5000, 5000))
names = lambda **o: [x["name"] for x in app.remote_view("h", str(far), **o)["items"]]
assert names() == ["zdir", "a.txt", "B.csv", "s2.h5", "s10.h5"]  # numbers in order, folders first
assert names(desc=True, folders=False) == ["zdir", "s10.h5", "s2.h5", "B.csv", "a.txt"]
assert names(sort="mtime", desc=True, folders=False)[:2] == ["zdir", "B.csv"] and names(sort="size", desc=True)[:3] == ["zdir", "s2.h5", "B.csv"]
assert names(sort="type") == ["zdir", "B.csv", "s2.h5", "s10.h5", "a.txt"]
op = lambda op, path, **kw: app.files_post({"op": op, "host": "h", "path": str(path), **kw})
# save: exact bytes, mode and links kept; refuses when the file changed meanwhile
f = far / "run.sh"
f.write_bytes("é\r\ntwo\r\n".encode()); f.chmod(0o750); (far / "ln").symlink_to(f)
v = app.remote_view("h", str(far / "ln"))
assert v["edit"] and v["crlf"]
r = op("save", far / "ln", text="é\nthree\n", mtime=v["mtime"], crlf=True)
assert f.read_bytes() == "é\r\nthree\r\n".encode() and f.stat().st_mode & 0o777 == 0o750 and (far / "ln").is_symlink(), r
assert op("save", f, text="old", mtime=v["mtime"] - 5)["changed"] and b"three" in f.read_bytes()
assert "error" not in op("save", f, text="mine", mtime=None) and f.read_text() == "mine"
f.chmod(0o440)
assert "read-only" in op("save", f, text="no", mtime=None)["error"] and f.read_text() == "mine"
for name, data in (("latin", b"caf\xe9"), ("mixed", b"a\r\nb\n"), ("mac", b"a\rb"), ("big", b"x" * (app.TEXT_MAX + 1))):
    (far / name).write_bytes(data)
    assert not app.remote_view("h", str(far / name))["edit"], name  # a save would change or cut what wasn't edited
    (far / name).unlink()
# new, rename and move never overwrite; delete goes to the Trash
assert op("mkdir", far / "new dir") == {"path": str(far / "new dir")} and op("mkdir", far / "new dir")["error"] and op("new", far / "a.txt")["error"]
assert op("rename", far / "a.txt", to=str(far / "B.csv"))["error"] and (far / "B.csv").stat().st_size == 7
assert op("rename", far / "a.txt", to=str(far / "new dir") + "/")["path"] == str(far / "new dir/a.txt")
(far / "a.txt").write_text("second")
assert "error" not in op("trash", "", paths=[str(far / "new dir/a.txt"), str(far / "a.txt")])
bin_ = T / "home/.local/share/Trash"
assert sorted(x.name for x in (bin_ / "files").iterdir()) == ["a.txt", "a.txt.2"] and "Path=" + str(far / "a.txt") in (bin_ / "info/a.txt.2.trashinfo").read_text()
for bad in ("/", str(T), str(T / "home")):
    assert "home folder" in op("trash", "", paths=[bad])["error"], bad
# transfers both ways: folders, odd names, nothing overwritten, nothing left behind
def settle():
    for _ in range(300):
        if all(j["state"] not in ("waiting", "running") for j in app.jobs.values()):
            return list(app.jobs.values())[-1]
        _t.sleep(0.05)
    assert False, app.jobs
odd = "it's \"é\" $x.txt"
(far / "zdir/sub").mkdir(); (far / "zdir/sub" / odd).write_text("deep"); (far / "-n").write_text("dash"); (app.DOWNLOADS / "-n").write_text("mine")
app.files_post({"op": "download", "host": "h", "paths": [str(far / "zdir"), str(far / "-n")]})
j = settle()
assert j["state"] == "done" and not j["note"], j
assert (app.DOWNLOADS / "zdir/sub" / odd).read_text() == "deep" and (app.DOWNLOADS / "-n").read_text() == "mine" and (app.DOWNLOADS / "-n 2").read_text() == "dash"
blob = os.urandom(3_000_000)
(mac / "@p").mkdir(); (mac / "@p" / odd).write_bytes(blob); (mac / "B.csv").write_text("new")
app.files_post({"op": "upload", "host": "h", "folder": str(far), "paths": [str(mac / "@p"), str(mac / "B.csv")]})
j = settle()
assert j["state"] == "done" and (far / "@p" / odd).read_bytes() == blob and (far / "B 2.csv").read_text() == "new" and (far / "B.csv").stat().st_size == 7, j
app.files_post({"op": "download", "host": "h", "paths": [str(far / "nope")]})
assert settle()["state"] == "failed"
app.files_post({"op": "upload", "host": "h", "folder": str(far / "nope"), "paths": [str(mac / "B.csv")]})
j = settle()
assert (j["state"], j["error"]) == ("failed", "No such file or directory"), j
# a cut-short or cancelled upload leaves nothing on the host
_pump = app.pump
def cut(job, src, dst):
    dst.stdin.write(src.stdout.read(1_000_000)); src.kill(); return False
app.pump = cut
app.files_post({"op": "upload", "host": "h", "folder": str(far), "paths": [str(mac / "@p")]})
assert settle()["state"] == "failed"
def stop(job, src, dst):
    app.cancel_job(job["id"]); return _pump(job, src, dst)
app.pump = stop
for kind, where, p in (("upload", str(far), mac / "@p"), ("download", "", far / "@p")):
    app.files_post({"op": kind, "host": "h", "folder": where, "paths": [str(p)]})
    assert settle()["state"] == "cancelled"
app.pump = _pump
_t.sleep(0.5)
assert not (far / "@p 2").exists() and not (app.DOWNLOADS / "@p").exists() and not [x for x in far.iterdir() if x.name.startswith(".survey")] and not list(app.STAGE.iterdir())
# remote hosts' tunnel reaches the hook address only, not the files, tasks or emails
hk = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Hooks)
app.threading.Thread(target=hk.serve_forever, daemon=True).start()
def ask(method, path):
    c = http.client.HTTPConnection("127.0.0.1", hk.server_port)
    c.request(method, path, b"[]" if method == "POST" else None)
    return c.getresponse().status
assert [ask("GET", "/api/todos"), ask("GET", "/files"), ask("POST", "/api/files"), ask("POST", "/api/settings"), ask("POST", "/api/agent?tool=cc")] == [404, 404, 404, 404, 400]
hk.shutdown()
app.remote_ssh, os.environ["HOME"], app.DOWNLOADS, app.STAGE = _ssh, _home, _dl, _stage
app.jobs.clear()
print("ok")

# adding a computer: checked before it is saved, other settings kept; two accounts on one computer are told apart
_run, _cfg, _conf, app.CONFIG = app.subprocess.run, app.config, app.CONFIG, Path(tempfile.mkdtemp()) / "config.json"
app.config = lambda: json.loads(app.CONFIG.read_text())
app.CONFIG.write_text('{"remotes": ["me@gpu1.lab.gov"], "argo_user": "x"}')
ran, res = [], {"returncode": 0, "stdout": "/usr/bin/tar\n", "stderr": ""}
app.subprocess.run = lambda cmd, **kw: ran.append(cmd) or type("R", (), dict(res))()
def add(t):
    try:
        return app.files_post({"op": "add", "host": "", "target": t}).get("error")
    except ValueError as e:
        return str(e)
for bad in ("gpu1", "-oProxyCommand=x@y", "-x@y", "me@-y", "a@b c", "a@b;c", "", "me@gpu1.lab.gov"):
    assert add(bad) and not ran, bad  # nothing runs
assert app.host_label("me@gpu1.lab.gov") == "gpu1"
for code, err, hint in ((255, "Permission denied (publickey).", "without a password"), (255, "Host key verification failed.", "without a password"),
                        (255, "Could not resolve hostname", "Check the name"),
                        (255, "@ REMOTE HOST IDENTIFICATION HAS CHANGED! @\nHost key verification failed.", "reinstalled"), (127, "python3: not found", "needs python3")):
    res.update(returncode=code, stderr=err)
    assert hint in add("you@gpu1.lab.gov"), err
assert app.config()["remotes"] == ["me@gpu1.lab.gov"]
_osa, terminal, app.osa = app.osa, [], lambda s: terminal.append(s)
for bad in ("a@b;c", "a@b c", "-x@y", 'a@b"', "a@$(x)", ""):  # it goes into a shell
    try:
        app.files_post({"op": "setup", "target": bad})
        assert False, bad
    except ValueError:
        pass
assert not terminal
app.files_post({"op": "setup", "target": "you@gpu1.lab.gov"})
assert len(terminal) == 1 and 'do script "ssh-copy-id you@gpu1.lab.gov && ' in terminal[0]
app.osa = _osa
res.update(returncode=0, stderr="welcome")
assert add(" you@gpu1.lab.gov ") is None and app.config() == {"remotes": ["me@gpu1.lab.gov", "you@gpu1.lab.gov"], "argo_user": "x"}
assert [app.host_label(t) for t in ("me@gpu1.lab.gov", "you@gpu1.lab.gov", "me@b.x")] == ["me@gpu1", "you@gpu1", "b"]
app.subprocess.run, app.config, app.CONFIG = _run, _cfg, _conf
print("ok")
