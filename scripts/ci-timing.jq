# jq -er -f scripts/ci-timing.jq < jobs.json
# Measure one completed workflow. Skips have no runner, even if timestamps exist.
def require(ok): if ok then . else error("Incomplete CI job data") end;
def seconds: fromdateiso8601;
def duration:
  if .conclusion == "skipped" then "dispensado"
  else "\(.end - .start) s" end;

def report:
  ["Unit","Contract","Integration","UI","E2E","Build and smoke"] as $heavy
  | require((.jobs | type == "array") and .total_count == (.jobs | length))
  | .jobs
  | require((map(.run_id) | unique | length) == 1 and
            all(.[]; (.run_id | type == "number") and .status == "completed"))
  | length as $count
  | INDEX(.name)
  | require(length == $count)
  | require(.Quality.conclusion == "success" and .["CI required"].conclusion == "success")
  | require((has("Scope") | not) or .Scope.conclusion == "success")
  | . as $jobs
  | (if all($heavy[]; $jobs[.].conclusion == "success") then "full"
     elif all($heavy[]; $jobs[.].conclusion == "skipped") then "docs"
     else error("Mixed CI scope") end) as $scope
  | require((keys - $heavy - ["Scope","Quality","CI required"]) as $delivery
            | ($delivery == ["delivery"] and .delivery.conclusion == "skipped") or
              ($scope == "full" and $delivery == ["delivery / publish","delivery / verify"]
               and all($delivery[]; $jobs[.].conclusion == "success")))
  | map_values(if .conclusion == "skipped" then .
               else .start = (.started_at | seconds) | .end = (.completed_at | seconds)
                    | require(.start <= .end) end)
  | [.[] | select(.conclusion == "success")] as $runs
  | ($runs | (map(.end) | max) - (map(.start) | min)) as $wall
  | ($runs | map(.end - .start) | add) as $runner
  | "CI \($scope) · duração \($wall) s · soma dos runners \($runner) s · Quality \(.Quality | duration) · UI \(.UI | duration) · E2E \(.E2E | duration)";

# Keep malformed input, including names and timestamps, out of job summaries.
try report catch error("Dados da execução de CI incompletos ou inválidos")
