# 本地改动与复现边界

来源版本：`ZianSongsbused/ELLM-MOM@ac5563cd74d27ceca1f984810fa59f90c59a4edc`。

- `utils/audited_rules.py`：各规则使用独立分子副本；拒绝空结果、不变结构、多组分、自由基和虚原子；记录输入、输出及实际保留映射。这里的 `success` 只表示结构编辑有效，性质成功仍交给任务评价器。
- `utils/main_utils.py`：原 `apply_rules_from_cot` 调用上述执行器，保留调用签名及返回字段。映射不完整的 LLM 输出明确标记；该入口没有宣称具备 v3 的核心结构硬约束。
- `utils/edit_by_rule_tool.py`：添加基团后的 sanitization 失败时拒绝该操作，删除“将全部芳香键变为单键”的回退。合法添加行为不变，非法芳香位点的回归已测试。
- `main_guarded.py`：可运行的替代 CPU 编辑入口，调用 `quick_experiment` 中经实验冻结的均衡候选、骨架门控与搜索实现。它使用公开片段资源，不调用原 LLM/检索服务，也不代表原版 ELLM-MOM。
- `utils/llm_tool.py`：API 密钥、模型和地址从环境读取；移除原源码中的示例/注释密钥。未提供配置时明确报错，未实际发起模型 API 请求。
- `utils/rulebook_tool.py`：MiniLM 路径可配置，移除作者机器的硬编码路径。
- `utils/retrievingDB_tool.py`：ChemBERTa、Mol2Vec、UniMol 延迟加载；模型和 DimeNet 地址可配置；ChemBERTa 显式使用推理模式。UniMol 默认 CPU，GPU 需显式选择并通过调度获得资源。

旧实验核心文件未改动。`validate_upstream_repairs.py` 用注入编辑器检查失败处理和输入隔离，并直接执行源码中实际的 `add_group` 函数检查合法/非法芳香取代；它不证明完整 LLM 流程可运行。

执行器会给原子分配映射编号，因此原LLM回退中使用的SMILES字符串可能随之变化；这部分尚未做真实LLM对照，不能称为提示不变的原版复现。v3的CPU实验不经过该LLM分支。

原项目仍依赖未交付的生成规则库、模型运行配置、ChatMol/文本分子服务及其外部代码，完整复现状态见 `quick_experiment/resource_status.json`。重新生成规则库必须标注为新资源，不能称为作者原始规则库。

- `main_new.py`（2026-11-06 适配）：`load_retrieval_DB2` 的 `return_embedding` 由硬编码 `True` 改为跟随 `--is_emb_retri`。默认 `is_emb_retri=False` 时检索走 tanimoto 相似度，原代码预计算的 48,134 分子嵌入被直接丢弃；此改动仅跳过无效预计算，不改变默认路径的任何行为。显式开启嵌入检索时行为与原代码一致。

- `utils/main_utils.py`（2026-11-06 适配）：`choose_llm` 将 `'chatgpt'` 视为与 `'gpt'` 同义。上游 argparse 默认 `--conversational_LLM chatgpt`，但 `choose_llm` 只判断 `'gpt'`，默认值会落入 else 分支加载作者机器的 Llama-2 硬编码路径并崩溃；显式传 `gpt` 时行为不变。

- `utils/llm_tool.py`（2026-11-06 插桩）：`complete_chatgpt_lc` 在设置 `ELLM_CALL_COUNTER` 环境变量时用 `_CountingLLM` 包装返回对象，把每次调用的 usage_metadata（输入/输出 token 数、模型名）追加写入 JSONL 文件，用于实验前成本测量。未设置该变量时行为与上游完全一致。

- `generate_rule_resources.py`（2026-11-06 适配）：规则库批量生成增加属性级重试（最多 5 次，间隔 5 秒）。LLM 返回畸形 JSON 时不再让整个属性生成崩溃；温度采样保证每次重试输出不同。
- `run_full_matrix.sh`（服务器运维脚本，非上游代码）：早期版本按 num_correct 行数 ≥100 校验并以同一命令续跑（最多 5 次）；后续改为每 attempt 前手术（checkpoint_surgery.py）+ 8 次 attempt 循环 + check_done.py 完整性校验（max_bad 坏分子上限），完成判据更严。

- 新增 `utils/checkpoint.py` + `main_new.py` 集成（2026-11-06）：断点续训检查点。每完成一个分子原子化写入 `--checkpoint_file`（缺省为 record_file 加 `.ckpt.json`）；启动时检查点优先于日志解析确定续跑起点，任务不匹配时自动重置，全部完成时标记 done。检查点损坏时静默回退到原日志解析续跑，不影响既有行为。

- `utils/llm_tool.py`（2026-11-07 适配）：新增 `_RetryingLLM` 包装器，对中转站瞬时错误（连接失败/超时/限流/5xx/上游403）指数退避重试（15/30/60/120 秒，默认 4 次，`ELLM_LLM_MAX_RETRIES` 可调）；400 类请求错误不重试。
- `main_new.py`（2026-11-07 适配）：分子循环体包裹 try/except——单分子处理异常（如 API 错误重试耗尽）时记录失败并跳过该分子（num_all_f 计数 + 检查点记为已处理），不再杀死整个进程；异常信息写入 loose/strict 日志。

- `main_new.py`（2026-11-07 续跑修复）：① 续跑跳过改为按 SMILES 集合匹配（输入列表经 set() 去重且跨进程哈希种子随机，索引式续跑会错位）；② 对话记录（record）改为每分子增量落盘，续跑时从记录文件恢复已处理分子，避免重复 API 调用与记录丢失。

以下修复记录在 2026-11-08 至 2026-11-12 实验期间落地（执行代码位于 ellm_run_shards/shard1-4 工作副本，此目录为该副本代码层快照）：

- `main_new.py`（2026-11-08/11-09）：① LLM 调用超时（`ELLM_LLM_TIMEOUT` 默认 300s + max_retries=0，重试统一由 `_RetryingLLM` 管理，修复 polarhub 重启后旧连接挂起 3.6 小时的事故）；② `utils/llm_tool.py` 对余额/配额类 403 不重试（balance/quota/insufficient/billing/credit 关键词检查）；③ `utils/lc_tool.py` ChatMol flask 请求加 `timeout=(10, 60)`；④ **fix_mol 默认值修复**：argparse `default="false"`（原 `default=False` 为 bool，走 int(False)=0 分支永远只评估候选第 0 个，XR 兜底在候选池末尾不可达）；⑤ **XR 候选兜底**：第二轮起检索命中的 XR 直接进候选池由评估器严格判定（与原论文 pre-query 检索命中提前成功机制同构），`ELLM_XR_FALLBACK=0` 环境变量可关闭（消融臂 A/B 用）；⑥ 检索失败/无生成分子多层修复（fallback 用 input_drug 检索、-1 分支先 ReDF、S0 无效守卫、`.get()` 防 KeyError）；⑦ 结果 json 原子写 + 异常分子空条目落盘 + checkpoint fsync。
- 断点/手术/完成校验（2026-11-09）：checkpoint_surgery.py 按"无生成记录"判据手术；check_done.py 校验 done 标记 + 坏分子数 + ckpt/json 缺失一致性；surgery_failed_rerun.py 按"无任何轮 answer=True"判据（更严，全量重跑用）。
- 规则库 v2/qed v2 流水线（2026-11-07/11-08）：generate_rules_v2.py / verify_rules_v2.py / merge_rules_v2.py（4 属性短板导向）；generate_qed_rules_v2.py / verify_qed_rules.py / merge_qed_rules.py（qed 方向性验证：51 条验证中 32 条方向错误，increase 119→40，decrease 138 保留）。
- 任务方向注意（2026-11-12 审查）：`prop_direc_from_taskid` 中 206 原为 logp increase + tpsa increase，与评估器 `evaluate_molecule`（206 = 101 logP 降 + 106 TPSA 升）及提示词（"more soluble + lower permeability"）矛盾，已修正为 decrease + increase。
