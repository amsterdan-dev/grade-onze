#!/bin/sh
set -eu
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cp -R src pyproject.toml "$temp"
cd "$temp"
export PYTHONPATH="$temp/src"
file=src/marketplace/modules/platform/domain/store.py
cp "$file" original
tests() {
  pytest -q -m 'not integration' src/marketplace/modules/platform/tests/test_edit_store.py
}
tests
for change in 's/self.revision + 1/self.revision/' 's/self.tag != expected/self.tag == expected/'; do
  sed "$change" original > "$file"
  ! cmp -s original "$file" || exit 1
  code=0
  tests > result 2>&1 || code=$?
  test "$code" = 1
  grep 'FAILED .*test_edit_store.py' result
done
