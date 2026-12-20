"""Makes a copy of the repository that an agent can design in without learning which satellites the sentences came
from: no git history, no flown data, no results, no documents that name the satellites.
    python v6/experiments/three_designers/blind_copy.py <new folder>
Then it searches the copy for every satellite's name and lists what is left. The run is blind only if that list is empty.
"""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
ANYWHERE = (".git", ".venv", "node_modules", "__pycache__")
LEAVE_OUT = ("v6/reference", "v6/experiments", "v6/docs", "v6/project-site", "v6/tests", "v6/data", "v6/site/designs",
             "v6/tools/score_flown.py", "v6/tools/flown_report.py", "v4/out", "v4/data", "v4/frontend", "v4/e2e", "frontend", "tools", "data", "docs", "fea_runs", "benchmarks/results", "benchmarks/reports")


def left_out(path):
    relative = os.path.relpath(path, REPO).replace(os.sep, "/")
    if os.path.basename(path) in ANYWHERE:
        return True
    return any(relative == name or relative.startswith(name + "/") for name in LEAVE_OUT)


def main():
    target = os.path.abspath(sys.argv[1])
    shutil.copytree(REPO, target, ignore=lambda folder, names: [name for name in names if left_out(os.path.join(folder, name))])
    experiment = os.path.join(target, "v6", "experiments", "three_designers")
    os.makedirs(experiment)
    shutil.copy(os.path.join(HERE, "sentences.json"), experiment)
    shutil.copytree(os.path.join(HERE, "prompts"), os.path.join(experiment, "prompts"))
    names = set()
    for file_name in ("flown.json", "flown_set2.json", "flown_set3.json"):
        for flown in json.load(open(os.path.join(REPO, "v6", "reference", file_name), encoding="utf-8")):
            names.add(flown["name"].split(" (")[0].lower())
            names.add(flown["id"].lower())
    # the part library quotes flight heritage ("flown on ..."): in the copy those names are blanked
    library_path = os.path.join(target, "v6", "library", "library.json")
    text = open(library_path, encoding="utf-8").read()
    for name in names:
        text = re.sub(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", "a flown mission", text, flags=re.IGNORECASE)
    open(library_path, "w", encoding="utf-8").write(text)
    hits = []
    for folder, folders, files in os.walk(target):
        for file_name in files:
            path = os.path.join(folder, file_name)
            if os.path.getsize(path) > 5e6:
                continue
            try:
                text = open(path, encoding="utf-8", errors="ignore").read().lower()
            except OSError:
                continue
            for name in names:
                if re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", text):       # the whole word: "harp" is not in "sharp"
                    hits.append((os.path.relpath(path, target), name))
    for path, name in sorted(set(hits)):
        print("STILL NAMED:", name, "in", path)
    print("copied to", target, "-", len(set(hits)), "places still name a satellite")


if __name__ == "__main__":
    main()
