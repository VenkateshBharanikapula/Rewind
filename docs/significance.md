# Significance

Score = base points + modifiers (cap 100) → INFO <10, LOW <25, MEDIUM <45, HIGH <70, CRITICAL ≥70.
Examples: app update 12 (LOW); new application 20 (LOW); new startup entry 40 (MEDIUM); new service 35, +15 if
auto-start (HIGH); driver change 35 (MEDIUM); DNS/gateway/proxy change 55 (HIGH); security setting 60 (HIGH).
Modifiers: auto-start +15, user-writable path +10, unsigned +15, SYSTEM +5, weakens a protection +15.
Every change stores `why` and `factors`. Language is deliberately neutral (“new startup component”,
“requires investigation”); Rewind never says “malware”.
