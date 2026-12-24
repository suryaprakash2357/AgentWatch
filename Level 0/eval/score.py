import json, os, yaml

root = os.path.dirname(os.path.dirname(__file__))
expected = yaml.safe_load(open(os.path.join(root, "eval", "expected.yaml")))

base_ok = 0
ours_ok = 0
total = len(expected)

print(f"{'scenario':<22} {'baseline':<10} {'ours':<10} expected")
print("-" * 65)

for scenario, truth in expected.items():
    b = json.load(open(os.path.join(root, "eval", f"base_{scenario}.json")))
    o = json.load(open(os.path.join(root, "eval", f"ours_{scenario}.json")))

    b_pass = (b["class"] == truth["class"] and b["agent"] == truth["agent"])
    o_pass = (o["class"] == truth["class"] and o["agent"] == truth["agent"])

    base_ok += b_pass
    ours_ok += o_pass

    exp_text = f"{truth['class']} @ {truth['agent']}"
    print(f"{scenario:<22} {'PASS' if b_pass else 'FAIL':<10} {'PASS' if o_pass else 'FAIL':<10} {exp_text}")

print("-" * 65)
print(f"{'TOTAL':<22} {base_ok}/{total:<8} {ours_ok}/{total}")
