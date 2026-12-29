---
name: unity-work
description: Work in a Unity project beside other agents - one shared editor, compiles, scenes, prefabs, .meta files, Play Mode and tests. Use before any Unity editor or MCP call and before you change files under Assets, Packages or ProjectSettings.
---
# Unity with several agents

One editor holds one scene, one selection, one Play Mode and one compile for everybody. Most trouble between agents comes from that.

## Share the editor

- **With a coordinator** (the Unity MCP server offers `coord_*` tools): register once with a stable name, reserve files before you change them, let queued calls run, and follow its own guide. `PENDING` with a request id means that the request is in the queue: send it once, then wait. Reach this project's editor only through the coordinator; another port, or batch mode on the same folder, goes around it.
- **Without one:** claim it before the first editor call: `python Brain/tools/brain.py files <id> --agent <you> tool:unity-editor`. One agent has it at a time. Close your item or `stop` it as soon as your editor work ends.
- When the editor is busy, compiling or locked, do other work and look again, without a question to the owner.
- Before you stop Play Mode, find out whose it is. In the game and nobody claims it: probably the owner plays. Leave it.
- After a compile or domain reload, get instance ids again. When a call ended without a clear result, look at the state before you repeat it.

## Files

- Every asset travels with its `.meta` file: move, rename, delete and commit them together. Only Unity makes a GUID, and it stays the same.
- Change scenes and prefabs only through the editor; it alone writes their YAML. One agent at a time has a scene or prefab; split a scene in prefabs so that work can go side by side.
- A renamed serialized field needs `FormerlySerializedAs`. A method can be called by name from an animation event or UnityEvent: search the assets before you rename.
- `Library`, generated files and bought packages stay as they are.
- Collect your C# changes, then let Unity compile once and read the console. Save C# only while everybody else is out of Play Mode and test runs: a compile stops their run.

## Prove it

- Rules in plain C# classes with Edit Mode tests; Play Mode tests only for what needs the running engine. While others need the editor, run only your own test classes.
- For what is seen: a capture from the player's camera, in the real scene.
- Multiplayer: try the change as host and as client, and send one wrong request that the host must refuse. The host checks every value from a client.
- Settings that designers tune live in ScriptableObjects.
