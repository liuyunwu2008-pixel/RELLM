import os
import time

# os.environ["CUDA_VISIBLE_DEVICES"] = "0,1,2,3,5,6,7"
import torch
# print(torch.cuda.device_count())  # 应该输出 7
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_openai import ChatOpenAI
from transformers import LlamaTokenizer, LlamaForCausalLM, AutoTokenizer, OPTForCausalLM
from .local_models.local_galactica import complete_galactica_molecule
from .local_models.local_llama import complete_llama
from langchain_core.runnables import Runnable


# langchain使用的版本，获取gpt3.5turbo的输出
class _CountingLLM(Runnable):
    """本地插桩：仅当设置 ELLM_CALL_COUNTER 时统计每次调用的 token 消耗。

    把每次 invoke 返回消息的 usage_metadata 追加写入计数文件（JSONL），
    用于实验前的 API 成本测量；不设置该环境变量时行为与上游完全一致。
    """

    def __init__(self, llm, counter_path):
        self._llm = llm
        self._path = counter_path
        import json as _json
        self._json = _json

    def invoke(self, input, config=None, **kwargs):
        result = self._llm.invoke(input, config=config, **kwargs)
        try:
            messages = result if isinstance(result, list) else [result]
            for message in messages:
                usage = getattr(message, "usage_metadata", None) or {}
                record = {"input_tokens": usage.get("input_tokens"),
                          "output_tokens": usage.get("output_tokens"),
                          "total_tokens": usage.get("total_tokens"),
                          "model": getattr(message, "response_metadata", {}).get("model_name")}
                with open(self._path, "a", encoding="utf-8") as handle:
                    handle.write(self._json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass
        return result


class _RetryingLLM(Runnable):
    """本地适配：对中转站的瞬时错误做指数退避重试。

    覆盖连接失败、超时、限流、5xx 以及上游 403（中转站 upstream_forbidden，
    多为上游通道瞬时故障）。重试 4 次，间隔 15/30/60/120 秒；
    对 400 类请求错误不重试。重试次数通过 ELLM_LLM_MAX_RETRIES 调整。
    """

    RETRIABLE = ("PermissionDeniedError", "APIConnectionError", "APITimeoutError",
                 "RateLimitError", "InternalServerError", "ServiceUnavailableError",
                 "APIStatusError", "AuthenticationError")
    DELAYS = (15, 30, 60, 120)

    def __init__(self, llm):
        self._llm = llm
        try:
            self._max_retries = int(os.environ.get("ELLM_LLM_MAX_RETRIES", "4"))
        except ValueError:
            self._max_retries = 4

    def _retriable(self, error):
        name = type(error).__name__
        if name == "PermissionDeniedError":  # 403：余额/配额不足重试无意义，上游瞬时 403 才重试
            msg = str(error).lower()
            if any(k in msg for k in ("balance", "quota", "insufficient", "billing", "credit")):
                return False
            return True
        if name in ("APIConnectionError", "APITimeoutError", "RateLimitError",
                    "InternalServerError", "ServiceUnavailableError"):
            return True
        if name == "APIStatusError":
            return getattr(error, "status_code", 0) >= 500
        return False

    def invoke(self, input, config=None, **kwargs):
        for attempt in range(self._max_retries + 1):
            try:
                return self._llm.invoke(input, config=config, **kwargs)
            except Exception as error:
                if attempt >= self._max_retries or not self._retriable(error):
                    raise
                delay = self.DELAYS[min(attempt, len(self.DELAYS) - 1)]
                print(f"[LLM重试] {type(error).__name__}: {error}；{delay}s 后第 {attempt + 2} 次尝试", flush=True)
                time.sleep(delay)


def complete_chatgpt_lc(temperature=0.2, top_p=1.0):
    key = os.environ.get("ELLM_API_KEY")
    model = os.environ.get("ELLM_LLM_MODEL")
    if not key or not model:
        raise RuntimeError("Set ELLM_API_KEY and ELLM_LLM_MODEL for the LLM backend")
    llm = ChatOpenAI(api_key=key,
                     base_url=os.environ.get("ELLM_BASE_URL", "https://api.openai.com/v1"),
                     model=model, temperature=temperature, top_p=top_p,
                     timeout=float(os.environ.get("ELLM_LLM_TIMEOUT", "300")),
                     max_retries=0)
    llm = _RetryingLLM(llm)
    counter = os.environ.get("ELLM_CALL_COUNTER")
    if counter:
        return _CountingLLM(llm, counter)
    return llm


def complete_deepseek_lc():
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("Set DEEPSEEK_API_KEY for the DeepSeek backend")
    llm = ChatOpenAI(api_key=key,
                     base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
                     model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"), temperature=0.2,
                     timeout=float(os.environ.get("ELLM_LLM_TIMEOUT", "300")),
                     max_retries=0)  # 与 complete_chatgpt_lc 对齐：统一由 _RetryingLLM 管理重试
    return _RetryingLLM(llm)


def get_free_gpu_memory():
    """返回每张GPU剩余显存（MiB）字典，如 {0: 12345, 1: 23456, ...}"""
    free_mem = {}
    for i in range(torch.cuda.device_count()):
        stats = torch.cuda.mem_get_info(i)
        free_mem[i] = stats[0] // (1024 ** 2)  # 转MiB
    return free_mem


def print_model_gpu_memory_usage(model):
    if not hasattr(model, "hf_device_map"):
        print("⚠️ 该模型没有 hf_device_map，可能未使用 device_map='auto' 加载")
        return
    device_usage = {}
    for name, module in model.named_modules():
        device = getattr(module, 'device', None)
        if device is None and hasattr(module, 'weight'):
            device = module.weight.device
        if device is None or not torch.device(device).type == 'cuda':
            continue
        device_id = torch.device(device).index
        device_usage[device_id] = torch.cuda.memory_allocated(device_id)

    print("\n当前模型在各 GPU 上显存分布（单位: MiB）:")
    for device_id in sorted(device_usage):
        used_mem = device_usage[device_id] / 1024 / 1024
        print(f"  - GPU {device_id}: {used_mem:.2f} MiB")


# 从本地路径加载LLM（llama2和galactica）
def load_local_model(conversational_LLM):
    # 通过手动设置每张卡的最大可用显存来实现屏蔽某张卡的效果
    max_memory = {
        0: "15GB",
        1: "24GB",
        # 2: "30GB",
        # 3: "30GB",
        # 4: "0GB",  # 直接禁用4号卡
        # 5: "0GB",
        # 6: "0GB",
    }
    if conversational_LLM == 'llama2':
        localpath = "/home/aita8180/data/mntdata/ziansong/p1/pretrain_models/meta-llama/Llama-2-7b-chat-hf"
        # localpath = "/home/wangshuang/ziansong/p1/pretrain_models/meta-llama/Llama-2-7b-chat-hf"
        print(f"从此处加载llama模型: {localpath}")

        # model = LlamaForCausalLM.from_pretrained(
        #     localpath, return_dict=True, local_files_only=True, load_in_8bit=False,
        #     device_map="auto", low_cpu_mem_usage=True)
        model = LlamaForCausalLM.from_pretrained(
            localpath, return_dict=True, local_files_only=True, load_in_8bit=False,
            device_map="auto", max_memory=max_memory, low_cpu_mem_usage=True)

        tokenizer = AutoTokenizer.from_pretrained(localpath, local_files_only=True)
        tokenizer.add_special_tokens({"pad_token": "<PAD>"})   # llama2系列的模型的分词器没有预定义的<PAD>标记
        # 打印 每个卡上大模型占了多少显存
        print_model_gpu_memory_usage(model)
    elif conversational_LLM == 'galactica':
        localpath = "/home/aita8180/data/mntdata/ziansong/chatDrug/sourcecode/models/facebook/galactica-6.7b"
        # localpath = "/home/wangshuang/ziansong/p1/pretrain_models/facebook/galactica-6.7b"
        print(f"从此处加载galactica模型: {localpath}")
        model = OPTForCausalLM.from_pretrained(localpath, return_dict=True, device_map="auto")
        tokenizer = AutoTokenizer.from_pretrained(localpath, local_files_only=True)
        # 打印 每个卡上大模型占了多少显存
        print_model_gpu_memory_usage(model)
    else:
        raise ValueError(f"Unsupported model: {conversational_LLM}")

    return model, tokenizer


# 调用本地llm获得response
def complete(messages, model, tokenizer, conversational_LLM, round_index=None):
    if conversational_LLM == 'llama2':
        return complete_llama(messages, model, tokenizer)
    elif conversational_LLM == 'galactica':
        return complete_galactica_molecule(messages, model, tokenizer, round_index)



class LocalLLM(Runnable):
    def __init__(self, model, tokenizer, conversational_LLM):
        self.model = model
        self.tokenizer = tokenizer
        self.conversational_LLM = conversational_LLM

    def _call(self, messages, **kwargs):  # 关键是实现这个方法
        round_index = kwargs.get("round_index", None)
        return self.invoke(messages, round_index=round_index)

    def invoke(self, messages, round_index=None):
        # 转换 langchain messages 为 dict 格式
        formatted_messages = [self._convert_message(m) for m in messages]

        if self.conversational_LLM == 'llama2':
            return complete_llama(formatted_messages, self.model, self.tokenizer)
        elif self.conversational_LLM == 'galactica':
            if round_index is None:
                round_index = (len(formatted_messages) - 1) // 2
            return complete_galactica_molecule(formatted_messages, self.model, self.tokenizer, round_index)
        else:
            raise NotImplementedError(f"Unsupported model: {self.conversational_LLM}")

    def _convert_message(self, message: BaseMessage):
        if isinstance(message, HumanMessage):
            role = "user"
        elif isinstance(message, AIMessage):
            role = "assistant"
        elif isinstance(message, SystemMessage):
            role = "system"
        else:
            raise ValueError(f"Unsupported message type: {type(message)}")

        return {"role": role, "content": message.content}


# 单次运行时返回本地模型（llama和galactica）
def complete_localllm_lc(conversational_LLM):
    model, tokenizer = load_local_model(conversational_LLM)
    llm = LocalLLM(model, tokenizer, conversational_LLM)
    return llm
# 批量运行时返回本地模型（model和tokenizer从外部传入，方便批量运行时只加载一次模型）
def complete_localllm_lc_muti(conversational_LLM, local_llm, local_tokenizer):
    # model, tokenizer = load_local_model(conversational_LLM)
    llm = LocalLLM(local_llm, local_tokenizer, conversational_LLM)
    return llm

# ====== 测试入口函数 ======
def test_local_llm(conversational_LLM):
    model, tokenizer = load_local_model(conversational_LLM)
    llm = LocalLLM(model, tokenizer, conversational_LLM)

    messages = [
        {"role": "system", "content": "You are a chemistry assistant."},
        {"role": "user", "content": "What is the SMILES for Aspirin?"}
    ]
    response = llm.invoke(messages, round_index=0)    # galactica需要llm参数
    print(f"\n💬 [{conversational_LLM}] 回答内容：\n{response}")


def test_local_llm_multi_turn(conversational_LLM):
    model, tokenizer = load_local_model(conversational_LLM)
    llm = LocalLLM(model, tokenizer, conversational_LLM)

    messages = [
        {"role": "system", "content": "You are a chemistry assistant."},
        {"role": "user", "content": "What is the SMILES for Aspirin?"}
    ]

    num_rounds = 3     # 轮数
    user_questions = [
        "What is the SMILES for Aspirin?\n\nAnswer:",
        "What is the SMILES for Ibuprofen?\n\nAnswer:",
        "What is the SMILES for Acetaminophen?\n\nAnswer:'"
    ]

    for round_index in range(num_rounds):
        # 如果不是第0轮，添加新一轮用户输入
        if round_index > 0:
            messages.append(
                {"role": "user", "content": user_questions[round_index]}
            )

        response = llm.invoke(messages, round_index=round_index)

        print(f"\n Round {round_index + 1}: {user_questions[round_index]}")
        print(f"Response: {response}")

        # 加入模型回复用于下一轮
        messages.append({
            "role": "assistant",
            "content": response
        })



# ====== 执行测试 ======
if __name__ == "__main__":
    # test_local_llm("llama2")
    # test_local_llm("galactica")
    # test_local_llm_multi_turn("llama2")
    test_local_llm_multi_turn("galactica")
