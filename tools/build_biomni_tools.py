"""Read the Biomni repository's own tool descriptions into a registry file.

Every entry here is copied from ``biomni/tool/tool_description/*.py`` in the
Biomni source tree. Nothing is written that is not in those files: a tool
with no description in the repository is left out rather than given one.
"""
import ast
import hashlib
import json
import os
import sys

SOURCE_REPO = "https://github.com/snap-stanford/Biomni"
CODE_LICENCE = "Apache-2.0"
DATA_NOTE = (
    "Tool descriptions are Apache-2.0 from the Biomni repository. The data "
    "each tool reaches for has its own licence, and the repository's own "
    "license_info.md marks several of them non-commercial (DisGeNET, "
    "DDInter, McPAS-TCR, miRDB among them). Check a tool's data source "
    "before any commercial use."
)


def read(folder):
    out = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py") or name == "__init__.py":
            continue
        tree = ast.parse(open(os.path.join(folder, name), encoding="utf-8").read())
        for node in tree.body:
            if not (isinstance(node, ast.Assign)
                    and isinstance(node.value, (ast.List, ast.Tuple))):
                continue
            try:
                value = ast.literal_eval(node.value)
            except Exception:                      # noqa: BLE001
                continue
            for entry in value:
                if not (isinstance(entry, dict)
                        and entry.get("name") and entry.get("description")):
                    continue
                out.append({
                    "name": entry["name"],
                    "module": name[:-3],
                    "description": entry["description"].strip(),
                    "required": [p.get("name") for p in entry.get("required_parameters", [])
                                 if isinstance(p, dict) and p.get("name")],
                    "optional": [p.get("name") for p in entry.get("optional_parameters", [])
                                 if isinstance(p, dict) and p.get("name")],
                })
    return out


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: build_biomni_tools.py <tool_description dir> <out.json>")
    folder, out_path = sys.argv[1], sys.argv[2]
    tools = read(folder)
    if not tools:
        raise SystemExit(f"no tool descriptions found under {folder}")
    names = [t["name"] for t in tools]
    if len(set(names)) != len(names):
        dupes = sorted({n for n in names if names.count(n) > 1})
        raise SystemExit(f"duplicate tool names in the source: {dupes}")
    payload = {
        "source_repo": SOURCE_REPO,
        "code_licence": CODE_LICENCE,
        "data_licence_note": DATA_NOTE,
        "read_from": "biomni/tool/tool_description/*.py",
        "count": len(tools),
        "digest": hashlib.sha256(
            json.dumps(tools, sort_keys=True).encode()).hexdigest()[:16],
        "tools": tools,
    }
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=False)
    print(f"{len(tools)} tools -> {out_path}")


if __name__ == "__main__":
    main()
