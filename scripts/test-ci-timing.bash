#!/usr/bin/env bash
# Synthetic REST responses only. No GitHub credentials or network access.
set -euo pipefail

timing() { jq -er -f scripts/ci-timing.jq; }
expect() {
  local result
  result=$(timing <<< "$1")
  [[ $result == "$2" ]] || { echo "Unexpected CI duration: $result" >&2; exit 1; }
}
reject() {
  local result
  if result=$(timing <<< "$1" 2>&1) || [[ $result == *UNTRUSTED* ]]; then
    echo "Invalid job data accepted or reflected" >&2
    exit 1
  fi
}

full=$(jq -cn '
  def ts: (1767225600 + .) | todateiso8601;
  def job($name; $a; $b):
    {name:$name,run_id:123,status:"completed",conclusion:"success",
     started_at:($a|ts),completed_at:($b|ts)};
  [job("Scope";0;2),job("Quality";4;14),job("UI";4;20),job("E2E";4;15),
   job("Unit";4;9),job("Contract";4;12),job("Integration";4;11),
   job("Build and smoke";4;14),job("CI required";25;27),
   {name:"delivery",run_id:123,status:"completed",conclusion:"skipped"}]
  | {total_count:length,jobs:reverse}')
docs=$(jq '(.jobs[] | select(.name|IN("Scope","Quality","CI required")|not))
  |= (.conclusion="skipped" | .started_at=null | .completed_at=null)' <<< "$full")
legacy=$(jq 'del(.jobs[-1]) | .total_count -= 1' <<< "$full")
main=$(jq '.jobs[0] = (.jobs[1] | .name="delivery / publish"
      | .started_at="2026-01-01T00:00:30Z" | .completed_at="2026-01-01T00:00:35Z")
  | .jobs += [(.jobs[0] | .name="delivery / verify"
      | .started_at="2026-01-01T00:00:36Z" | .completed_at="2026-01-01T00:00:42Z")]
  | .total_count += 1' <<< "$full")

expect "$full" 'CI full · duração 27 s · soma dos runners 71 s · Quality 10 s · UI 16 s · E2E 11 s'
expect "$docs" 'CI docs · duração 27 s · soma dos runners 14 s · Quality 10 s · UI dispensado · E2E dispensado'
expect "$legacy" 'CI full · duração 23 s · soma dos runners 69 s · Quality 10 s · UI 16 s · E2E 11 s'
expect "$main" 'CI full · duração 42 s · soma dos runners 82 s · Quality 10 s · UI 16 s · E2E 11 s'

for change in '.total_count += 1' '.jobs[1].name="UNTRUSTED"' '.jobs[1].name="UI"' \
  '.jobs[1].run_id=999' '.jobs[1].status="in_progress"' '.jobs[1].conclusion="failure"' \
  '.jobs[3].conclusion="skipped"' '.jobs[3].started_at=null' '.jobs[3].started_at="UNTRUSTED"' \
  '.jobs[3].completed_at="2025-01-01T00:00:00Z"' 'del(.jobs[3]) | .total_count -= 1'; do
  reject "$(jq "$change" <<< "$full")"
done
reject "$(jq 'del(.jobs[-1]) | .total_count -= 1' <<< "$main")"
reject "$(jq '.jobs[1].conclusion="skipped"' <<< "$docs")"
reject "$(jq '.jobs[-1].conclusion="cancelled"' <<< "$docs")"
reject "$(jq '.jobs[0].conclusion="failure"' <<< "$main")"
echo "CI timing OK"
