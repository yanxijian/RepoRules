# Include cleaner (companion tool)

`find_transitive_includes.py` is a standalone, heuristic companion to the
mechanical `repo_rules.py` checker. It is **not** a RepoRules rule: it inspects
C++ source semantics, which is deliberately outside the mechanical checker's
scope.

## What it catches

`clang-tidy --checks=misc-include-cleaner` reports a header only when none of its
symbols are referenced. It misses the common Qt case where a type is used only
through a member pointer — `m_stack->setCurrentWidget(...)` needs QStackedWidget —
while the `.cpp`'s own header already provides that type transitively, so the
`.cpp`'s direct `#include <QStackedWidget>` is redundant.

This script approximates that case. For each Qt include in a `.cpp` it prints
three buckets:

| Bucket | Meaning |
| ------ | ------- |
| `keep` | The Qt type is referenced by name (`QTimer::singleShot`), so it is used directly. |
| `redundant` | The type is not referenced by name and is directly included by the transitive closure of the `.cpp`'s quoted `#include "..."` headers. Candidate for removal. |
| `review` | The type is not referenced by name and is not obviously provided transitively (e.g. base types such as `QWidget` that arrive through Qt's own includes). Decide by hand. |

## Usage

```bash
python find_transitive_includes.py src/host/shell_window_embed.cpp
```

It only looks at `Q`-prefixed Qt headers; `<cmath>`, `<vector>`, `<windows.h>`
and similar belong to clang-tidy or IWYU.

## Honest limits

- **Heuristic, not a gate.** The `review` bucket exists because the script does
  not resolve Qt's own transitive includes, and quoted-header resolution is
  best-effort (sibling and parent directory only). It can also be fooled by
  macros and umbrella headers.
- **Always rebuild and test after applying its output.** The compiler is the
  final arbiter; this tool only narrows the search.

For the full model ("include what you use", including the associated-header
rule), use Include What You Use (IWYU), which is heavier to configure for Qt.
