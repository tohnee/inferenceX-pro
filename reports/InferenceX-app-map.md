# InferenceX-app 模块、路由与迁移地图

[返回主报告](InferenceX-app.md) · [逐文件检索](index/index.html)

以本地 Git HEAD 3aa13aded9b8636c8c1ef3594f8a75303415ee7f 为范围。统计 4143 个跟踪文件，使用 TypeScript 6.0.3 解析 3023 个 JS/TS 系列文件，出现语法诊断的文件 0 个。从非测试文件识别到 8981 个可解析的仓内直接引用文件对。共 121 个 App Router 路由处理文件、40 个数据库迁移、22 个 CI 工作流。

目录分组按特性拆分。跟踪总数含素材和配置，JS/TS 列含类型声明、脚本及生成代码，测试分类按文件名和 test/cypress 目录推断。统计静态 import、export from、字面量动态 import 和 require，含类型引用，仅解析相对路径、应用别名与本地 DB/常量包。每对来源与目标文件计一次，排除测试来源统计依赖。依赖数反映变更可能影响的直接调用方数量，条件加载、隐式路由、传递依赖和动态字符串无法据此还原。复算可用 `node reports/tools/app_modules.cjs InferenceX-app /path/to/dependency-workspace`，第三个参数为已安装锁定 TypeScript 的目录。

## 1. 引用最多的共享文件

|目标|直接引用文件数|
|---|---:|
|[packages/constants/src/index.ts](../InferenceX-app/packages/constants/src/index.ts)|265|
|[packages/app/src/lib/i18n/use-locale.ts](../InferenceX-app/packages/app/src/lib/i18n/use-locale.ts)|248|
|[packages/app/src/lib/analytics/analytics.ts](../InferenceX-app/packages/app/src/lib/analytics/analytics.ts)|245|
|[packages/app/src/lib/i18n/i18n.ts](../InferenceX-app/packages/app/src/lib/i18n/i18n.ts)|237|
|[packages/app/src/lib/shared/utils.ts](../InferenceX-app/packages/app/src/lib/shared/utils.ts)|197|
|[packages/app/src/lib/catalog/data-mappings.ts](../InferenceX-app/packages/app/src/lib/catalog/data-mappings.ts)|130|
|[packages/app/src/components/inference/types.ts](../InferenceX-app/packages/app/src/components/inference/types.ts)|109|
|[packages/app/src/components/ui/card.tsx](../InferenceX-app/packages/app/src/components/ui/card.tsx)|101|
|[packages/app/src/components/ui/button.tsx](../InferenceX-app/packages/app/src/components/ui/button.tsx)|100|
|[packages/app/src/lib/routing/dashboard-routes.ts](../InferenceX-app/packages/app/src/lib/routing/dashboard-routes.ts)|98|
|[packages/app/src/lib/cache/api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|76|
|[packages/db/src/connection.ts](../InferenceX-app/packages/db/src/connection.ts)|75|
|[packages/app/src/lib/api/api.ts](../InferenceX-app/packages/app/src/lib/api/api.ts)|73|
|[packages/app/src/lib/catalog/constants.ts](../InferenceX-app/packages/app/src/lib/catalog/constants.ts)|71|
|[packages/app/src/components/ui/heading.tsx](../InferenceX-app/packages/app/src/components/ui/heading.tsx)|70|
|[packages/app/src/lib/seo/social-metadata.ts](../InferenceX-app/packages/app/src/lib/seo/social-metadata.ts)|70|
|[packages/db/src/etl/db-utils.ts](../InferenceX-app/packages/db/src/etl/db-utils.ts)|63|
|[packages/app/src/components/seo/json-ld.tsx](../InferenceX-app/packages/app/src/components/seo/json-ld.tsx)|61|
|[packages/app/src/components/ui/empty-state.tsx](../InferenceX-app/packages/app/src/components/ui/empty-state.tsx)|61|
|[packages/app/src/components/ui/intent-prefetch-link.tsx](../InferenceX-app/packages/app/src/components/ui/intent-prefetch-link.tsx)|59|

## 2. 全部模块与主要依赖

|模块|跟踪|其他 JS/TS|测试 JS/TS|引用最多的三个外部模块与文件对数|
|---|---:|---:|---:|---|
|[.](../InferenceX-app/.)|18|0|0||
|[.claude](../InferenceX-app/.claude)|20|2|0||
|[.github](../InferenceX-app/.github)|27|0|0||
|[.vscode](../InferenceX-app/.vscode)|1|0|0||
|[docs](../InferenceX-app/docs)|46|0|0||
|[packages/app](../InferenceX-app/packages/app)|13|3|0|app/lib/routing (3)、app/cypress (1)、app/lib/runtime (1)|
|[packages/app/content](../InferenceX-app/packages/app/content)|106|0|0||
|[packages/app/cypress](../InferenceX-app/packages/app/cypress)|165|0|140||
|[packages/app/public](../InferenceX-app/packages/app/public)|696|0|0||
|[packages/app/scripts](../InferenceX-app/packages/app/scripts)|26|19|0|app/lib/testing (7)、app/components/video-benchmark (5)、app/lib/video (4)|
|[packages/app/src](../InferenceX-app/packages/app/src)|3|2|1|app/lib/routing (5)、app/lib/analytics (1)、app/lib/catalog (1)|
|[packages/app/src/app](../InferenceX-app/packages/app/src/app)|13|6|5|app/lib/routing (5)、app/lib/compare (4)、constants/src (4)|
|[packages/app/src/app/(dashboard)](../InferenceX-app/packages/app/src/app/%28dashboard%29)|61|61|0|app/lib/routing (36)、app/components/agentic-workload-explorer (30)、app/lib/agentic-workload-explorer (29)|
|[packages/app/src/app/(landing)](../InferenceX-app/packages/app/src/app/%28landing%29)|1|1|0|app/components/landing (1)、app/lib/i18n (1)、app/lib/routing (1)|
|[packages/app/src/app/about](../InferenceX-app/packages/app/src/app/about)|1|1|0|app/components/ui (5)、app/components/about (4)、app/components/seo (1)|
|[packages/app/src/app/api](../InferenceX-app/packages/app/src/app/api)|179|115|64|app/lib/views-api (99)、app/lib/cache (62)、db/proxytrace (60)|
|[packages/app/src/app/blog](../InferenceX-app/packages/app/src/app/blog)|5|5|0|app/lib/blog (4)、app/components/blog (3)、app/components/seo (2)|
|[packages/app/src/app/chips](../InferenceX-app/packages/app/src/app/chips)|2|2|0|app/lib/seo (3)、app/components/chips (2)、app/lib/i18n (2)|
|[packages/app/src/app/compare](../InferenceX-app/packages/app/src/app/compare)|6|6|0|app/lib/compare (20)、app/components/compare (6)、app/components/ui (5)|
|[packages/app/src/app/compare-per-dollar](../InferenceX-app/packages/app/src/app/compare-per-dollar)|8|8|0|app/lib/compare (24)、app/components/compare (5)、app/components/ui (5)|
|[packages/app/src/app/compare-precision](../InferenceX-app/packages/app/src/app/compare-precision)|7|7|0|app/lib/compare (16)、app/components/compare (5)、app/components/ui (5)|
|[packages/app/src/app/compare-spec-decode](../InferenceX-app/packages/app/src/app/compare-spec-decode)|7|7|0|app/lib/compare (17)、app/components/compare (5)、app/components/ui (5)|
|[packages/app/src/app/embed](../InferenceX-app/packages/app/src/app/embed)|2|2|0|app/components/embed (3)、app/lib/compare (1)|
|[packages/app/src/app/feed.xml](../InferenceX-app/packages/app/src/app/feed.xml)|2|1|1|app/lib/blog (1)、constants/src (1)|
|[packages/app/src/app/fonts](../InferenceX-app/packages/app/src/app/fonts)|12|0|0||
|[packages/app/src/app/glossary](../InferenceX-app/packages/app/src/app/glossary)|2|2|0|app/components/ui (9)、app/lib/content (3)、app/lib/seo (3)|
|[packages/app/src/app/hardware](../InferenceX-app/packages/app/src/app/hardware)|3|3|0|app/lib/hardware (4)、app/lib/blog (3)、app/components/hardware (2)|
|[packages/app/src/app/infx](../InferenceX-app/packages/app/src/app/infx)|8|8|0|app/components/datasets (9)、app/lib/i18n (8)、app/lib/routing (8)|
|[packages/app/src/app/land-acknowledgement](../InferenceX-app/packages/app/src/app/land-acknowledgement)|1|1|0|app/components/ui (2)、app/lib/i18n (1)、app/lib/seo (1)|
|[packages/app/src/app/llms-full.txt](../InferenceX-app/packages/app/src/app/llms-full.txt)|1|1|0|app/lib/blog (1)、app/lib/hardware (1)、constants/src (1)|
|[packages/app/src/app/llms.txt](../InferenceX-app/packages/app/src/app/llms.txt)|1|1|0|app/lib/routing (3)、app/lib/blog (1)、app/lib/catalog (1)|
|[packages/app/src/app/model](../InferenceX-app/packages/app/src/app/model)|5|5|0|app/lib/catalog (6)、app/components/model (3)、app/app/blog (2)|
|[packages/app/src/app/overview](../InferenceX-app/packages/app/src/app/overview)|2|2|0|app/components/nudges (1)、app/lib/overview (1)|
|[packages/app/src/app/pwx](../InferenceX-app/packages/app/src/app/pwx)|1|1|0|app/components/powerx (2)、app/components/tutorial (2)、app/components/seo (1)|
|[packages/app/src/app/quotes](../InferenceX-app/packages/app/src/app/quotes)|1|1|0|app/components/quotes (1)、app/lib/i18n (1)、app/lib/seo (1)|
|[packages/app/src/app/rankings](../InferenceX-app/packages/app/src/app/rankings)|2|2|0|app/lib/live-seo (4)、app/components/ui (3)、app/lib/seo (3)|
|[packages/app/src/app/run](../InferenceX-app/packages/app/src/app/run)|2|2|0|app/lib/live-seo (5)、app/components/ui (3)、app/lib/seo (3)|
|[packages/app/src/app/ubx](../InferenceX-app/packages/app/src/app/ubx)|4|4|0|app/components/ubenchx (3)、app/lib/i18n (3)、constants/src (3)|
|[packages/app/src/app/vgx](../InferenceX-app/packages/app/src/app/vgx)|1|1|0|app/components/tutorial (2)、app/lib/video (2)、app/components/seo (1)|
|[packages/app/src/app/whitepaper](../InferenceX-app/packages/app/src/app/whitepaper)|2|2|0|app/components/whitepaper (2)、app/lib/content (2)|
|[packages/app/src/app/zh](../InferenceX-app/packages/app/src/app/zh)|131|131|0|app/lib/compare (72)、app/lib/routing (55)、app/lib/i18n (40)|
|[packages/app/src/components](../InferenceX-app/packages/app/src/components)|1|1|0|app/lib/routing (2)、app/lib/runtime (1)|
|[packages/app/src/components/about](../InferenceX-app/packages/app/src/components/about)|9|6|3|app/components/ui (4)、constants/src (3)、app/lib/analytics (2)|
|[packages/app/src/components/agentic-workload-explorer](../InferenceX-app/packages/app/src/components/agentic-workload-explorer)|106|59|47|app/components/ui (167)、app/lib/agentic-workload-explorer (95)、app/hooks (67)|
|[packages/app/src/components/ai-chart](../InferenceX-app/packages/app/src/components/ai-chart)|7|5|2|app/components/ui (12)、app/lib/d3-chart (5)、app/lib/i18n (4)|
|[packages/app/src/components/analytics](../InferenceX-app/packages/app/src/components/analytics)|4|2|2|app/lib/analytics (1)|
|[packages/app/src/components/api-documentation](../InferenceX-app/packages/app/src/components/api-documentation)|2|2|0|app/components/ui (4)、app/lib/api (3)、app/components/seo (1)|
|[packages/app/src/components/blog](../InferenceX-app/packages/app/src/components/blog)|31|25|6|app/components/ui (29)、app/lib/blog (14)、app/lib/analytics (11)|
|[packages/app/src/components/calculator](../InferenceX-app/packages/app/src/components/calculator)|52|32|20|app/components/ui (142)、app/lib/catalog (39)、app/hooks (27)|
|[packages/app/src/components/catalog](../InferenceX-app/packages/app/src/components/catalog)|2|1|1|app/components/ui (1)、app/lib/analytics (1)、app/lib/i18n (1)|
|[packages/app/src/components/chips](../InferenceX-app/packages/app/src/components/chips)|2|1|1|app/components/ui (5)、app/lib/catalog (3)、app/lib/content (2)|
|[packages/app/src/components/collectivex](../InferenceX-app/packages/app/src/components/collectivex)|15|10|5|app/components/ui (20)、app/lib/i18n (7)、app/lib/d3-chart (5)|
|[packages/app/src/components/compare](../InferenceX-app/packages/app/src/components/compare)|13|9|4|app/components/ui (9)、app/lib/analytics (5)、app/lib/compare (3)|
|[packages/app/src/components/csgo](../InferenceX-app/packages/app/src/components/csgo)|3|2|0||
|[packages/app/src/components/dashboard](../InferenceX-app/packages/app/src/components/dashboard)|3|2|1|app/lib/routing (8)、app/components/ui (3)、app/providers (2)|
|[packages/app/src/components/datasets](../InferenceX-app/packages/app/src/components/datasets)|29|21|8|app/components/ui (41)、app/lib/i18n (12)、app/lib/routing (10)|
|[packages/app/src/components/doom](../InferenceX-app/packages/app/src/components/doom)|3|2|0||
|[packages/app/src/components/effects](../InferenceX-app/packages/app/src/components/effects)|4|3|1|app/components/csgo (1)、app/components/doom (1)、app/components/excalidraw (1)|
|[packages/app/src/components/embed](../InferenceX-app/packages/app/src/components/embed)|5|4|1|app/lib/embed (3)、app/lib/compare (2)、app/components/model (1)|
|[packages/app/src/components/errors](../InferenceX-app/packages/app/src/components/errors)|1|1|0|app/components/ui (3)、app/lib/analytics (1)、app/lib/i18n (1)|
|[packages/app/src/components/evaluation](../InferenceX-app/packages/app/src/components/evaluation)|17|11|6|app/components/ui (29)、app/lib/d3-chart (10)、app/hooks (9)|
|[packages/app/src/components/excalidraw](../InferenceX-app/packages/app/src/components/excalidraw)|4|3|0|app/lib/i18n (1)|
|[packages/app/src/components/favorites](../InferenceX-app/packages/app/src/components/favorites)|2|1|1|app/lib/api (1)、app/lib/catalog (1)|
|[packages/app/src/components/feedback-viewer](../InferenceX-app/packages/app/src/components/feedback-viewer)|1|1|0|app/components/ui (5)、app/hooks (1)、app/lib/analytics (1)|
|[packages/app/src/components/footer](../InferenceX-app/packages/app/src/components/footer)|3|2|1|app/lib/analytics (4)、app/components/ui (3)、app/lib/github (2)|
|[packages/app/src/components/glossary](../InferenceX-app/packages/app/src/components/glossary)|2|2|0|app/components/ui (4)、app/components/blog (2)、app/lib/analytics (2)|
|[packages/app/src/components/gpu-power](../InferenceX-app/packages/app/src/components/gpu-power)|16|9|7|app/components/ui (4)、app/lib/d3-chart (4)、app/lib/i18n (3)|
|[packages/app/src/components/gpu-specs](../InferenceX-app/packages/app/src/components/gpu-specs)|7|5|2|app/components/ui (14)、app/lib/d3-chart (9)、app/lib/analytics (7)|
|[packages/app/src/components/gta](../InferenceX-app/packages/app/src/components/gta)|18|16|0|app/lib/i18n (2)、app/components/ui (1)、app/lib/analytics (1)|
|[packages/app/src/components/halo](../InferenceX-app/packages/app/src/components/halo)|6|5|0|app/lib/i18n (2)、app/components/effects (1)、app/lib/analytics (1)|
|[packages/app/src/components/hardware](../InferenceX-app/packages/app/src/components/hardware)|5|4|1|app/components/ui (7)、app/lib/hardware (7)、app/components/blog (6)|
|[packages/app/src/components/header](../InferenceX-app/packages/app/src/components/header)|7|5|2|app/lib/analytics (7)、app/components/ui (5)、app/lib/routing (4)|
|[packages/app/src/components/inference](../InferenceX-app/packages/app/src/components/inference)|315|182|132|app/components/ui (178)、app/lib/i18n (98)、app/hooks (84)|
|[packages/app/src/components/landing](../InferenceX-app/packages/app/src/components/landing)|5|5|0|app/lib/analytics (8)、app/components/ui (6)、app/lib/i18n (3)|
|[packages/app/src/components/latest-image](../InferenceX-app/packages/app/src/components/latest-image)|6|4|2|app/components/ui (15)、app/hooks (4)、app/lib/api (3)|
|[packages/app/src/components/live-seo](../InferenceX-app/packages/app/src/components/live-seo)|3|3|0|app/components/ui (5)、app/lib/live-seo (5)、app/lib/catalog (1)|
|[packages/app/src/components/minecraft](../InferenceX-app/packages/app/src/components/minecraft)|30|28|0|app/components/effects (2)、app/lib/analytics (2)、app/lib/i18n (2)|
|[packages/app/src/components/model](../InferenceX-app/packages/app/src/components/model)|8|7|1|app/components/ui (8)、app/lib/routing (6)、app/lib/catalog (5)|
|[packages/app/src/components/motion](../InferenceX-app/packages/app/src/components/motion)|5|3|2|app/components/ui (2)、app/lib/shared (1)|
|[packages/app/src/components/nudges](../InferenceX-app/packages/app/src/components/nudges)|3|2|1|app/lib/nudges (7)、app/components/ui (5)、app/lib/i18n (3)|
|[packages/app/src/components/operatorx](../InferenceX-app/packages/app/src/components/operatorx)|30|26|4|app/components/ui (38)、db/operatorx (19)、app/lib/i18n (16)|
|[packages/app/src/components/orange-chicken](../InferenceX-app/packages/app/src/components/orange-chicken)|2|1|0|app/lib/d3-chart (2)、app/lib/embed (1)、app/lib/i18n (1)|
|[packages/app/src/components/overview](../InferenceX-app/packages/app/src/components/overview)|18|13|5|app/components/ui (18)、app/lib/overview (17)、app/lib/analytics (9)|
|[packages/app/src/components/powerx](../InferenceX-app/packages/app/src/components/powerx)|22|17|5|app/lib/powerx (16)、app/components/tutorial (10)、app/lib/analytics (8)|
|[packages/app/src/components/quotes](../InferenceX-app/packages/app/src/components/quotes)|10|7|3|app/components/ui (3)、app/lib/i18n (3)、app/lib/analytics (1)|
|[packages/app/src/components/reliability](../InferenceX-app/packages/app/src/components/reliability)|6|3|2|app/lib/api (2)|
|[packages/app/src/components/seo](../InferenceX-app/packages/app/src/components/seo)|2|1|1||
|[packages/app/src/components/submissions](../InferenceX-app/packages/app/src/components/submissions)|7|4|3|app/components/ui (20)、app/lib/i18n (5)、app/lib/analytics (3)|
|[packages/app/src/components/trends](../InferenceX-app/packages/app/src/components/trends)|19|16|3|app/components/ui (27)、app/components/inference (18)、app/lib/d3-chart (11)|
|[packages/app/src/components/tutorial](../InferenceX-app/packages/app/src/components/tutorial)|5|5|0|app/lib/i18n (4)、app/components/blog (3)、app/lib/shared (3)|
|[packages/app/src/components/ubenchx](../InferenceX-app/packages/app/src/components/ubenchx)|22|16|3|app/components/ui (34)、app/lib/i18n (8)、app/lib/analytics (6)|
|[packages/app/src/components/ui](../InferenceX-app/packages/app/src/components/ui)|116|83|32|app/lib/shared (64)、app/lib/i18n (38)、app/lib/analytics (29)|
|[packages/app/src/components/video-benchmark](../InferenceX-app/packages/app/src/components/video-benchmark)|118|59|33|app/components/ui (51)、app/lib/i18n (11)、app/lib/analytics (10)|
|[packages/app/src/components/whitepaper](../InferenceX-app/packages/app/src/components/whitepaper)|4|3|1|app/components/ui (14)、app/lib/shared (3)、app/components/seo (2)|
|[packages/app/src/components/zh](../InferenceX-app/packages/app/src/components/zh)|1|1|0||
|[packages/app/src/hooks](../InferenceX-app/packages/app/src/hooks)|86|60|26|app/lib/api (26)、app/lib/d3-chart (10)、app/lib/charts (6)|
|[packages/app/src/lib](../InferenceX-app/packages/app/src/lib)|1|0|1||
|[packages/app/src/lib/agentic-workload-explorer](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer)|23|21|2|db/proxytrace (7)、app/lib/i18n (5)、app/lib/routing (1)|
|[packages/app/src/lib/agentx](../InferenceX-app/packages/app/src/lib/agentx)|15|9|6|app/lib/i18n (3)、db/queries (3)、app/lib/cache (2)|
|[packages/app/src/lib/ai-chart](../InferenceX-app/packages/app/src/lib/ai-chart)|1|1|0|app/components/ai-chart (1)|
|[packages/app/src/lib/analytics](../InferenceX-app/packages/app/src/lib/analytics)|27|14|13|app/lib/api (2)、app/lib/i18n (1)、app/lib/routing (1)|
|[packages/app/src/lib/api](../InferenceX-app/packages/app/src/lib/api)|23|13|9|app/lib/views-api (15)、constants/src (3)、db/queries (3)|
|[packages/app/src/lib/benchmarks](../InferenceX-app/packages/app/src/lib/benchmarks)|51|27|24|constants/src (13)、app/lib/api (8)、app/lib/catalog (8)|
|[packages/app/src/lib/blog](../InferenceX-app/packages/app/src/lib/blog)|16|7|7|app/lib/i18n (2)、app/components/blog (1)、constants/src (1)|
|[packages/app/src/lib/cache](../InferenceX-app/packages/app/src/lib/cache)|7|3|4|app/lib/api (1)、db/src (1)|
|[packages/app/src/lib/calculator](../InferenceX-app/packages/app/src/lib/calculator)|11|6|5|app/components/inference (3)、app/components/calculator (2)、app/lib/catalog (2)|
|[packages/app/src/lib/catalog](../InferenceX-app/packages/app/src/lib/catalog)|27|14|12|constants/src (7)、app/lib/compare (4)、app/lib/i18n (2)|
|[packages/app/src/lib/charts](../InferenceX-app/packages/app/src/lib/charts)|13|8|5|constants/src (4)、app/components/inference (3)、app/lib/catalog (2)|
|[packages/app/src/lib/compare](../InferenceX-app/packages/app/src/lib/compare)|40|23|17|app/lib/seo (14)、constants/src (14)、app/lib/catalog (7)|
|[packages/app/src/lib/compare-og-fonts](../InferenceX-app/packages/app/src/lib/compare-og-fonts)|4|0|0||
|[packages/app/src/lib/content](../InferenceX-app/packages/app/src/lib/content)|9|6|3|app/lib/calculator (1)、app/lib/i18n (1)、app/lib/seo (1)|
|[packages/app/src/lib/d3-chart](../InferenceX-app/packages/app/src/lib/d3-chart)|85|50|35|app/hooks (5)、app/lib/charts (4)、app/lib/runtime (2)|
|[packages/app/src/lib/embed](../InferenceX-app/packages/app/src/lib/embed)|4|2|2|app/lib/catalog (2)、app/lib/compare (2)、app/components/inference (1)|
|[packages/app/src/lib/evaluation](../InferenceX-app/packages/app/src/lib/evaluation)|5|3|2|db/etl (2)、app/lib/github (1)、constants/src (1)|
|[packages/app/src/lib/export](../InferenceX-app/packages/app/src/lib/export)|9|5|4|app/components/inference (6)、app/lib/d3-chart (3)、app/lib/submissions (1)|
|[packages/app/src/lib/fixtures](../InferenceX-app/packages/app/src/lib/fixtures)|1|0|0||
|[packages/app/src/lib/github](../InferenceX-app/packages/app/src/lib/github)|8|5|3|constants/src (2)|
|[packages/app/src/lib/hardware](../InferenceX-app/packages/app/src/lib/hardware)|6|3|3|app/lib/i18n (2)、constants/src (2)、app/lib/blog (1)|
|[packages/app/src/lib/i18n](../InferenceX-app/packages/app/src/lib/i18n)|7|3|3|app/lib/routing (1)、constants/src (1)|
|[packages/app/src/lib/live-seo](../InferenceX-app/packages/app/src/lib/live-seo)|10|6|4|app/lib/catalog (5)、app/lib/seo (4)、app/lib/compare (3)|
|[packages/app/src/lib/nudges](../InferenceX-app/packages/app/src/lib/nudges)|12|7|5|app/components/ui (3)、app/lib/routing (2)、app/hooks (1)|
|[packages/app/src/lib/operatorx](../InferenceX-app/packages/app/src/lib/operatorx)|14|8|6|db/operatorx (14)、app/components/operatorx (3)、db/queries (2)|
|[packages/app/src/lib/overview](../InferenceX-app/packages/app/src/lib/overview)|15|7|8|app/lib/catalog (6)、app/lib/benchmarks (5)、constants/src (3)|
|[packages/app/src/lib/power](../InferenceX-app/packages/app/src/lib/power)|91|74|15|app/components/inference (7)、app/lib/benchmarks (3)、app/lib/catalog (3)|
|[packages/app/src/lib/powerx](../InferenceX-app/packages/app/src/lib/powerx)|12|9|3|app/lib/power (3)、app/lib/i18n (2)、app/lib/routing (2)|
|[packages/app/src/lib/prefetch](../InferenceX-app/packages/app/src/lib/prefetch)|8|5|3|app/lib/routing (13)、app/hooks (9)、app/components/calculator (4)|
|[packages/app/src/lib/reproduce](../InferenceX-app/packages/app/src/lib/reproduce)|6|4|2|app/components/inference (2)、db/queries (2)、app/components/latest-image (1)|
|[packages/app/src/lib/routing](../InferenceX-app/packages/app/src/lib/routing)|42|22|20|app/lib/catalog (5)、app/lib/compare (4)、app/lib/i18n (3)|
|[packages/app/src/lib/runtime](../InferenceX-app/packages/app/src/lib/runtime)|12|5|7|app/lib/analytics (1)、constants/src (1)|
|[packages/app/src/lib/seo](../InferenceX-app/packages/app/src/lib/seo)|12|6|6|constants/src (2)、app/lib/catalog (1)、app/lib/compare (1)|
|[packages/app/src/lib/shared](../InferenceX-app/packages/app/src/lib/shared)|5|4|1|app/components/inference (1)、app/lib/catalog (1)、app/lib/i18n (1)|
|[packages/app/src/lib/site-search](../InferenceX-app/packages/app/src/lib/site-search)|9|6|3|app/lib/routing (2)、app/lib/i18n (1)、constants/src (1)|
|[packages/app/src/lib/submissions](../InferenceX-app/packages/app/src/lib/submissions)|1|1|0|db/queries (1)|
|[packages/app/src/lib/testing](../InferenceX-app/packages/app/src/lib/testing)|16|9|7|constants/src (1)|
|[packages/app/src/lib/themes](../InferenceX-app/packages/app/src/lib/themes)|3|2|1|app/lib/embed (1)|
|[packages/app/src/lib/tutorial](../InferenceX-app/packages/app/src/lib/tutorial)|1|1|0|app/lib/i18n (1)、app/lib/routing (1)、constants/src (1)|
|[packages/app/src/lib/ui](../InferenceX-app/packages/app/src/lib/ui)|2|1|1||
|[packages/app/src/lib/video](../InferenceX-app/packages/app/src/lib/video)|27|16|11|app/components/video-benchmark (44)、constants/src (3)、app/app/api (1)|
|[packages/app/src/lib/views-api](../InferenceX-app/packages/app/src/lib/views-api)|37|29|8|app/lib/api (51)、app/components/inference (23)、app/lib/catalog (11)|
|[packages/app/src/providers](../InferenceX-app/packages/app/src/providers)|13|5|8|app/lib/benchmarks (10)、app/lib/routing (9)、app/lib/analytics (8)|
|[packages/app/src/test](../InferenceX-app/packages/app/src/test)|10|0|10||
|[packages/app/src/types](../InferenceX-app/packages/app/src/types)|1|1|0||
|[packages/constants](../InferenceX-app/packages/constants)|2|0|0||
|[packages/constants/src](../InferenceX-app/packages/constants/src)|22|15|7||
|[packages/db](../InferenceX-app/packages/db)|2|0|0||
|[packages/db/migrations](../InferenceX-app/packages/db/migrations)|29|0|0||
|[packages/db/migrations-collectivex](../InferenceX-app/packages/db/migrations-collectivex)|7|0|0||
|[packages/db/migrations-operatorx](../InferenceX-app/packages/db/migrations-operatorx)|4|0|0||
|[packages/db/scripts](../InferenceX-app/packages/db/scripts)|4|2|0|db/src (1)、db/etl (1)、db/lib (1)|
|[packages/db/src](../InferenceX-app/packages/db/src)|51|42|9|db/etl (119)、db/lib (73)、db/queries (13)|
|[packages/db/src/collectivex](../InferenceX-app/packages/db/src/collectivex)|11|7|4|db/queries (1)|
|[packages/db/src/etl](../InferenceX-app/packages/db/src/etl)|142|69|61|db/lib (10)、constants/src (9)、db/queries (6)|
|[packages/db/src/lib](../InferenceX-app/packages/db/src/lib)|71|40|31|db/etl (47)、db/src (6)、db/queries (4)|
|[packages/db/src/operatorx](../InferenceX-app/packages/db/src/operatorx)|13|10|3|constants/src (1)|
|[packages/db/src/power-series](../InferenceX-app/packages/db/src/power-series)|4|3|1|db/queries (3)、db/lib (2)、db/etl (1)|
|[packages/db/src/proxytrace](../InferenceX-app/packages/db/src/proxytrace)|23|23|0|db/src (1)|
|[packages/db/src/queries](../InferenceX-app/packages/db/src/queries)|63|32|31|db/src (32)、db/etl (28)、db/lib (15)|
|[packages/mcp](../InferenceX-app/packages/mcp)|3|0|0||
|[packages/mcp/src](../InferenceX-app/packages/mcp/src)|4|3|1|constants/src (1)、db/src (1)|
|[packages/skills](../InferenceX-app/packages/skills)|3|0|0||
|[packages/skills/bin](../InferenceX-app/packages/skills/bin)|1|1|0|skills/skills/inferencex-api (4)|
|[packages/skills/maintainer](../InferenceX-app/packages/skills/maintainer)|2|0|0||
|[packages/skills/scripts](../InferenceX-app/packages/skills/scripts)|5|4|0|skills/skills/inferencex-api (2)|
|[packages/skills/skills/inferencex](../InferenceX-app/packages/skills/skills/inferencex)|2|0|0||
|[packages/skills/skills/inferencex-api](../InferenceX-app/packages/skills/skills/inferencex-api)|43|26|0||
|[packages/skills/skills/inferencex-pr-improvements](../InferenceX-app/packages/skills/skills/inferencex-pr-improvements)|4|1|0|skills/skills/inferencex-api (1)|
|[packages/skills/skills/inferencex-to-chart](../InferenceX-app/packages/skills/skills/inferencex-to-chart)|2|0|0||
|[packages/skills/skills/inferencex-to-table](../InferenceX-app/packages/skills/skills/inferencex-to-table)|2|0|0||
|[packages/skills/test](../InferenceX-app/packages/skills/test)|53|0|48||
|[patches](../InferenceX-app/patches)|1|0|0||
|[scripts](../InferenceX-app/scripts)|1|1|0||

## 3. 全部路由处理文件

保留动态路径段，路径由目录推导，未展开重写规则、重定向和可用方法。末列按源码首次引用顺序展示最多三个仓内依赖，完整依赖需打开入口。

|路径与实现|直接仓内依赖数|首批依赖|
|---|---:|---|
|[/api/gpu-metrics](../InferenceX-app/packages/app/src/app/api/gpu-metrics/route.ts)|8|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[gpu-metrics.ts](../InferenceX-app/packages/db/src/queries/gpu-metrics.ts)、[gpu-power-series.ts](../InferenceX-app/packages/db/src/queries/gpu-power-series.ts)|
|[/api/openapi.json](../InferenceX-app/packages/app/src/app/api/openapi.json/route.ts)|1|[api-documentation.ts](../InferenceX-app/packages/app/src/lib/api/api-documentation.ts)|
|[/api/unofficial-run](../InferenceX-app/packages/app/src/app/api/unofficial-run/route.ts)|12|[tpu-normalization.ts](../InferenceX-app/packages/db/src/etl/tpu-normalization.ts)、[benchmark-mapper.ts](../InferenceX-app/packages/db/src/etl/benchmark-mapper.ts)、[eval-mapper.ts](../InferenceX-app/packages/db/src/etl/eval-mapper.ts)|
|[/api/v1/agentic-aggregates](../InferenceX-app/packages/app/src/app/api/v1/agentic-aggregates/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[agentic-aggregates.ts](../InferenceX-app/packages/db/src/queries/agentic-aggregates.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/agentic-workload-explorer/cache/heatmap](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/cache/heatmap/route.ts)|3|[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)、[request.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/request.ts)|
|[/api/v1/agentic-workload-explorer/cache](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/cache/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/costs](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/costs/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/errors](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/errors/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/fast-mode](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/fast-mode/route.ts)|5|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/graphs](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/graphs/route.ts)|6|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/harnesses](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/harnesses/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[harnesses.ts](../InferenceX-app/packages/db/src/proxytrace/harnesses.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/latency](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/latency/route.ts)|5|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/models](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/models/route.ts)|6|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)|
|[/api/v1/agentic-workload-explorer/overview](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/overview/route.ts)|6|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)|
|[/api/v1/agentic-workload-explorer/platform](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/platform/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/proxy-health](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/proxy-health/route.ts)|6|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/requests/\[id\]/hash-ids](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/requests/%5Bid%5D/hash-ids/route.ts)|2|[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/rps](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/rps/route.ts)|3|[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)、[request.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/request.ts)|
|[/api/v1/agentic-workload-explorer/session-insights](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/session-insights/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/session-reuse](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/session-reuse/route.ts)|4|[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[session-reuse.ts](../InferenceX-app/packages/db/src/proxytrace/shared/session-reuse.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/sessions/\[id\]/hash-stats](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/sessions/%5Bid%5D/hash-stats/route.ts)|3|[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)、[hash-metrics.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/hash-metrics.ts)|
|[/api/v1/agentic-workload-explorer/sessions/\[id\]](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/sessions/%5Bid%5D/route.ts)|4|[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)、[request.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/request.ts)|
|[/api/v1/agentic-workload-explorer/sessions/\[id\]/stats](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/sessions/%5Bid%5D/stats/route.ts)|2|[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/sessions](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/sessions/route.ts)|4|[harness.ts](../InferenceX-app/packages/db/src/proxytrace/shared/harness.ts)、[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/streaming](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/streaming/route.ts)|5|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/tool-analytics](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/tool-analytics/route.ts)|4|[harness.ts](../InferenceX-app/packages/db/src/proxytrace/shared/harness.ts)、[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)|
|[/api/v1/agentic-workload-explorer/tool-analytics/sequences](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/tool-analytics/sequences/route.ts)|5|[harness.ts](../InferenceX-app/packages/db/src/proxytrace/shared/harness.ts)、[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[operations.ts](../InferenceX-app/packages/db/src/proxytrace/operations.ts)|
|[/api/v1/agentic-workload-explorer/traffic](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/traffic/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/trends/harness-versions](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/trends/harness-versions/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[trends.ts](../InferenceX-app/packages/db/src/proxytrace/trends.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/agentic-workload-explorer/trends](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/trends/route.ts)|6|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[trends.ts](../InferenceX-app/packages/db/src/proxytrace/trends.ts)|
|[/api/v1/agentic-workload-explorer/web-search](../InferenceX-app/packages/app/src/app/api/v1/agentic-workload-explorer/web-search/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/proxytrace/connection.ts)、[stats.ts](../InferenceX-app/packages/db/src/proxytrace/stats.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts)|
|[/api/v1/availability/compact](../InferenceX-app/packages/app/src/app/api/v1/availability/compact/route.ts)|5|[api.ts](../InferenceX-app/packages/app/src/lib/api/api.ts)、[cached-read-route.ts](../InferenceX-app/packages/app/src/lib/api/cached-read-route.ts)、[compact-availability.ts](../InferenceX-app/packages/app/src/lib/benchmarks/compact-availability.ts)|
|[/api/v1/availability](../InferenceX-app/packages/app/src/app/api/v1/availability/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)、[workflow-info.ts](../InferenceX-app/packages/db/src/queries/workflow-info.ts)|
|[/api/v1/benchmark-presence](../InferenceX-app/packages/app/src/app/api/v1/benchmark-presence/route.ts)|3|[benchmark-presence.server.ts](../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-presence.server.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[public-api-errors.ts](../InferenceX-app/packages/app/src/lib/api/public-api-errors.ts)|
|[/api/v1/benchmark-siblings](../InferenceX-app/packages/app/src/app/api/v1/benchmark-siblings/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[benchmark-siblings.ts](../InferenceX-app/packages/db/src/queries/benchmark-siblings.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/benchmarks/history](../InferenceX-app/packages/app/src/app/api/v1/benchmarks/history/route.ts)|10|[index.ts](../InferenceX-app/packages/constants/src/index.ts)、[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/benchmarks/history/trends](../InferenceX-app/packages/app/src/app/api/v1/benchmarks/history/trends/route.ts)|10|[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/api/api.ts)、[trend-history-rows.ts](../InferenceX-app/packages/app/src/components/inference/hooks/trend-history-rows.ts)|
|[/api/v1/benchmarks](../InferenceX-app/packages/app/src/app/api/v1/benchmarks/route.ts)|3|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[benchmarks-endpoint.server.ts](../InferenceX-app/packages/app/src/lib/benchmarks/benchmarks-endpoint.server.ts)、[public-api-errors.ts](../InferenceX-app/packages/app/src/lib/api/public-api-errors.ts)|
|[/api/v1/collectivex/changelog](../InferenceX-app/packages/app/src/app/api/v1/collectivex/changelog/route.ts)|4|[types.ts](../InferenceX-app/packages/db/src/collectivex/types.ts)、[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[collectivex.ts](../InferenceX-app/packages/db/src/queries/collectivex.ts)|
|[/api/v1/collectivex/latest](../InferenceX-app/packages/app/src/app/api/v1/collectivex/latest/route.ts)|5|[types.ts](../InferenceX-app/packages/db/src/collectivex/types.ts)、[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[collectivex.ts](../InferenceX-app/packages/db/src/queries/collectivex.ts)|
|[/api/v1/collectivex/runs/\[runId\]](../InferenceX-app/packages/app/src/app/api/v1/collectivex/runs/%5BrunId%5D/route.ts)|5|[types.ts](../InferenceX-app/packages/db/src/collectivex/types.ts)、[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[collectivex.ts](../InferenceX-app/packages/db/src/queries/collectivex.ts)|
|[/api/v1/collectivex/runs](../InferenceX-app/packages/app/src/app/api/v1/collectivex/runs/route.ts)|5|[types.ts](../InferenceX-app/packages/db/src/collectivex/types.ts)、[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[collectivex.ts](../InferenceX-app/packages/db/src/queries/collectivex.ts)|
|[/api/v1/datasets/\[slug\]/conversations/\[convId\]](../InferenceX-app/packages/app/src/app/api/v1/datasets/%5Bslug%5D/conversations/%5BconvId%5D/route.ts)|3|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[datasets.ts](../InferenceX-app/packages/db/src/queries/datasets.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/datasets/\[slug\]/conversations](../InferenceX-app/packages/app/src/app/api/v1/datasets/%5Bslug%5D/conversations/route.ts)|3|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[datasets.ts](../InferenceX-app/packages/db/src/queries/datasets.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/datasets/\[slug\]](../InferenceX-app/packages/app/src/app/api/v1/datasets/%5Bslug%5D/route.ts)|2|[dataset-detail.server.ts](../InferenceX-app/packages/app/src/lib/agentx/dataset-detail.server.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/datasets](../InferenceX-app/packages/app/src/app/api/v1/datasets/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)、[datasets.ts](../InferenceX-app/packages/db/src/queries/datasets.ts)|
|[/api/v1/derived-agentic-metrics](../InferenceX-app/packages/app/src/app/api/v1/derived-agentic-metrics/route.ts)|5|[agentic-aggregates.ts](../InferenceX-app/packages/db/src/queries/agentic-aggregates.ts)、[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[derived-agentic-metrics.ts](../InferenceX-app/packages/db/src/queries/derived-agentic-metrics.ts)|
|[/api/v1/eval-samples-live](../InferenceX-app/packages/app/src/app/api/v1/eval-samples-live/route.ts)|4|[eval-sample-utils.ts](../InferenceX-app/packages/app/src/lib/evaluation/eval-sample-utils.ts)、[eval-sample-params.ts](../InferenceX-app/packages/app/src/lib/evaluation/eval-sample-params.ts)、[eval-samples-live.ts](../InferenceX-app/packages/app/src/lib/evaluation/eval-samples-live.ts)|
|[/api/v1/eval-samples](../InferenceX-app/packages/app/src/app/api/v1/eval-samples/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[eval-samples.ts](../InferenceX-app/packages/db/src/queries/eval-samples.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/evaluations/compact](../InferenceX-app/packages/app/src/app/api/v1/evaluations/compact/route.ts)|6|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)、[evaluations.ts](../InferenceX-app/packages/db/src/queries/evaluations.ts)|
|[/api/v1/evaluations](../InferenceX-app/packages/app/src/app/api/v1/evaluations/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)、[evaluations.ts](../InferenceX-app/packages/db/src/queries/evaluations.ts)|
|[/api/v1/feedback/list](../InferenceX-app/packages/app/src/app/api/v1/feedback/list/route.ts)|1|[connection.ts](../InferenceX-app/packages/db/src/connection.ts)|
|[/api/v1/feedback](../InferenceX-app/packages/app/src/app/api/v1/feedback/route.ts)|4|[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[encryption.ts](../InferenceX-app/packages/db/src/lib/encryption.ts)、[analytics-server.ts](../InferenceX-app/packages/app/src/lib/analytics/analytics-server.ts)|
|[/api/v1/framework-releases](../InferenceX-app/packages/app/src/app/api/v1/framework-releases/route.ts)|4|[route.ts](../InferenceX-app/packages/app/src/app/api/v1/latest-images/route.ts)、[latest-image-utils.ts](../InferenceX-app/packages/app/src/components/latest-image/latest-image-utils.ts)、[api.ts](../InferenceX-app/packages/app/src/lib/api/api.ts)|
|[/api/v1/github-stars](../InferenceX-app/packages/app/src/app/api/v1/github-stars/route.ts)|2|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[github-star-count.server.ts](../InferenceX-app/packages/app/src/lib/github/github-star-count.server.ts)|
|[/api/v1/gpu-metrics-point](../InferenceX-app/packages/app/src/app/api/v1/gpu-metrics-point/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[gpu-metrics-revision.ts](../InferenceX-app/packages/db/src/queries/gpu-metrics-revision.ts)、[gpu-metrics.ts](../InferenceX-app/packages/db/src/queries/gpu-metrics.ts)|
|[/api/v1/gpu-metrics-point/stats](../InferenceX-app/packages/app/src/app/api/v1/gpu-metrics-point/stats/route.ts)|12|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[gpu-metrics-revision.ts](../InferenceX-app/packages/db/src/queries/gpu-metrics-revision.ts)、[gpu-metrics.ts](../InferenceX-app/packages/db/src/queries/gpu-metrics.ts)|
|[/api/v1/invalidate](../InferenceX-app/packages/app/src/app/api/v1/invalidate/route.ts)|2|[bearer-auth.ts](../InferenceX-app/packages/app/src/lib/api/bearer-auth.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/latest-images](../InferenceX-app/packages/app/src/app/api/v1/latest-images/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)、[latest-images.ts](../InferenceX-app/packages/db/src/queries/latest-images.ts)|
|[/api/v1/log-availability](../InferenceX-app/packages/app/src/app/api/v1/log-availability/route.ts)|3|[benchmark-presence.server.ts](../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-presence.server.ts)、[benchmark-presence.ts](../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-presence.ts)、[id-routes.ts](../InferenceX-app/packages/app/src/app/api/v1/id-routes.ts)|
|[/api/v1/openrouter-pricing](../InferenceX-app/packages/app/src/app/api/v1/openrouter-pricing/route.ts)|2|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[openrouter-pricing.server.ts](../InferenceX-app/packages/app/src/lib/calculator/openrouter-pricing.server.ts)|
|[/api/v1/operatorx/compare](../InferenceX-app/packages/app/src/app/api/v1/operatorx/compare/route.ts)|6|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[metrics.ts](../InferenceX-app/packages/app/src/components/operatorx/compare/metrics.ts)、[distribution-view.ts](../InferenceX-app/packages/app/src/lib/operatorx/distribution-view.ts)|
|[/api/v1/operatorx/runs/\[runId\]/results/\[index\]](../InferenceX-app/packages/app/src/app/api/v1/operatorx/runs/%5BrunId%5D/results/%5Bindex%5D/route.ts)|2|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[service.ts](../InferenceX-app/packages/app/src/lib/operatorx/service.ts)|
|[/api/v1/operatorx/runs/\[runId\]](../InferenceX-app/packages/app/src/app/api/v1/operatorx/runs/%5BrunId%5D/route.ts)|2|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[service.ts](../InferenceX-app/packages/app/src/lib/operatorx/service.ts)|
|[/api/v1/operatorx/runs](../InferenceX-app/packages/app/src/app/api/v1/operatorx/runs/route.ts)|2|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[service.ts](../InferenceX-app/packages/app/src/lib/operatorx/service.ts)|
|[/api/v1/operatorx/timelines](../InferenceX-app/packages/app/src/app/api/v1/operatorx/timelines/route.ts)|3|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[service.ts](../InferenceX-app/packages/app/src/lib/operatorx/service.ts)、[compare.ts](../InferenceX-app/packages/db/src/operatorx/compare.ts)|
|[/api/v1/overview](../InferenceX-app/packages/app/src/app/api/v1/overview/route.ts)|3|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[overview-data.ts](../InferenceX-app/packages/app/src/lib/overview/overview-data.ts)、[overview-data.server.ts](../InferenceX-app/packages/app/src/lib/overview/overview-data.server.ts)|
|[/api/v1/pareto](../InferenceX-app/packages/app/src/app/api/v1/pareto/route.ts)|4|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[pareto-api.ts](../InferenceX-app/packages/app/src/lib/api/pareto-api.ts)、[public-api-errors.ts](../InferenceX-app/packages/app/src/lib/api/public-api-errors.ts)|
|[/api/v1/reliability/daily](../InferenceX-app/packages/app/src/app/api/v1/reliability/daily/route.ts)|6|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)、[reliability.ts](../InferenceX-app/packages/db/src/queries/reliability.ts)|
|[/api/v1/reliability](../InferenceX-app/packages/app/src/app/api/v1/reliability/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)、[reliability.ts](../InferenceX-app/packages/db/src/queries/reliability.ts)|
|[/api/v1/reproduce](../InferenceX-app/packages/app/src/app/api/v1/reproduce/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[reproduce.ts](../InferenceX-app/packages/db/src/queries/reproduce.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/request-chart-data](../InferenceX-app/packages/app/src/app/api/v1/request-chart-data/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[request-chart-data.ts](../InferenceX-app/packages/db/src/queries/request-chart-data.ts)、[request-timeline.ts](../InferenceX-app/packages/db/src/queries/request-timeline.ts)|
|[/api/v1/request-timeline](../InferenceX-app/packages/app/src/app/api/v1/request-timeline/route.ts)|7|[compute-request-timeline.ts](../InferenceX-app/packages/db/src/etl/compute-request-timeline.ts)、[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[request-timeline.ts](../InferenceX-app/packages/db/src/queries/request-timeline.ts)|
|[/api/v1/resident-sequence-lengths](../InferenceX-app/packages/app/src/app/api/v1/resident-sequence-lengths/route.ts)|5|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[agentic-shared.ts](../InferenceX-app/packages/db/src/queries/agentic-shared.ts)、[resident-sequence-lengths.ts](../InferenceX-app/packages/db/src/queries/resident-sequence-lengths.ts)|
|[/api/v1/server-log-files](../InferenceX-app/packages/app/src/app/api/v1/server-log-files/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[server-logs.ts](../InferenceX-app/packages/db/src/queries/server-logs.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/server-log-search](../InferenceX-app/packages/app/src/app/api/v1/server-log-search/route.ts)|3|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[server-logs.ts](../InferenceX-app/packages/db/src/queries/server-logs.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/server-log](../InferenceX-app/packages/app/src/app/api/v1/server-log/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[server-logs.ts](../InferenceX-app/packages/db/src/queries/server-logs.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/submissions](../InferenceX-app/packages/app/src/app/api/v1/submissions/route.ts)|6|[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[across-dbs.ts](../InferenceX-app/packages/db/src/queries/across-dbs.ts)|
|[/api/v1/tco-feed](../InferenceX-app/packages/app/src/app/api/v1/tco-feed/route.ts)|7|[index.ts](../InferenceX-app/packages/constants/src/index.ts)、[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)|
|[/api/v1/trace-availability](../InferenceX-app/packages/app/src/app/api/v1/trace-availability/route.ts)|3|[benchmark-presence.server.ts](../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-presence.server.ts)、[benchmark-presence.ts](../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-presence.ts)、[id-routes.ts](../InferenceX-app/packages/app/src/app/api/v1/id-routes.ts)|
|[/api/v1/trace-histograms](../InferenceX-app/packages/app/src/app/api/v1/trace-histograms/route.ts)|7|[compute-request-timeline.ts](../InferenceX-app/packages/db/src/etl/compute-request-timeline.ts)、[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[request-timeline.ts](../InferenceX-app/packages/db/src/queries/request-timeline.ts)|
|[/api/v1/trace-server-metric-source](../InferenceX-app/packages/app/src/app/api/v1/trace-server-metric-source/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[compute-chart-series.ts](../InferenceX-app/packages/db/src/etl/compute-chart-series.ts)、[trace-server-metrics.ts](../InferenceX-app/packages/db/src/queries/trace-server-metrics.ts)|
|[/api/v1/trace-server-metrics](../InferenceX-app/packages/app/src/app/api/v1/trace-server-metrics/route.ts)|4|[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[trace-server-metrics.ts](../InferenceX-app/packages/db/src/queries/trace-server-metrics.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/views/cache-reuse](../InferenceX-app/packages/app/src/app/api/v1/views/cache-reuse/route.ts)|1|[calculator-extensions.ts](../InferenceX-app/packages/app/src/lib/views-api/calculator-extensions.ts)|
|[/api/v1/views/calculator](../InferenceX-app/packages/app/src/app/api/v1/views/calculator/route.ts)|20|[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)、[registry.ts](../InferenceX-app/packages/app/src/lib/views-api/registry.ts)、[source.ts](../InferenceX-app/packages/app/src/lib/views-api/source.ts)|
|[/api/v1/views/collectivex](../InferenceX-app/packages/app/src/app/api/v1/views/collectivex/route.ts)|11|[known-support.ts](../InferenceX-app/packages/app/src/components/collectivex/known-support.ts)、[route.ts](../InferenceX-app/packages/app/src/app/api/v1/collectivex/runs/%5BrunId%5D/route.ts)、[route.ts](../InferenceX-app/packages/app/src/app/api/v1/collectivex/runs/route.ts)|
|[/api/v1/views/compare](../InferenceX-app/packages/app/src/app/api/v1/views/compare/route.ts)|12|[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)、[registry.ts](../InferenceX-app/packages/app/src/lib/views-api/registry.ts)、[index.ts](../InferenceX-app/packages/constants/src/index.ts)|
|[/api/v1/views/current-inferencex-image](../InferenceX-app/packages/app/src/app/api/v1/views/current-inferencex-image/route.ts)|13|[route.ts](../InferenceX-app/packages/app/src/app/api/v1/framework-releases/route.ts)、[route.ts](../InferenceX-app/packages/app/src/app/api/v1/latest-images/route.ts)、[distinct-by.ts](../InferenceX-app/packages/db/src/lib/distinct-by.ts)|
|[/api/v1/views/evaluation](../InferenceX-app/packages/app/src/app/api/v1/views/evaluation/route.ts)|14|[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)、[registry.ts](../InferenceX-app/packages/app/src/lib/views-api/registry.ts)、[source.ts](../InferenceX-app/packages/app/src/lib/views-api/source.ts)|
|[/api/v1/views/first-token](../InferenceX-app/packages/app/src/app/api/v1/views/first-token/route.ts)|1|[calculator-extensions.ts](../InferenceX-app/packages/app/src/lib/views-api/calculator-extensions.ts)|
|[/api/v1/views/fleet](../InferenceX-app/packages/app/src/app/api/v1/views/fleet/route.ts)|21|[power-ranking.ts](../InferenceX-app/packages/app/src/components/calculator/power-ranking.ts)、[throughput-data.ts](../InferenceX-app/packages/app/src/components/calculator/throughput-data.ts)、[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)|
|[/api/v1/views/gpu-metrics](../InferenceX-app/packages/app/src/app/api/v1/views/gpu-metrics/route.ts)|9|[route.ts](../InferenceX-app/packages/app/src/app/api/gpu-metrics/route.ts)、[github-telemetry.ts](../InferenceX-app/packages/app/src/app/api/gpu-metrics/github-telemetry.ts)、[chart-data.ts](../InferenceX-app/packages/app/src/components/gpu-power/chart-data.ts)|
|[/api/v1/views/gpu-specs](../InferenceX-app/packages/app/src/app/api/v1/views/gpu-specs/route.ts)|6|[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)、[registry.ts](../InferenceX-app/packages/app/src/lib/views-api/registry.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/views/historical](../InferenceX-app/packages/app/src/app/api/v1/views/historical/route.ts)|29|[token-revenue.ts](../InferenceX-app/packages/app/src/components/inference/token-revenue.ts)、[openrouter-pricing.server.ts](../InferenceX-app/packages/app/src/lib/calculator/openrouter-pricing.server.ts)、[data-mappings.ts](../InferenceX-app/packages/app/src/lib/catalog/data-mappings.ts)|
|[/api/v1/views/inference](../InferenceX-app/packages/app/src/app/api/v1/views/inference/route.ts)|35|[route.ts](../InferenceX-app/packages/app/src/app/api/v1/derived-agentic-metrics/route.ts)、[model-defaults.ts](../InferenceX-app/packages/app/src/components/inference/utils/model-defaults.ts)、[default-run-preference.ts](../InferenceX-app/packages/app/src/components/inference/default-run-preference.ts)|
|[/api/v1/views/model-architectures](../InferenceX-app/packages/app/src/app/api/v1/views/model-architectures/route.ts)|6|[data-mappings.ts](../InferenceX-app/packages/app/src/lib/catalog/data-mappings.ts)、[model-architectures.ts](../InferenceX-app/packages/app/src/lib/catalog/model-architectures.ts)、[compare-slug.ts](../InferenceX-app/packages/app/src/lib/compare/compare-slug.ts)|
|[/api/v1/views/operatorx](../InferenceX-app/packages/app/src/app/api/v1/views/operatorx/route.ts)|10|[roofline-bound.ts](../InferenceX-app/packages/app/src/components/operatorx/compare/roofline-bound.ts)、[OpBars.tsx](../InferenceX-app/packages/app/src/components/operatorx/model-view/OpBars.tsx)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/views/options](../InferenceX-app/packages/app/src/app/api/v1/views/options/route.ts)|5|[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[errors.ts](../InferenceX-app/packages/app/src/lib/views-api/errors.ts)、[options-view.ts](../InferenceX-app/packages/app/src/lib/views-api/options-view.ts)|
|[/api/v1/views/overview](../InferenceX-app/packages/app/src/app/api/v1/views/overview/route.ts)|8|[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)、[registry.ts](../InferenceX-app/packages/app/src/lib/views-api/registry.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/views/powerx-rating](../InferenceX-app/packages/app/src/app/api/v1/views/powerx-rating/route.ts)|15|[types.ts](../InferenceX-app/packages/app/src/components/inference/types.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)、[benchmark-query-cache.server.ts](../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-query-cache.server.ts)|
|[/api/v1/views/profit-estimator-per-gigawatt](../InferenceX-app/packages/app/src/app/api/v1/views/profit-estimator-per-gigawatt/route.ts)|1|[calculator-extensions.ts](../InferenceX-app/packages/app/src/lib/views-api/calculator-extensions.ts)|
|[/api/v1/views/profit-estimator](../InferenceX-app/packages/app/src/app/api/v1/views/profit-estimator/route.ts)|1|[calculator-extensions.ts](../InferenceX-app/packages/app/src/lib/views-api/calculator-extensions.ts)|
|[/api/v1/views/rankings](../InferenceX-app/packages/app/src/app/api/v1/views/rankings/route.ts)|9|[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)、[registry.ts](../InferenceX-app/packages/app/src/lib/views-api/registry.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/views/reliability](../InferenceX-app/packages/app/src/app/api/v1/views/reliability/route.ts)|13|[params.ts](../InferenceX-app/packages/app/src/lib/views-api/params.ts)、[registry.ts](../InferenceX-app/packages/app/src/lib/views-api/registry.ts)、[connection.ts](../InferenceX-app/packages/db/src/connection.ts)|
|[/api/v1/views/submissions](../InferenceX-app/packages/app/src/app/api/v1/views/submissions/route.ts)|10|[route.ts](../InferenceX-app/packages/app/src/app/api/v1/submissions/route.ts)、[submissions-utils.ts](../InferenceX-app/packages/app/src/components/submissions/submissions-utils.ts)、[api-cache.ts](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts)|
|[/api/v1/views/ubenchx](../InferenceX-app/packages/app/src/app/api/v1/views/ubenchx/route.ts)|12|[huawei-sku-configurations.ts](../InferenceX-app/packages/app/src/components/ubenchx/huawei-sku-configurations.ts)、[core-memory-profiles.ts](../InferenceX-app/packages/app/src/components/ubenchx/core-memory-profiles.ts)、[sm-l2-data.ts](../InferenceX-app/packages/app/src/components/ubenchx/sm-l2-data.ts)|
|[/api/v1/views/video](../InferenceX-app/packages/app/src/app/api/v1/views/video/route.ts)|15|[route.ts](../InferenceX-app/packages/app/src/app/api/video-runs/route.ts)、[results-clips.ts](../InferenceX-app/packages/app/src/components/video-benchmark/results-clips.ts)、[history.ts](../InferenceX-app/packages/app/src/components/video-benchmark/history.ts)|
|[/api/v1/workflow-changelogs](../InferenceX-app/packages/app/src/app/api/v1/workflow-changelogs/route.ts)|7|[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)、[workflow-info.ts](../InferenceX-app/packages/db/src/queries/workflow-info.ts)|
|[/api/v1/workflow-info](../InferenceX-app/packages/app/src/app/api/v1/workflow-info/route.ts)|8|[connection.ts](../InferenceX-app/packages/db/src/connection.ts)、[distinct-by.ts](../InferenceX-app/packages/db/src/lib/distinct-by.ts)、[payload-db.ts](../InferenceX-app/packages/db/src/lib/payload-db.ts)|
|[/api/video-runs](../InferenceX-app/packages/app/src/app/api/video-runs/route.ts)|16|[artifact-identity.ts](../InferenceX-app/packages/app/src/components/video-benchmark/artifact-identity.ts)、[archive.ts](../InferenceX-app/packages/app/src/components/video-benchmark/archive.ts)、[index.ts](../InferenceX-app/packages/constants/src/index.ts)|
|[/compare-per-dollar/\[slug\]/performance-per-dollar.png](../InferenceX-app/packages/app/src/app/compare-per-dollar/%5Bslug%5D/performance-per-dollar.png/route.tsx)|1|[per-dollar-png.ts](../InferenceX-app/packages/app/src/lib/compare/per-dollar-png.ts)|
|[/compare-per-dollar/\[slug\]/performance-per-dollar/\[file\]](../InferenceX-app/packages/app/src/app/compare-per-dollar/%5Bslug%5D/performance-per-dollar/%5Bfile%5D/route.tsx)|1|[per-dollar-png.ts](../InferenceX-app/packages/app/src/lib/compare/per-dollar-png.ts)|
|[/compare-precision/\[slug\]/precision-comparison.png](../InferenceX-app/packages/app/src/app/compare-precision/%5Bslug%5D/precision-comparison.png/route.tsx)|1|[variant-png.ts](../InferenceX-app/packages/app/src/lib/compare/variant-png.ts)|
|[/compare-spec-decode/\[slug\]/spec-decode-comparison.png](../InferenceX-app/packages/app/src/app/compare-spec-decode/%5Bslug%5D/spec-decode-comparison.png/route.tsx)|1|[variant-png.ts](../InferenceX-app/packages/app/src/lib/compare/variant-png.ts)|
|[/feed.xml](../InferenceX-app/packages/app/src/app/feed.xml/route.ts)|2|[blog.ts](../InferenceX-app/packages/app/src/lib/blog/blog.ts)、[index.ts](../InferenceX-app/packages/constants/src/index.ts)|
|[/llms-full.txt](../InferenceX-app/packages/app/src/app/llms-full.txt/route.ts)|3|[blog.ts](../InferenceX-app/packages/app/src/lib/blog/blog.ts)、[hardware.ts](../InferenceX-app/packages/app/src/lib/hardware/hardware.ts)、[index.ts](../InferenceX-app/packages/constants/src/index.ts)|
|[/llms.txt](../InferenceX-app/packages/app/src/app/llms.txt/route.ts)|9|[blog.ts](../InferenceX-app/packages/app/src/lib/blog/blog.ts)、[hardware.ts](../InferenceX-app/packages/app/src/lib/hardware/hardware.ts)、[chip-pages.ts](../InferenceX-app/packages/app/src/lib/catalog/chip-pages.ts)|
|[/zh/compare-per-dollar/\[slug\]/performance-per-dollar.png](../InferenceX-app/packages/app/src/app/zh/compare-per-dollar/%5Bslug%5D/performance-per-dollar.png/route.tsx)|1|[per-dollar-png.ts](../InferenceX-app/packages/app/src/lib/compare/per-dollar-png.ts)|
|[/zh/compare-per-dollar/\[slug\]/performance-per-dollar/\[file\]](../InferenceX-app/packages/app/src/app/zh/compare-per-dollar/%5Bslug%5D/performance-per-dollar/%5Bfile%5D/route.tsx)|1|[per-dollar-png.ts](../InferenceX-app/packages/app/src/lib/compare/per-dollar-png.ts)|
|[/zh/compare-precision/\[slug\]/precision-comparison.png](../InferenceX-app/packages/app/src/app/zh/compare-precision/%5Bslug%5D/precision-comparison.png/route.tsx)|1|[variant-png.ts](../InferenceX-app/packages/app/src/lib/compare/variant-png.ts)|
|[/zh/compare-spec-decode/\[slug\]/spec-decode-comparison.png](../InferenceX-app/packages/app/src/app/zh/compare-spec-decode/%5Bslug%5D/spec-decode-comparison.png/route.tsx)|1|[variant-png.ts](../InferenceX-app/packages/app/src/lib/compare/variant-png.ts)|

## 4. 各数据库迁移与工作流

- [packages/db/migrations-collectivex/001_initial_schema.sql](../InferenceX-app/packages/db/migrations-collectivex/001_initial_schema.sql)
- [packages/db/migrations-collectivex/002_docs_attempt.sql](../InferenceX-app/packages/db/migrations-collectivex/002_docs_attempt.sql)
- [packages/db/migrations-collectivex/003_docs_attempt_index.sql](../InferenceX-app/packages/db/migrations-collectivex/003_docs_attempt_index.sql)
- [packages/db/migrations-collectivex/004_committed_results.sql](../InferenceX-app/packages/db/migrations-collectivex/004_committed_results.sql)
- [packages/db/migrations-collectivex/005_remove_lazy_ingest_runs.sql](../InferenceX-app/packages/db/migrations-collectivex/005_remove_lazy_ingest_runs.sql)
- [packages/db/migrations-collectivex/006_uploaded_results.sql](../InferenceX-app/packages/db/migrations-collectivex/006_uploaded_results.sql)
- [packages/db/migrations-collectivex/007_changelog_entries.sql](../InferenceX-app/packages/db/migrations-collectivex/007_changelog_entries.sql)
- [packages/db/migrations-operatorx/001_initial_schema.sql](../InferenceX-app/packages/db/migrations-operatorx/001_initial_schema.sql)
- [packages/db/migrations-operatorx/002_comparison_cache.sql](../InferenceX-app/packages/db/migrations-operatorx/002_comparison_cache.sql)
- [packages/db/migrations-operatorx/003_comparison_attention.sql](../InferenceX-app/packages/db/migrations-operatorx/003_comparison_attention.sql)
- [packages/db/migrations-operatorx/004_timeline_cache.sql](../InferenceX-app/packages/db/migrations-operatorx/004_timeline_cache.sql)
- [packages/db/migrations/001_initial_schema.sql](../InferenceX-app/packages/db/migrations/001_initial_schema.sql)
- [packages/db/migrations/002_eval_samples.sql](../InferenceX-app/packages/db/migrations/002_eval_samples.sql)
- [packages/db/migrations/003_latest_benchmarks_run_started_tiebreaker.sql](../InferenceX-app/packages/db/migrations/003_latest_benchmarks_run_started_tiebreaker.sql)
- [packages/db/migrations/004_relax_decode_zero_constraints.sql](../InferenceX-app/packages/db/migrations/004_relax_decode_zero_constraints.sql)
- [packages/db/migrations/005_user_feedback.sql](../InferenceX-app/packages/db/migrations/005_user_feedback.sql)
- [packages/db/migrations/006_benchmark_results_workers.sql](../InferenceX-app/packages/db/migrations/006_benchmark_results_workers.sql)
- [packages/db/migrations/007_latest_benchmarks_single_run_per_line.sql](../InferenceX-app/packages/db/migrations/007_latest_benchmarks_single_run_per_line.sql)
- [packages/db/migrations/008_agentic.sql](../InferenceX-app/packages/db/migrations/008_agentic.sql)
- [packages/db/migrations/009_latest_benchmarks_single_run_per_line.sql](../InferenceX-app/packages/db/migrations/009_latest_benchmarks_single_run_per_line.sql)
- [packages/db/migrations/010_dataset_request_stats.sql](../InferenceX-app/packages/db/migrations/010_dataset_request_stats.sql)
- [packages/db/migrations/011_append_only_curves.sql](../InferenceX-app/packages/db/migrations/011_append_only_curves.sql)
- [packages/db/migrations/012_benchmark_recipe_fingerprint.sql](../InferenceX-app/packages/db/migrations/012_benchmark_recipe_fingerprint.sql)
- [packages/db/migrations/013_server_log_files.sql](../InferenceX-app/packages/db/migrations/013_server_log_files.sql)
- [packages/db/migrations/014_agentic_curve_snapshots.sql](../InferenceX-app/packages/db/migrations/014_agentic_curve_snapshots.sql)
- [packages/db/migrations/015_power_provenance.sql](../InferenceX-app/packages/db/migrations/015_power_provenance.sql)
- [packages/db/migrations/016_gpu_metrics.sql](../InferenceX-app/packages/db/migrations/016_gpu_metrics.sql)
- [packages/db/migrations/017_request_timeline_gz.sql](../InferenceX-app/packages/db/migrations/017_request_timeline_gz.sql)
- [packages/db/migrations/018_trace_profile_chunks.sql](../InferenceX-app/packages/db/migrations/018_trace_profile_chunks.sql)
- [packages/db/migrations/019_gpu_power_series.sql](../InferenceX-app/packages/db/migrations/019_gpu_power_series.sql)
- [packages/db/migrations/020_append_only_line_images.sql](../InferenceX-app/packages/db/migrations/020_append_only_line_images.sql)
- [packages/db/migrations/021_server_log_blocks.sql](../InferenceX-app/packages/db/migrations/021_server_log_blocks.sql)
- [packages/db/migrations/022_gpu_metric_sample_blobs.sql](../InferenceX-app/packages/db/migrations/022_gpu_metric_sample_blobs.sql)
- [packages/db/migrations/023_benchmark_curve_run_lines.sql](../InferenceX-app/packages/db/migrations/023_benchmark_curve_run_lines.sql)
- [packages/db/migrations/024_request_chart_data_gz.sql](../InferenceX-app/packages/db/migrations/024_request_chart_data_gz.sql)
- [packages/db/migrations/025_chart_series_summary_gz.sql](../InferenceX-app/packages/db/migrations/025_chart_series_summary_gz.sql)
- [packages/db/migrations/026_sequence_length_sketches.sql](../InferenceX-app/packages/db/migrations/026_sequence_length_sketches.sql)
- [packages/db/migrations/027_request_timeline_sha256.sql](../InferenceX-app/packages/db/migrations/027_request_timeline_sha256.sql)
- [packages/db/migrations/028_published_benchmark_state.sql](../InferenceX-app/packages/db/migrations/028_published_benchmark_state.sql)
- [packages/db/migrations/029_benchmark_presence_runs.sql](../InferenceX-app/packages/db/migrations/029_benchmark_presence_runs.sql)

### CI 与调度

- [.github/workflows/apply-run-overrides.yml](../InferenceX-app/.github/workflows/apply-run-overrides.yml)
- [.github/workflows/backfill-server-log-files.yml](../InferenceX-app/.github/workflows/backfill-server-log-files.yml)
- [.github/workflows/cache-refresh.yml](../InferenceX-app/.github/workflows/cache-refresh.yml)
- [.github/workflows/check-skills-api.yml](../InferenceX-app/.github/workflows/check-skills-api.yml)
- [.github/workflows/h3-media.yml](../InferenceX-app/.github/workflows/h3-media.yml)
- [.github/workflows/ingest-collectivex.yml](../InferenceX-app/.github/workflows/ingest-collectivex.yml)
- [.github/workflows/ingest-operatorx.yml](../InferenceX-app/.github/workflows/ingest-operatorx.yml)
- [.github/workflows/ingest-results.yml](../InferenceX-app/.github/workflows/ingest-results.yml)
- [.github/workflows/lint.yml](../InferenceX-app/.github/workflows/lint.yml)
- [.github/workflows/promote-to-public.yml](../InferenceX-app/.github/workflows/promote-to-public.yml)
- [.github/workflows/publish-skills.yml](../InferenceX-app/.github/workflows/publish-skills.yml)
- [.github/workflows/recompute-agentic-metrics.yml](../InferenceX-app/.github/workflows/recompute-agentic-metrics.yml)
- [.github/workflows/stage-results.yml](../InferenceX-app/.github/workflows/stage-results.yml)
- [.github/workflows/sync-run-from-public-db.yml](../InferenceX-app/.github/workflows/sync-run-from-public-db.yml)
- [.github/workflows/sync-staging-database.yml](../InferenceX-app/.github/workflows/sync-staging-database.yml)
- [.github/workflows/tests-e2e.yml](../InferenceX-app/.github/workflows/tests-e2e.yml)
- [.github/workflows/tests-skills.yml](../InferenceX-app/.github/workflows/tests-skills.yml)
- [.github/workflows/tests-unit.yml](../InferenceX-app/.github/workflows/tests-unit.yml)
- [.github/workflows/warm-after-deploy.yml](../InferenceX-app/.github/workflows/warm-after-deploy.yml)
- [.github/workflows/warm-ci-caches.yml](../InferenceX-app/.github/workflows/warm-ci-caches.yml)
- [.github/workflows/zh-copy-guard.yml](../InferenceX-app/.github/workflows/zh-copy-guard.yml)
- [.github/workflows/zizmor.yml](../InferenceX-app/.github/workflows/zizmor.yml)
