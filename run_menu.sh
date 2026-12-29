#!/usr/bin/env sh
# 学习通题库交互式子菜单：选课程 → 选类型 → 选具体项
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
    PY=python3
else
    PY=python
fi
exec "$PY" xxt_menu.py "$@"
