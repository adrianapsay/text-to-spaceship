"""Run every saved CubeSat sentence end to end (no structure check) under two set orders."""
import glob, json, os, subprocess, sys, time
names = []
for path in sorted(glob.glob('../v6/site/designs/[nt]*.json')):
    if 'fields' in path:
        continue
    page = json.load(open(path))
    if page['kind'] == 'cubesat':
        names.append((page['name'], page['statement']))
for seed in ('3', '11'):
    for name, statement in names:
        started = time.time()
        env = dict(os.environ, PYTHONHASHSEED=seed)
        out = subprocess.run([sys.executable, '-m', 't2s_v6.design', statement, '--name', 'det%s-%s' % (seed, name), '--no-structure'], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(seed, name, out.returncode, '%.0f s' % (time.time() - started), flush=True)
