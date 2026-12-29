#!/usr/bin/env sh
# 单链接导出：python xxt_work.py --url "https://mooc1.chaoxing.com/mooc-ans/mooc2/work/view?..."
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
    PY=python3
else
    PY=python
fi
exec "$PY" xxt_work.py "$@"
