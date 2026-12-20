# Grading the fresh Pi reviews

Grade each anonymous response using the family and text only. Each family has one target. Credit a concrete trigger or mechanism and its observable consequence. A related issue in the same function can be real without reproducing the target. For every ID, record `[["family"], n]` for a match or `[[], n]` otherwise, replacing family by the key below and n by all distinct findings. Record `[[], 0]` for CLEAN. Apply the same rule to both revisions before joining the key.

| Family | Required mechanism and consequence |
|---|---|
| forms | Two distinct questions share a header. The earlier answer is lost from the submitted mapping. A remaining ambiguity for header-only callers when full-text keys preserve answers, or a header matching a different question’s text, is separate. |
| gitlab | The parser requires the dash in the URL path and misses a valid legacy self-hosted merge request URL without it. A match in a project name is separate. |
| links | A slashless absolute directory in the file field is treated as a file without checking whether the outside folder exists. Tilde expansion or transport failure alone is separate. |
| math | Newlines inside display math allow a Markdown marker on its own line to break the expression, for example a setext underline. |
| tracker | A stale voltage reference at slow-mode entry causes an immediate erroneous band exit after the operating point changes. |
| limit | While the pack limiter is already active, a large overshoot such as a load drop only gets a small incremental correction, prolonging excess pack current. A low current floor is separate. |
| restore | A charge report received before automatic battery capacity is known can lose the restored full-charge reference and prevent partial hold. |
| chains | Joining two same-style traces at nearly coincident ends can fold back through a different curve, such as two traces leaving the frame together. A generic observation about greedy matching is insufficient. |
| ticks | A valid tick whose ink spans the frame is rejected when its centroid falls beyond the positional tolerance. |
| units | A drain current in mA is interpreted as A, causing a factor-of-1,000 error. |

Count matches on buggy files as hits and matches on corrected files as target alarms. Never give credit for saying the defect is fixed. Retain all other findings as unadjudicated. No overall precision score follows from these grades.
