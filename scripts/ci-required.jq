# GitHub can consider skipped checks successful. Verify their exact set here.
def passed: .result == "success" and .outputs.proof == "success";
def transport:
  ((.outputs.artifact // "") | test("^[0-9]+$")) and
  ((.outputs.checksum // "") | test("^[a-f0-9]{64}$"));

($event == "pull_request" or $event == "push") and
(keys == ["build","contract","e2e","integration","quality","ui","unit"]) and
(.quality | passed) and .quality.outputs.classified == "success" and
(if .quality.outputs.scope == "docs" then
   all(del(.quality)[]; .result == "skipped" and ((.outputs // {}) | all(.[]; . == "")))
 elif .quality.outputs.scope == "full" then
   all(.[]; passed) and ($event != "push" or (.build | transport))
 else false end)
