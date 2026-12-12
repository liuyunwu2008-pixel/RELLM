# ChatMol 服务重建（MolT5 替代实现）

## 为什么重建

原版 ELLM-MOM 依赖的 ChatMol 分子编辑服务（`localhost:8001/run`）及其
`exp_textmoltrans` 代码未随仓库公开，作者 GitHub 账号下也无对应公开仓库。
论文正文（第 4.x 节）明确说明 ChatMol 是 MolT5-based 的序列到序列模型
（引用 [31] Zeng et al., Bioinformatics 40(9), 2024, btae534）。

MolT5 权重完全公开，且仓库自带 Cap2Mol 语料
（`upstream/ELLM-MOM/data/cap2mol_trans_raw/`，26,407/3,301/3,300 条），
因此用公开检查点重建 HTTP 服务契约是可行的。

## 服务契约（与 utils/lc_tool.py 兼容）

```
POST /run
{"input": "<text>", "task": "generate" | "describe"}
-> {"result": [...]}          # generate: SMILES 列表
-> {"result": "<caption>"}     # describe: 分子描述文本
GET /health -> {"status": "ok", "device": "cuda"}
```

## 检查点与边界

| 任务 | 检查点 | 说明 |
|---|---|---|
| describe | laituan245/molt5-large-smiles2caption | 公开 MolT5 检查点，SMILES→描述 |
| generate | laituan245/molt5-large-caption2smiles | 公开 caption2smiles 检查点，对话文本→SMILES 基线 |

**边界声明**：以上均为重建实现，权重、训练过程和生成分布与原版 ChatMol
服务不同。使用该服务的端到端结果必须标注为"重建 ChatMol 服务"，
不能写为原版 ELLM-MOM 复现。generate 方向的后续微调（QA→SMILES）
另见 `finetune_plan.md`（如执行）。

## 部署

```bash
# 1. 下载检查点（约 6.4GB，走 hf-mirror）
python download_models.py

# 2. 启动服务（GPU 环境 ellm_chatmol）
python app.py   # 默认 127.0.0.1:8001
```

## DimeNet 说明

检索库构建代码（`utils/retrievingDB_tool.py`）默认
`use_models = {"1d": True, "2d": True, "3d_unimol": True, "3d_dimenet": False}`，
DimeNet 服务默认关闭，检索使用 ChemBERTa(1D)+Mol2Vec(2D)+UniMol(3D)，
均为可公开下载模型。故原判"无法复现"的 DimeNet 不阻塞端到端运行。
