"""One T2S tool call from the command line, logged. This is the same service the MCP server calls, so a model driving
this file sees what a model on the MCP server sees.
    python tool.py <session folder> <tool name> '<json arguments>'
Appends the call and the full answer to <session folder>/transcript.jsonl and prints the answer.
A session folder that holds a file named `only_catalog` may call list_catalog and nothing else (designer C).
"""
import json
import os
import sys
import time


def main():
    folder = sys.argv[1]
    name = sys.argv[2]
    arguments = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    os.makedirs(folder, exist_ok=True)
    if os.path.exists(os.path.join(folder, "only_catalog")) and name != "list_catalog":
        print(json.dumps({"error": "this session may call list_catalog only"}))
        return
    from t2s_v6 import library
    library.install()
    from t2s_v4 import service
    started = time.time()
    answer = service.call(name, arguments, via="mcp", reason="agent pilot")
    seconds = round(time.time() - started, 2)
    with open(os.path.join(folder, "transcript.jsonl"), "a") as log:
        log.write(json.dumps({"tool": name, "arguments": arguments, "seconds": seconds, "answer": answer}, default=str) + "\n")
    text = json.dumps(answer, indent=1, default=str)
    limit = int(os.environ.get("SHOW", "6000"))
    print(text[:limit])
    if len(text) > limit:
        print("... %d more characters, all of it is in transcript.jsonl" % (len(text) - limit))


if __name__ == "__main__":
    main()
