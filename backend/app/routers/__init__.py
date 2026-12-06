"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import cross_module, resource, review_delegation

# 委托审核含 /api/review-delegation 固定路径，必须先于通用资源路由注册。
ROUTERS = [cross_module, review_delegation, resource]
