# GitHub can consider skipped checks successful. Verify their exact set here.
def passed: .result == "success" and .outputs.proof == "success";
def transport:
  ((.outputs.artifact // "") | test("^[0-9]+$")) and
  ((.outputs.checksum // "") | test("^[a-f0-9]{64}$"));

($event == "pull_request" or $event == "push") and
(keys == ["build","contract","e2e","integration","quality","scope","ui","unit"]) and
(.scope | passed) and (.quality | passed) and
(.scope.outputs.mode == .quality.outputs.validated) and
(if .scope.outputs.mode == "docs" then
   all(del(.scope,.quality)[]; .result == "skipped" and ((.outputs // {}) | all(.[]; . == "")))
 elif .scope.outputs.mode == "full" then
   all(.[]; passed) and ($event != "push" or (.build | transport))
 else false end)
