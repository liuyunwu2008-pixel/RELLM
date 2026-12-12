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
- `run_full_matrix.sh`（服务器运维脚本，非上游代码）：每个分片运行后校验完成分子数（num_correct 行数 ≥100），不足自动以同一命令续跑（最多 5 次），避免分片崩溃导致静默丢分子。

- 新增 `utils/checkpoint.py` + `main_new.py` 集成（2026-11-06）：断点续训检查点。每完成一个分子原子化写入 `--checkpoint_file`（缺省为 record_file 加 `.ckpt.json`）；启动时检查点优先于日志解析确定续跑起点，任务不匹配时自动重置，全部完成时标记 done。检查点损坏时静默回退到原日志解析续跑，不影响既有行为。

- `utils/llm_tool.py`（2026-11-07 适配）：新增 `_RetryingLLM` 包装器，对中转站瞬时错误（连接失败/超时/限流/5xx/上游403）指数退避重试（15/30/60/120 秒，默认 4 次，`ELLM_LLM_MAX_RETRIES` 可调）；400 类请求错误不重试。
- `main_new.py`（2026-11-07 适配）：分子循环体包裹 try/except——单分子处理异常（如 API 错误重试耗尽）时记录失败并跳过该分子（num_all_f 计数 + 检查点记为已处理），不再杀死整个进程；异常信息写入 loose/strict 日志。
