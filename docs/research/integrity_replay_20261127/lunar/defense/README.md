# 90 秒月面复验与保护级归因

本实验问三个问题：相同的定位解去掉附加界会缩圈多少，窗口先验和整组故障假设是否改变覆盖，以及在共同方法下偏差增广和风险预算怎样影响定位及显示服务。研究对象是模拟测距。每车、每源时刻、每配置分别计分。

## 输入核对与批次身份

- 源仓库基线 eee1a434367ade8e1bff215950ded8aa9925a2c8，固定监测器 724a8b7637819b6684569c9b4b8adc2b958a12b4（PR #162）。本端从独立工作树运行。原检出 /home/ubuntu22/uwb/uwb-coop-localization-ros1 的 main 为 f0bc463b6b97d1ac85c2d6f4239d0d1bd30c9835，状态干净。基线工作树中没有 AGENTS.md。
- 初始批次 832137–832139。先在基线运行默认单进程校验，18 行通过。每车 1,092 个主历元，旧九偏差发出 1,035 次，R1/R2 越界 40/0；旧选择性发出 1,076 次，越界 0/0。屏障只在周围布站名义回放中移除锚距，三次各 22 个受影响时刻。历史九偏差两车均暂停 66 次，旧选择性和新选择性均各发出 66 圈、覆盖 66 次。屏障全程的 273 个历元及其 66 个缺测子集单列。历史两方法全部 5,460 条数值方法记录已逐行核对。
- 报告 PDF *Safety Quantification for Multi-Agent Cooperative Localization in Lunar Exploration* 下载副本 (3)，SHA-256 为 6c439d99fe25c86b65c21e346f6ea34402e5ec4591e13dd3ecd2a5048e57fa68。第 6.4.1 节、表 23 给出 30 组留出噪声，每组 4 条路线记录，每车 10,920 个源时刻、216,000 个显示刻度。报告原批次的历史九偏差、旧选择性逐车分别发出 10,630、10,757 次，两车各自全部覆盖。附录 B.3 的 Lunar replay archive 指向作者个人 ChatGPT Library，当前取得的 PDF 和仓库均未提供正式种子编号、观测摘要或归档逐更新耗时。
- **本轮 30 组是独立复验。** 在查看新批次输出前取任务日期加连续编号 2026112901–2026112930。保留所有编号、两种布局及故障/名义配对。本轮历史九偏差发出 10,615 次，R2 越界 109 次，旧选择性发出 10,489 次。它们与表 23 的发出数不同。正式批次输入身份与同种子逐行复算尚待归档核对。统计表未计算报告所用的 10,000 次整种子 bootstrap 区间。
- 两车沿 16.694、15.352 m 路线分别行驶，最近相距 1.789 m。两批生成的 20 Hz 路线与 1,638 条几何射线文件逐字节相同。周围/单侧布局各有 5,460 个源时刻/车。固定初值、同一组里程计及噪声；正常与故障的唯一区别是车间距 30 s 加 2 cm，44 s 达 30 cm、保持至 59 s，60 s 移除。程序核对 120 条记录的同种子配对、真值轨迹、布局和故障时序。[逐记录输入 SHA-256](independent/inputs.csv)
- 监测器每次只接收当时的九距、当步位移、两车已知天线高度、固定锚点以及起点先验。每次按顺序提交当前步。仿真中高度作为已知量提供，真实平面位置与注入标签留在单独参考文件。完成各配置的估计后才打开参考文件计算水平 PE。保护级越界严格按发圈时 PE > HPL；停发另记。运行前的摘要校验只读取文件字节。

## 同源对照的次序

各行取同车同次运行同源时刻的配对差中位数，方向为后者减前者。每一步的估计、半径、停发与逐帧主机耗时均留在结果目录。旧选择性起点是开环先验、11 模式、风险 0.01。公式比较逐行断言估计、发圈和状态一致。

| 前后设置 | 改变项 | 共同发圈/车 | 配对 ΔHPL，R1/R2 |
|---|---|---:|---:|
| guard → eq6 | 去掉逐轴附加上界 G_u，保留公式（6） | 10,489 | −83.87 / −79.57 cm |
| eq6 → window11 | 旧开环先验换成 6 帧窗口的边界反馈 | 10,467 | 0.00 / 0.00 cm |
| window9fixed → window11 | 单链路 9 模式增加两种整车四锚组故障；逐时刻窗口先验数值固定 | 10,829 | +0.46 / +0.53 cm |
| window11 → selective | 从旧检查策略切到 A 的共同检查策略，包含物理几何、后验精度和已增广模式复检 | 10,736 | 0.00 / 0.00 cm |

先验对照中两车均从发 10,489 圈增到 10,831 圈，全部越界由 44/83 次变为 14/20 次。配对中位数为零仍包含半径变化和新越界。9 模式改 11 模式使发圈从 10,910 降至 10,831 次，全部越界从 11/16 次变为 14/20 次。该对照两侧均用 11 模式检验离窗帧，逐时刻核对进入窗口的均值、协方差、偏差界以及边界状态。另存 window9，让边界也使用 9 模式；该敏感性单列。各项中位数的配对集合不同，不能相加分配总变化。旧公式额外放大的量有固定位置解的直接配对证据；去掉它两车所有已发圈均缩小，新增 44/83 次越界。原三种子复验也新增 R1 一次越界。

## 统一公式、窗口先验、11 模式的结果

每格按 R1/R2 顺序。分母为每车 10,920 个源时刻，时钟分母为每车 216,000 刻度。检测阶段虚警预算固定。源半径超过 1 m、停发原因，以及显示的等待、失效、拒绝、传播后超限和可用分别计数。

| 增广 | 风险 | 发出/车 | 越界 R1/R2 | 1 m 全时钟可用率 R1/R2 |
|---|---:|---:|---:|---:|
| 不增广 | 10⁻² | 9,985 | 2 / 14 | 91.29% / 91.29% |
| 九偏差 | 10⁻² | 10,913 | 1 / 6 | 94.67% / 93.69% |
| 选择性 | 10⁻² | 10,781 | 11 / 16 | 98.66% / 98.66% |
| 不增广 | 10⁻⁵ | 9,985 | 0 / 0 | 79.69% / 72.84% |
| 九偏差 | 10⁻⁵ | 10,913 | 0 / 0 | 92.20% / 90.25% |
| 选择性 | 10⁻⁵ | 10,781 | 0 / 0 | 77.00% / 69.29% |

在 10⁻² 下，选择性相对九偏差在共同发圈的 10,774 个时刻把配对 PE 中位数降低 3.09/3.25 cm，HPL 降低 18.65/18.70 cm。收紧选择性风险预算使配对 HPL 增加 58.07/58.95 cm，发圈集合与位置解相同。零次样本越界不足以验证任务级 10⁻⁵ 风险。历史九偏差用原递归创新门，统一九偏差用滑窗和共同解分离检验。

| 选择性，10⁻² | 发出/车 | 越界 R1/R2 | 暂停/车 | 1 m 可用率 R1/R2 |
|---|---:|---:|---:|---:|
| 周围布站 L1 | 5,392 / 5,460 | 4 / 5 | 68 | 98.69% / 98.69% |
| 单侧布站 L2 | 5,389 / 5,460 | 7 / 11 | 71 | 98.63% / 98.63% |

[各布局、工况、方法的发圈与暂停](independent/source.csv) · [每条越界](independent/breaches.csv) · [配对 PE/HPL 与新增、消失越界](independent/paired.csv) · [逐车 0.1、0.5、1、5、10 m 显示时钟](independent/clock.csv) · [独立屏障子集](screen/source.csv)

[两车时间曲线](independent/trace.png) · [同一时段 PE、旧 HPL 与仅换公式 HPL](independent/formula.png) · [全量 Stanford 密度图](independent/stanford.png) · [按布局的 AL 可用率](independent/availability.png)

时间曲线固定取首个种子的 L1 故障记录。Stanford 图每个面板纳入对应方法全部发圈，红线下为越界；密度颜色为面板内对数计数。矩阵中 1 m 为主告警限。显示时钟复用原评分器：上下行各 20 ms，速度上界 0.25 m/s，源输出有效 2 s，末个 90 s 源时刻进入源统计。主机并发运行的逐更新耗时影响交付刻度，不代表实车处理时延。跨布局同种子、名义和故障前缀以及相邻窗口共享信息。

## 复算

在 lunar 目录运行。Python 3.10，NumPy 2.2.6，SciPy 1.15.3，Matplotlib 3.10.9。OUT 选新目录。最初的 run.py --check 在 eee1a434 上运行；A 端保留了该路径。实际运行使用下列参数，逐历元输出和地形派生输入留在 OUT。

```bash
export PYTHONPATH=/home/ubuntu22/uwb/offline-deps OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export MPLCONFIGDIR=/tmp/clunar-mpl
ROOT=$(git rev-parse --show-toplevel)
OUT=/home/ubuntu22/clunar-results
python3 run.py --repo-root "$ROOT" --out "$OUT/default" --check
python3 defense/generate_batch.py "$ROOT" "$OUT/independent-inputs"
python3 defense/check_inputs.py "$OUT/default/primary_inputs" "$OUT/independent-inputs"
python3 defense/check_boundary.py "$OUT/independent-inputs" --jobs 8
python3 defense/replay_study.py "$OUT/default/primary_inputs" "$OUT/initial-v1" --jobs 6
python3 defense/replay_study.py "$OUT/default/screen_inputs" "$OUT/screen" --jobs 3
python3 defense/replay_study.py "$OUT/independent-inputs" "$OUT/independent" --jobs 10
python3 defense/replay_study.py "$OUT/default/primary_inputs" "$OUT/initial-old" --jobs 2 --historical-only
python3 defense/replay_study.py "$OUT/default/screen_inputs" "$OUT/screen-old" --jobs 2 --historical-only
python3 defense/replay_study.py "$OUT/independent-inputs" "$OUT/independent-old" --jobs 2 --historical-only
python3 defense/check_archive.py "$OUT"
for spec in 'initial initial-v1 3' 'screen screen 0' 'independent independent 30'
do
  read -r suite folder n <<< "$spec"
  python3 defense/summarize.py "$OUT/$folder" "$OUT/$suite-old" "$OUT/tables/$suite" --seeds "$n"
  python3 defense/breaches.py "$OUT/tables/$suite/breaches.csv" "$OUT/$folder" "$OUT/$suite-old"
done
```

若取得报告正式种子，可给 generate_batch.py 加 --seeds 指定 JSON 整数数组，在独立结果目录核对原始观测摘要后运行同一流程。

实际核验时，固定边界的 window9fixed 配置另以 replay_study.py --settings window9fixed --jobs 8 对三批相同输入运行，逐记录合并后再汇总。上述默认配置已包含这项对照。
