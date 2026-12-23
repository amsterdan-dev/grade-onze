#!/bin/sh
set -eu
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cp -R src pyproject.toml "$temp"
cp scripts/expect_failure.py "$temp"
cd "$temp"
export PYTHONPATH="$temp/src"

# A collection failure or an unrelated exception is not proof of a detected mutation.
check_rule() {
  source_file=$1
  pattern=$2
  suite=$3
  pytest -q "$suite"
  cp "$source_file" original
  sed "$pattern" original > "$source_file"
  ! cmp -s original "$source_file" || exit 1
  code=0
  pytest -q --junitxml=report.xml "$suite" >result 2>&1 || code=$?
  test "$code" = 1
  python expect_failure.py "$4" "$5" || { cat result; exit 1; }
  cp original "$source_file"
}

platform=src/marketplace/modules/platform
owner=test_owner_renames_store_once_and_recovers_after_response_loss
check_rule "$platform/domain/store.py" 's/self.revision + 1/self.revision/' \
  "$platform/tests/test_edit_store.py" "$owner" 'AssertionError: assert Store'
check_rule "$platform/domain/store.py" 's/self.tag != expected/self.tag == expected/' \
  "$platform/tests/test_edit_store.py" "$owner" 'marketplace.modules.platform.domain.store.Outdated'

campaigns=src/marketplace/modules/campaigns
commerce=src/marketplace/modules/commerce
check_rule "$campaigns/domain/grid.py" 's/minimum - total/minimum - sum(counts.values())/' \
  "$campaigns/tests/test_grid.py" \
  test_b2_same_refund_affects_only_the_named_colour 'AssertionError: assert '
check_rule "$campaigns/domain/window.py" 's/now < deadline/now <= deadline/' \
  "$campaigns/tests/test_window.py" \
  test_deadline_excludes_the_last_instant_and_drops_unavailable_numbers 'Failed: DID NOT RAISE CampaignConflict'
check_rule "$commerce/domain/team_sales.py" 's/self.paid and not line.cancelled/self.paid/' \
  "$commerce/tests/test_team_sales.py" \
  test_b2_only_removing_the_white_shirt_defeats_the_minimum 'AssertionError: assert '

modules=src/marketplace/modules
check_rule "$modules/artwork/domain/proofs.py" 's/value != expected/value == expected/' \
  "$modules/artwork/tests/test_approval.py" \
  test_exactly_one_strong_precondition 'Failed: DID NOT RAISE StaleProof'
check_rule "$modules/inventory/domain/capacity.py" 's/per_hour > PER_HOUR/per_hour >= PER_HOUR/' \
  "$modules/inventory/tests/test_capacity.py" \
  test_hourly_load_is_always_rounded_up 'marketplace.modules.inventory.domain.capacity.CapacityConflict'
check_rule "$modules/production/domain/bench.py" 's/len(refs) == len(selected)/len(refs) >= len(selected)/' \
  "$modules/production/tests/test_cut.py" \
  test_a_batch_is_indivisible_and_a_station_cannot_start_the_same_piece_twice 'Failed: DID NOT RAISE Conflict'

check_rule "$modules/support/domain/case.py" 's/self.security and not verified/self.security and verified/' \
  "$modules/support/tests/test_case.py" \
  test_b4_agent_needs_identity_evidence_and_a_current_case 'Failed: DID NOT RAISE SupportDenied'
check_rule "$modules/fulfillment/domain/shipping.py" 's/body\["revision"\] == board/body["revision"] != board/' \
  "$modules/fulfillment/tests/test_shipping.py" \
  test_missing_shorts_not_an_entire_delivery 'marketplace.modules.fulfillment.domain.shipping.DeliveryConflict'
check_rule "$modules/payments/domain/payouts.py" 's/or not self.delivered/or self.delivered/' \
  "$modules/payments/tests/test_payouts.py" \
  test_release_only_after_delivery_and_never_twice 'assert 0 == 9500'
