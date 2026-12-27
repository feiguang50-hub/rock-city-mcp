# Rock City MCP

[English](README.md) · [下载源码](https://github.com/feiguang50-hub/rock-city-mcp/releases/latest) · [操作手册](PLAYBOOK.md) · [MIT 许可证](LICENSE)

用支持本地 MCP 的 AI 客户端经营 Windows 版《都市天际线》一代。载入存档后，Mod 在游戏里读取路网、建筑和车辆状态。AI 能在后台选址、修路、开公交、调整预算、另存进度，不用接管鼠标和键盘。

**第一次连接建议用只读的 `observe`。** 暂停城市后，可以这样问 AI。

> 用 Rock City 检查当前城市。如果要发展到 2.5 万人，最先要解决什么？指出依据和位置，暂时别动工。

AI 先调用 `city_start` 确认城市，再用 `city_review(detail="next", target=25000)` 查优先事项。主分支支持这个用法。正式版 v1.4.0 可用 `city_horizon` 和 `city_review(detail="plan")` 分别查询。

在一次[实机测试](docs/field-report.md#one-decision-at-a-time)中，高中和公园的首选地块重合了。检查学位缺口后先建高中，沿街 400 米内能到达高中的住宅从 363 栋增加到 403 栋。之后改了三段街道，把两片林荫路接起来，保留了原有建筑和公交站。覆盖范围采用路网估算。

## Windows 源码安装

准备 64 位 Python 3.13、游戏本体和支持本地 MCP 的 AI 客户端。主分支可以自动查找 Steam 安装目录。在源码目录打开 PowerShell 运行以下命令。

~~~powershell
.\setup.cmd --game auto
~~~

如果存在多份游戏或找不到游戏，把 `auto` 换成带引号的游戏目录。v1.4.0 需要直接填写目录。只看演示运行 `.\setup.cmd` 即可。

1. 安装脚本创建虚拟环境，安装固定版本的依赖，按需编译 Mod，生成客户端配置并在隔离目录测试。测试时三个真实游戏模式显示 `ready=false` 属正常情况。
2. 连接游戏时，先单独备份存档。退出游戏，运行 `.\mod\deploy.ps1`，在内容管理器启用 Rock City Bridge（主分支 4.7，v1.4.0 正式版 4.6），载入城市。已有同版 Mod 无需重装。遇到未知 DLL 请先保留原件，见[安装与恢复](docs/setup.md)。
3. 主分支可先运行 `.\check.cmd --city --target 25000`，通过只读配置核对城市名称和优先事项。这个命令不会推进游戏。
4. 从 `config/` 选一个模式的配置片段，合并到现有客户端设置，再重新连接。Codex 用 `.toml`，接受 mcpServers 的客户端用 `.json`，VS Code 用 `.vscode.json`。移动项目后需重新生成配置。

| 配置 | 工具数 | 能否修改游戏 | 用途 |
|---|---:|---|---|
| demo | 10 | 否 | 在模拟小镇里尝试规划 |
| observe | 37 | 否 | 第一次接入真实存档、体检和地图 |
| focus | 22 | 能 | 日常管理、林荫路改造、公共服务 |
| play | 63 | 能 | 扩建道路、铺设管网、划区、开公交和调预算 |

服务在本机通过标准输入输出和文件通信，不监听网络端口。客户端可能把结果发给模型服务商。正常运行期间无需占用鼠标键盘，启动器、读档和部分弹窗仍需前台。第一次报价或写入后，该进程会持有写锁，其他新版客户端仍可观察。切换操作者前先关闭原写入进程，再重新检查城市。旧客户端和直接操作本机文件的程序不受这把锁限制。

## 怎么找出绕路的小区

在一座 20,196 人的城市里，有栋住宅距公交站直线约 72 米，沿街道走却估算要绕 433 米。全城 1,154 栋住宅按直线距离都在站点 250 米范围内，沿街道估算则有 189 栋超出范围。[复查方法和局限](docs/field-report.md#street-access)。

使用主分支源码时，暂停城市，让 AI 用当前会话调用 `city_coverage(service="bus", metric="street", radius=400)`。先看绕行最远的住宅，再检查附近有没有人行捷径。工具会列出值得勘察的路段，选址、车辆调度和实际客流仍需在游戏内确认。v1.4.0 正式版只支持直线距离。

## 1.4 跨区经营

- 暂停后用 city_expansion 查看各区住宅、就业建筑、公交和公园覆盖、跨界道路及可买地块。只查已购区用 compare=false。用 city_map 的 region 图层查看跨区路段密度和服务分布。新地块采样按 240 米间距估算，不能保证地块可建。购买后重新询价。
- 用 city_dispatch 逐座查看填埋场库存和出车数。主分支的 city_waste_cycle 仅在没有收运告警时建议新转运。推进 5 至 30 秒并确认正常暂停后，默认让本次开启转运的填埋场恢复收运。转运期间约每两秒抽查一次，同时有 4 栋楼报警就请求提前暂停。需要持续转运时再传 keep_emptying=true。v1.4.0 可能保持转运状态。中断后用 city_state 和 city_waste 检查实际状态。
- 主分支支持 `city_watch(wait=true, report="waste", seconds=20)`，只推进观察，不下转运命令。看 collection 里的 peak、end 和逐栋记录。实测有两家工厂各有三次采样报警，首尾两次读数却都是零。
- city_repairs 的 items 列出倒塌建筑、阻塞原因和原地重建价格。主分支另列 abandoned_alerts，只包含仍有告警的废弃建筑。它们没有维修报价。先另存，用原值向 city_repair 提交 building、build、cost_cents 和 frame。仅支持电杆和满足重建条件的单体公共设施。维修后检查管网、电网和实际运营。断线要单独重接。

## 长期规划

暂停后调用 `city_horizon(session,target=15000)`。每轮推进后把上次返回的 baseline 原样传给 previous，工具会保留各项人均需求峰值，按人口阶段估算水、电、排污与学位缺口。水电排污默认预留 12%，学位按预计人数计算。容量为当前值，天气、预算和人口结构都会影响结果。两次观测相隔至少 7 个游戏日且库容相同时，按填埋净增量估算剩余天数。转运会影响估计，空值表示数据不足或没有净增长。

把 exclude 交给游玩模式的 city_zone_plan，可跳过选中的公共用地和道路出口。预留仅对这次选地生效。出口按现有建筑、道路节点和地块归属筛选，施工前还需预览。候选公共用地不保证能放下指定设施。

## 使用建议

- 初次查看选 observe，经营已有城市的道路和景观可选 focus。focus 有写入权限，只暴露 22 项工具。需要新建道路、铺管、调预算或开公交线路时用 play。各配置只启用一份。
- 日常查询用 city_review。暂停时加 detail="plan" 查看绿化、站点和公园覆盖。单次快照不会建议扩容。
- 采样用 city_watch，传入当前 session、seconds=24、wait=true、report="plan"。改造后先等车流恢复，再用相同参数复测。只需简短结果则用 report="pulse"。工具内部仍会向游戏发出多次读取。
- 持续高密度指至少 3 个不同帧的样本中有三分之二或以上密度达到 70。推荐排除已绿化路段、受保护道路和站点附近路段。观察均值与高密度总长，防止拥堵转移。密度不能直接换算成通勤时间。
- 林荫路候选优先连接现有树带、学校、公园与住宅。主分支会检查普通公园和已解锁的 5×5 狗公园，按 400 米沿街新增住宅数排序，第二处会扣掉与第一处重复的住宅。同等收益时优先考虑学校和林荫路。原先的 250 米直线指标保留作对照。新公园要等游戏启用后才计入覆盖。无合适用地会返回空列表。报价和施工仍需分开调用。

## 公交站点与车流

暂停后调用 `city_coverage(metric="street", stop=[2,12])`，表示查看 2 路第 12 站。站序从 1 开始。工具分别计算撤站及移到相邻路段后，两种距离下新增和失去覆盖的住宅。它不改动线路。实测一个候选位置在 400 米范围多覆盖 4 栋住宅，却让 14 栋失去 250 米内的近站。[查看站点比较](docs/field-report.md#should-we-move-a-busy-stop)。

移站前还要看 `same_line`。实测中，1 路第 12 站如果撤掉，56 栋住宅会失去 400 米内的 1 路站点。只看附近有没有其他公交，损失会显示为零。

暂停后可以用 `city_bus_plan(metric="street", points=..., compare_points=...)` 对比两条新线的绕行和换乘。用 `city_bus_status(line=[1,2])` 查看现有线路的派车、乘客均值和独有覆盖。传入单个线路号可以逐站看绕行。一次[五站短环线试运营](docs/field-report.md#a-short-school-loop)让 41 栋住宅进入 250 米范围，居民乘客均值从第三轮的 2 升到第六轮的 8，仍低于其余五条线路。

如果目标是让人坐车去商店或学校，先用 `city_nearby(point=[x,z], metric="street", radius=400)` 看附近住宅和公交站沿街有多远。再给 `city_bus_plan` 传入 `destination=[x,z]`、`metric="street"` 和 `radius=250`。每次出行，从家走到车站和下车走到目的地两段路合计不能超过 250 米。开通后用 `city_bus_status(line=7, destination=[x,z], radius=250)` 复查。[实测](docs/field-report.md#getting-to-a-shop)中有 112 栋住宅符合条件，第八轮检查时居民乘客均值却只有 5。

查两条路为什么没接上时，暂停后用 `city_shortcuts(center=[x,z], radius=240, waste=true)`。工具会标出直连时挡路的建筑，并尝试沿两条尽头路的方向转弯。看地形采样、跨越的电线和预计缩短收运距离的建筑数。施工后用 `city_chain_plan(points=原折点, kind="trees", inspect=true)` 顺着节点逐段核对。一次[东侧工业区实测](docs/field-report.md#joining-two-dead-ends)里，两笔施工回执对应五段林荫路。

主分支的 Bridge 4.7 增加实验性车辆采样。先看 `city_start` 的 `vehicle_motion`。开启时，`city_watch(wait=true, seconds=24, report="plan")` 会分别记录公交停站、其他车辆近乎静止及两者同时出现的次数。4.6 仍可用道路密度和站位比较。

## 道路与市政功能

- 先用 city_bus_status 区分线路解锁、车库可建、启用和派车。即使线路未开放，也可能已经可以建设车库。提供 point 可在附近搜索场地。确认价格和道路连接后用 city_service_preview 和 city_build_apply 建设，推进少量时间再复查。
- city_greenways 推荐邻近学校、公园的连续低密度道路，按路段中点近似排除站点。只提供建议，需逐批报价。原版同宽林荫路和紧凑四车道可以参与路边设施选址。
- city_build_preview 对同类直线网络增加交叉、重叠和折返检查。相交时应拆成共享端点的线段。曲线、混合设施和地形仍可能令提交部分失败。旧城接路仅缩短已连接节点背后的冗余检查区，保留游戏检查。
- city_watch 设置 wait=true 可等待最多 30 秒的模拟并取回城市体检。人口不足 500 且储备金为正时，可显式指定 startup=true、seconds=10。此时允许短期经营赤字，仅在最初 8 秒宽限容量为零的公用设施。低现金、交通、超时保护仍生效。每次使用都要重新检查状态，不能连续盲目推进。
- 地图会检查中文字形，需在 Windows 字体目录中提供微软雅黑、黑体、宋体或 Noto Sans CJK。未找到时明确提示，不再输出方框图例。

## 直接发给 AI

> 通过 rockcity 调用 city_start，确认城市和模式。查看 city_health，告诉我当前人口、交通、水电、财政和报警，提出三项有数据依据的建议。先不要改动城市。

> 使用游玩模式。先确认是我要经营的城市，另存一个新检查点，再按我的人口目标分批扩建。关注交通、绿地和公共服务。每次施工先报价并检查预算，提交后检查实际结果。使用 city_watch 短时推进，结束时暂停并另存新档。超时先查状态，禁止盲目重试。

内置 MCP 资源 rockcity://guide 和提示模板 play_city(goal)。如果客户端不支持资源，可将 PLAYBOOK.md 直接发给模型。协议和工具描述使用英文，可用中文下指令。金额单位为分，坐标为世界平面上的 [x,z] 米。

## 排障与边界

- 看不到工具时检查路径、stdio 支持、客户端许可和 bootstrap.py 输出。运行时可能需要 Windows 系统组件。普通网页聊天和仅能连接远程 HTTP 的客户端无法直接使用这个本地包。
- ready=false 时核对是否进入城市、Mod 是否启用、游戏是否响应及版本。城市重载后重新获取 session。不要恢复其他城市的票据或编号。
- 建造报价会替换旧票据。分批施工可能部分成功。失去响应后先检查账款、设施和路网。新建存档超时先调用 city_save_status。启动器、载入城市、部分弹窗和替换 DLL 仍可能需要人工处理。
- 只读诊断可运行 .\.venv\Scripts\python.exe -B -X utf8 app\doctor.py。连接真实城市后可运行 .\.venv\Scripts\python.exe -B -X utf8 app\verify_live.py。离线回归测试分别运行 app\test_bridge.py 和 app\test_ipc.py，后者使用临时模拟城市。实际城市操作不可由模拟测试替代。
- 仅旧便携包附带 runtime，许可证见 runtime/LICENSE.txt 和 runtime/Lib/site-packages 下各组件的 dist-info 目录。自备 Python 时可在独立虚拟环境安装 app/requirements.txt，再以该环境的 Python 执行 app/configure.py 和 app/doctor.py。Mod 的编译需要本机游戏程序集，见 mod/build.ps1。未附游戏程序集或个人存档。


## 后台地图

载入任意城市，先调用 city_start。只读和游玩模式都可使用下列接口。地图不改变模拟速度或镜头。暂停时可获得相同帧的图层，运行中会显示起止帧。多个读取之间仍可能发生手动建设，请避免并发操作。

- city_map 返回 1440 × 1120 PNG。layer 可选 land 建筑、traffic 道路密度、transit 站点、services 服务设施、terrain 地形高程、utilities 管网、vacancy 未划区区块、access 住宅至原版小学直线距离、streets 道路分级、region 跨区服务。默认取建成区附近，外围设施可能在画框之外。可同时指定 center 和 span 放大。需系统支持中文字体。
- city_nearby 返回指定点周围的道路编号、建筑、未划区格数、站点距离和报警。survey 依次为坐标、高度、是否拥有、供水、排污、供电和管网水污染。需以施工预览确定能否建设。
- 在工具包目录运行下列命令可离线导出。输出目录必须是新目录。用浏览器打开 index.html 即可切换图层，放大并点击查坐标。文件内嵌城市数据，请按需分享。data.json 含简化建筑、路段折线、站点和异常，不含会话标识。重新运行会生成新的快照。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 app\export_maps.py maps-01 --grid 64
.\.venv\Scripts\python.exe -B -X utf8 app\export_maps.py maps-02 --center 580 624 --span 600
.\.venv\Scripts\python.exe -B -X utf8 app\test_maps_live.py
~~~

坐标 X 向右、Z 向上。主图像素 (560,560) 对应地图中心，1080 像素对应 span 米。路段曲线为近似，密度不等同车流延误。地形以地面高度插值，不能用来判定水域。小学接近程度按原版资产名统计，无原版小学时导出跳过此图层。图中公园按资产名称识别，模组建筑可能漏分。图层不表示实时动态跟踪。

## 道路升级和拆除

1. 使用 city_map 的 streets 图层查看道路分级，再用 traffic、city_nearby、city_road_info 检查密度、编号和公交站。先另存检查点。
2. 调用 city_road_types 获取本次载入的资产编号、道路宽度、双向车道数和解锁状态。不同存档编号可能不同。优先选同宽道路。新建分流路或改线时先按原有 city_build_preview 和 city_build_apply 建好替代路径，再验证连通性。
3. 暂停后用 city_road_preview(session,segment,target) 试算一段，target 为道路资产编号或字符串 remove。检查 from、to、nodes、cost_cents 和 refund_cents。新报价会作废旧道路票据。
4. 用 city_road_apply(session,ticket,segment,action,max_cents) 提交一次，action 明确填 upgrade 或 remove，金额以分计。票据有效期 120 秒。每段独立提交，改造后以 result_segment 为准。失败或超时必须复查两端节点、现金和新旧路段，不能直接重试。
5. 只处理符合条件的原版地面双向街道。拒绝原始高速、单行道、带站点或受保护路段。变宽和拆除要求空置、近直、没有关联建筑出入口。拆除还要求有端点为尽头或有可检测的双向替代路径。检查不保证所有车辆都能通行，不能自动迁移公交站或建筑。桥梁、隧道、高速互通和批量拆迁不在本版范围。
6. 升级会重置路段密度。至少等车辆重新形成流量，再对照等长模拟区间。只读模式提供目录、路网查询及改造建议。源码回退需要自备先前的 DLL 和配套服务。


## 规划助手

开发版支持 Bridge 4.6 和 4.7。使用旧版配置的客户端需要改用本目录生成的配置。直接启动默认只读，游玩配置显式添加 --play。便携包可运行 check.cmd 测试，不依赖真实游戏。源码构建请看 [英文说明](README.md) 和 [测试指南](TESTING.md)。

| 需求 | 工具 | 结果如何使用 |
|---|---|---|---|
| 经营体检 | city_health | 查看水、电、污水、学位余量、报警、公交和财政，配合 city_watch 对比 |
| 公交、学校、公园覆盖 | city_coverage | 默认使用直线距离。暂停后可选 metric="street" 排查沿街绕行。box 按最小 X、最小 Z、最大 X、最大 Z 排列 |
| 公交线路 | city_bus_plan | 提供顺序途经点，对比同一批住宅的预计覆盖，把 stops 交给 city_bus_preview |
| 学校等设施选址 | city_site_plan | 输入本局已解锁的资产编号和目标位置，候选地已检查水电、排污、用地和水污染，再单独报价 |
| 片区划分 | city_zone_plan | 从矩形区域选出具备基础服务的街区，返回的 items 交给 city_zone_batch 预检 |
| 连续道路和管网 | city_chain_plan | 输入 2 至 17 个折点，得到 city_build_preview 所需的 items |
| 交通诊断和分流 | city_corridors、city_shortcuts | 暂停后检查绕行、建筑冲突、电线和地形采样。单行限制和实际通行需另查 |
| 道路批量升级 | city_road_batch_preview、city_road_batch_apply | 一次最多 16 段同一目标类型，先存档再报价，120 秒内提交。逐段核价，失败时保留已完成部分，禁止直接重试 |

### 用只读模式比较公交方案

> 先确认城市和模式，再找出公交覆盖最差的住宅区。用相同的步行距离比较两条候选路线，说明哪些住宅会受益，哪些仍然够不到站点。暂时不施工。

覆盖按住宅栋数统计，不代表实际居民人数、步行时间或入学资格。道路和设施推荐采用有限候选采样。游戏负责最终施工检查。
