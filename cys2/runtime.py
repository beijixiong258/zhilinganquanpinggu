"""One local network and one greedy generation for each instruction."""
import os
from threading import Lock

from . import encode, protocol
from .weights import SPEC, UserError, restore

_LOAD = Lock()
_loaded = False


def _can_use_cuda(torch):
    if os.environ.get("CYS2_DEVICE", "auto").lower() == "cpu":
        return False
    try:
        return (torch.cuda.is_available() and torch.cuda.is_bf16_supported()
                and torch.cuda.mem_get_info(0)[0] >= SPEC["size"] + 192 * 1024**2)
    except (OSError, RuntimeError, AssertionError):
        return False


class Engine:
    def __init__(self, selection, progress):
        global _loaded
        with _LOAD:
            if _loaded:
                raise UserError("cys2 已加载，无需再次加载。")
            path = restore(selection, progress)
            progress("正在准备推理环境")
            os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                              HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false",
                              HF_HUB_DISABLE_PROGRESS_BARS="1")
            import torch
            from safetensors.torch import load_file
            from transformers import GenerationConfig, LlamaConfig, LlamaForCausalLM
            from transformers.generation import GenerationMixin

            self._generation = Lock()
            self.torch = torch
            self.tokenizer = encode.tokenizer()
            use_gpu = _can_use_cuda(torch)
            progress("正在将 cys2 加载到 " + ("GPU · CUDA" if use_gpu else "CPU"))
            cfg = LlamaConfig.from_pretrained(encode.MODEL, local_files_only=True)
            weights = load_file(str(path), device="cpu")
            if sum(t.numel() for t in weights.values()) != SPEC["parameters"]:
                raise UserError("cys2 参数数量不匹配。")
            keys = set(weights)
            net, info = LlamaForCausalLM.from_pretrained(
                None, config=cfg, state_dict=weights, local_files_only=True,
                dtype=torch.bfloat16 if use_gpu else torch.float32,
                attn_implementation="sdpa", output_loading_info=True,
            )
            del weights
            if (any(info.get(k) for k in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs"))
                    or set(net.state_dict()) != keys or getattr(net, "peft_config", None)
                    or sum(isinstance(m, GenerationMixin) for m in net.modules()) != 1
                    or sum(p.numel() for p in net.parameters()) != SPEC["parameters"]):
                raise UserError("模型结构与 cys2 清单不符。")
            self.net = net.eval().requires_grad_(False)
            if use_gpu:
                try:
                    self.net.to("cuda:0")
                    self.device, self.label = "cuda:0", "GPU · CUDA"
                except (OSError, RuntimeError):
                    progress("显卡无法加载模型，正在切换到 CPU")
                    use_gpu = False
            if not use_gpu:
                self._use_cpu()
            self.config = GenerationConfig(
                max_new_tokens=protocol.MAX_NEW_TOKENS, do_sample=False, num_beams=1,
                num_return_sequences=1, eos_token_id=encode.STOP, pad_token_id=1,
                use_cache=True, disable_compile=True,
            )
            self.path = str(path)
            _loaded = True

    def _use_cpu(self):
        # Move the same network, even when a CUDA transfer only partially succeeded.
        self.torch.set_num_threads(min(8, max(1, (os.cpu_count() or 4) // 2)))
        self.net.to(device="cpu", dtype=self.torch.float32)
        self.device, self.label = "cpu", "CPU"
        if self.torch.cuda.is_initialized():
            self.torch.cuda.empty_cache()

    def _fits_cuda(self, length):
        # Account for both K and V in BF16 and leave space for activation buffers.
        cfg = self.net.config
        cache = (length + self.config.max_new_tokens) * cfg.num_hidden_layers * 2
        cache *= cfg.num_key_value_heads * cfg.head_dim * 2
        try:
            gpu = self.torch.cuda
            available = gpu.mem_get_info(0)[0] + gpu.memory_reserved(0) - gpu.memory_allocated(0)
        except (OSError, RuntimeError):
            return False
        # Allow room for prompt processing and CUDA kernels, in addition to the cache.
        buffers = max(128 * 1024**2, length * cfg.intermediate_size * 6)
        return available >= cache + buffers

    def _generate(self, ids):
        torch = self.torch
        with torch.inference_mode():
            inputs = torch.tensor([ids], device=self.device)
            output = self.net.generate(input_ids=inputs, attention_mask=torch.ones_like(inputs),
                                       generation_config=self.config)
            return output[0, len(ids):].tolist()

    def assess(self, query):
        torch = self.torch
        try:
            ids = encode.prefix(self.tokenizer, protocol.request("zh", query))
        except (ValueError, AssertionError) as exc:
            raise UserError("指令超出本地模型范围或无法编码，请缩短或修改输入。") from exc
        with self._generation:
            if self.device != "cpu" and not self._fits_cuda(len(ids)):
                self._use_cpu()
            try:
                tokens = self._generate(ids)
            except RuntimeError as error:
                out_of_memory = isinstance(error, torch.cuda.OutOfMemoryError)
                if self.device == "cpu":
                    if out_of_memory:
                        raise UserError("本机内存不足，请缩短指令后再试。") from None
                    raise
                if not out_of_memory and not any(
                    name in str(error).lower() for name in ("cuda", "cublas", "cudnn", "cusparse")
                ):
                    raise
                failure = "显存不足" if out_of_memory else "显卡运行出错"
                tokens = None
            if tokens is None:
                # Release the failed call's tensors before moving the same network.
                # Never replay a request after generation has started.
                try:
                    self._use_cpu()
                except (RuntimeError, OSError):
                    raise UserError("显卡设备已失效，请关闭服务并以 CPU 模式重新启动。") from None
                raise UserError(f"生成途中{failure}，已切换到 CPU。本次没有自动重试。")
        if encode.STOP not in tokens:
            raise UserError("cys2 在输出上限内没有完成回答，本次不自动重试。")
        raw = self.tokenizer.decode(tokens[:tokens.index(encode.STOP)], skip_special_tokens=False,
                                    clean_up_tokenization_spaces=False)
        try:
            answer = protocol.parse(raw)
            protocol.fields(answer)
        except (ValueError, TypeError) as exc:
            raise UserError("cys2 返回的评估格式不完整，本次不自动重试。") from exc
        answer["risk_types"] = [protocol.LABELS[n][0] for n in answer["risk_types"]]
        return answer
