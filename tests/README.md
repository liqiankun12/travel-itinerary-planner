# 当前测试计划

更新日期：2026-12-07。前三轮已有构建、HTTP和浏览器回归记录，当前基础功能已分批人工验收。第四至六轮新增功能均未执行测试，不提前登记通过。

第四轮重点：三类地点、同日重复、兼容迁移、参考费用快照、旧保存链路。第五轮重点：规则推荐稳定性与解释、打卡持久化和边界、分类预算与去重。第六轮重点：拖动撤销、冲突定位、打印、390px、最终干净安装及遗留交通专项。

具体新用例见[扩展追踪表](../docs/03_项目管理/扩展需求任务测试追踪表.md)。现有脚本保留：smoke_http.py、stability_http.py、stability_browser.cjs、discovery_browser.cjs、iteration3_batches_browser.cjs、management_browser.cjs、seasons_browser.cjs、image_fallback_browser.cjs。

构建：在仓库根目录运行 npm --prefix frontend run build。HTTP：backend/.venv/Scripts/python.exe tests/stability_http.py。浏览器脚本依赖Playwright与Edge，PLAYWRIGHT_MODULE可指向已安装模块；自动测试使用临时数据库与独立端口，避免影响人工验收数据。执行后登记命令、日期、输出、证据及失败复测，不能以旧回归代替新功能专项。
