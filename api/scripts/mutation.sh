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
cp original "$file"

# Each run starts from a passing test and a clean module. Only pytest's
# assertion-failure code counts as evidence, never a collection error.
check_team_rule() {
  source_file=$1
  pattern=$2
  suite=$3
  pytest -q "$suite"
  cp "$source_file" original
  sed "$pattern" original > "$source_file"
  ! cmp -s original "$source_file" || exit 1
  code=0
  pytest -q "$suite" >result 2>&1 || code=$?
  test "$code" = 1
  grep -F "FAILED $suite" result
  cp original "$source_file"
}

campaigns=src/marketplace/modules/campaigns
commerce=src/marketplace/modules/commerce
check_team_rule "$campaigns/domain/grid.py" 's/minimum - total/minimum - sum(counts.values())/' \
  "$campaigns/tests/test_grid.py"
check_team_rule "$campaigns/domain/window.py" 's/now < deadline/now <= deadline/' \
  "$campaigns/tests/test_window.py"
check_team_rule "$commerce/domain/team_sales.py" 's/self.paid and not line.cancelled/self.paid/' \
  "$commerce/tests/test_team_sales.py"

modules=src/marketplace/modules
check_team_rule "$modules/artwork/domain/proofs.py" 's/value != expected/value == expected/' \
  "$modules/artwork/tests/test_approval.py"
check_team_rule "$modules/inventory/domain/capacity.py" 's/per_hour > PER_HOUR/per_hour >= PER_HOUR/' \
  "$modules/inventory/tests/test_capacity.py"
check_team_rule "$modules/production/domain/bench.py" 's/len(refs) == len(selected)/len(refs) >= len(selected)/' \
  "$modules/production/tests/test_cut.py"

check_team_rule "$modules/support/domain/case.py" 's/self.security and not verified/self.security and verified/' \
  "$modules/support/tests/test_case.py"
check_team_rule "$modules/fulfillment/domain/shipping.py" 's/body\["revision"\] == board/body["revision"] != board/' \
  "$modules/fulfillment/tests/test_shipping.py"
check_team_rule "$modules/payments/domain/payouts.py" 's/or not self.delivered/or self.delivered/' \
  "$modules/payments/tests/test_payouts.py"
