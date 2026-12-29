#!/usr/bin/env sh
# 汇总去重：把 out/ 里的 JSON 导出合并成一份总题库
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
    PY=python3
else
    PY=python
fi
exec "$PY" xxt_dedupe.py "$@"
