#!/usr/bin/env bash
# A change to a module needs a higher manifest version, or no host runs -u
# and the change never reaches a database. Says what it found for every
# module, here or in the base. BASE_REF: the branch or commit to compare
# with (default origin/main).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
base="${BASE_REF:-origin/main}"
if [[ "$base" =~ ^0+$ ]]; then
  echo "The first push of this branch: nothing to compare with."; exit 0
fi
git rev-parse -q --verify "$base^{commit}" >/dev/null || { echo "$base is not a commit here."; exit 1; }
# What changed is counted from where this branch left the base, not from what the base did since.
since="$(git merge-base "$base" HEAD)" || { echo "$base and this branch have no commit in common."; exit 1; }

version() {
  python3 -c '
import ast, re, sys
version = ast.literal_eval(sys.stdin.read()).get("version", "none")
sys.exit(f"version {version} is not like 19.0.1.0.0") if not re.fullmatch(r"\d+\.0(\.\d+){3}", version) else print(version)'
}
manifests="$( (git ls-files --cached --others --exclude-standard; git ls-tree -r --name-only "$base") | grep -E '(^|/)__manifest__\.py$' | sort -u || true)"
[[ -n "$manifests" ]] || { echo "No module here or in $base."; exit 1; }

failed=0
while read -r file; do
  module="${file%/__manifest__.py}"
  if [[ "$module" == */* || "$module" == __manifest__.py ]]; then
    echo "$file: a module has to be a folder at the root."; failed=1; continue
  fi
  if [[ ! -f "$file" ]]; then echo "$module: removed."; continue; fi
  if ! new="$(version <"$file")"; then echo "$module: its manifest cannot be read."; failed=1; continue; fi
  if ! git cat-file -e "$base:$file" 2>/dev/null; then echo "$module: new at $new."; continue; fi
  if git diff --quiet "$since" -- "$module" && [[ -z "$(git ls-files --others --exclude-standard -- "$module")" ]]; then
    echo "$module: unchanged."; continue
  fi
  if ! old="$(git show "$base:$file" | version)"; then echo "$module: its manifest in $base cannot be read."; failed=1; continue; fi
  if python3 -c "import sys;a,b=(tuple(map(int,v.split('.'))) for v in sys.argv[1:]);sys.exit(b<=a)" "$old" "$new"; then
    echo "$module: $old -> $new."
  else
    echo "$module: changed but its version did not go up ($old -> $new)."; failed=1
  fi
done <<<"$manifests"
exit "$failed"
