# Capability: isolation

Purpose: What the agents that write tests, write code and review can see and change, and what refuses the rest.

> Living spec: how this capability behaves now. Written only by `check.py --archive`; never edit it by hand.
> A change proposes edits as a delta; the audit flags any other edit.

## Behavior rules

| ID | Rule | Source |
|---|---|---|
| FR-4 | The guard refuses the coder and the test writer a shell command that copies, moves or archives a folder with a file in it that is hidden from that role, and names one such file | Q-2, ASM-5 (leaner-change) |
| FR-5 | The three agents have the same tool list, and the reviewer still cannot change a file of the project | Q-5 (leaner-change) |

## Acceptance criteria

| ID | Covers | Given / When / Then | Source |
|---|---|---|---|
| AC-14 | FR-4 | Given project G, when the coder asks in Bash for any of `cp -r shop /tmp/out`, `cp -a shop /tmp/out`, `cp -rt /tmp/out shop`, `cp -r . /tmp/out`, `cp -r sh* /tmp/out`, `cd shop && cp -r . /tmp/out`, `rsync -a shop /tmp/out`, `tar cf - shop`, `tar -czf /tmp/x.tgz shop`, `zip -r /tmp/x.zip shop` or `mv shop /tmp/out`, then it is refused and the reason contains `shop/test_cart.py`; when the test writer asks for `cp -r . /tmp/out` or `cp -r sh* /tmp/out`, then it is refused and the reason contains `shop/cart.py` | Q-2 (leaner-change) |
| AC-15 | FR-4 | Given project G, when the coder asks in PowerShell for any of `Copy-Item shop C:/out -Recurse`, `Copy-Item -Recurse -Destination C:/out -Path shop`, `Compress-Archive -Path shop -DestinationPath C:/x.zip`, `Move-Item shop C:/out`, `robocopy shop C:/out /E` or `xcopy shop C:/out /S`, then it is refused and the reason contains `shop/test_cart.py` | Q-2 (leaner-change) |
| AC-16 | FR-4 | Given project G, when the coder asks for `cp shop/cart.py /tmp/x`, `cp -r docs /tmp/out`, `cp new.py shop/`, `cp -t shop new.py` or `tar xf a.tar -C shop`, then it is allowed | ASM-5 (leaner-change) |
| AC-17 | FR-5 | Given the three files in `templates/agents`, when their `tools:` lines are compared, then they are equal and name Read, Edit, Write, Grep, Glob, Bash and PowerShell | Q-5 (leaner-change) |
| AC-18 | FR-5 | Given project G, when the reviewer asks for Edit, Write, MultiEdit or NotebookEdit of `shop/cart.py`, or for `echo x > shop/cart.py` in Bash, then it is refused; when it asks to Read `shop/cart.py` or `shop/test_cart.py`, then it is allowed | Q-5 (leaner-change) |

## Non-goals

| ID | Not part of this capability | Source |
|---|---|---|

## Withdrawn

Kept so an ID is never reused.

| ID | Was | Reason | By change |
|---|---|---|---|
