"""GPU-batched local MLX inference client with the same disk cache and token accounting as llm.py."""
import json
import re
import time

from stateledger import llm


class MLXBatchEngine:
    """Loads a local MLX model once and serves greedy (temp=0) batched chat completions with disk caching."""

    def __init__(self, model_id: str = "mlx-community/Qwen3-4B-Instruct-2507-4bit", batch_size: int = 24):
        import mlx_lm
        from mlx_lm.sample_utils import make_sampler

        self.model_id = model_id
        self.batch_size = batch_size
        self._batch_generate = mlx_lm.batch_generate
        self.model, self.tokenizer = mlx_lm.load(model_id)
        self.sampler = make_sampler(temp=0.0)

    def _tokenize(self, messages: list[dict]) -> list[int]:
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        return self.tokenizer.encode(prompt)

    def chat_batch(self, batch_messages: list[list[dict]], max_tokens: int = 512, json_mode: bool = False) -> list[dict]:
        """Run a list of chat message lists through cache + GPU batch_generate."""
        params = {"max_tokens": max_tokens}
        if json_mode:
            params["response_format"] = {"type": "json_object"}

        results: list[dict | None] = [None] * len(batch_messages)
        pending_idx = []
        pending_toks = []
        pending_paths = []

        for i, msgs in enumerate(batch_messages):
            path = llm.CACHE_DIR / f"{llm.cache_key(self.model_id, msgs, 0.0, params)}.json"
            if path.exists():
                try:
                    results[i] = {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
                    continue
                except json.JSONDecodeError:
                    pass
            pending_idx.append(i)
            pending_toks.append(self._tokenize(msgs))
            pending_paths.append(path)

        # Process uncached prompts in GPU batches.
        for start in range(0, len(pending_idx), self.batch_size):
            idxs = pending_idx[start:start + self.batch_size]
            toks = pending_toks[start:start + self.batch_size]
            paths = pending_paths[start:start + self.batch_size]

            t0 = time.perf_counter()
            resp = self._batch_generate(
                self.model, self.tokenizer, toks,
                max_tokens=max_tokens, sampler=self.sampler, verbose=False,
            )
            dt = time.perf_counter() - t0
            per_item_lat = round(dt / max(len(idxs), 1), 3)

            for idx, path, p_toks, text in zip(idxs, paths, toks, resp.texts):
                out_toks = len(self.tokenizer.encode(text)) if text else 0
                record = {
                    "text": text,
                    "usage": {"prompt_tokens": len(p_toks), "completion_tokens": out_toks},
                    "latency": per_item_lat,
                }
                if text.strip():
                    llm._atomic_write(path, json.dumps(record, ensure_ascii=False))
                results[idx] = {**record, "cached": False}

        return results

    def chat_json_batch(self, batch_messages: list[list[dict]], max_tokens: int = 512) -> list[tuple[dict, list[dict]]]:
        """Batched JSON completion with automatic retry for any malformed items."""
        recs = self.chat_batch(batch_messages, max_tokens=max_tokens, json_mode=True)
        parsed: list[dict | None] = [None] * len(batch_messages)
        all_recs: list[list[dict]] = [[r] for r in recs]

        def _try_parse(text: str) -> dict | None:
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()).strip()
            try:
                val = json.loads(raw)
                return val if isinstance(val, dict) else None
            except json.JSONDecodeError:
                s, e = raw.find("{"), raw.rfind("}")
                if s != -1 and e > s:
                    try:
                        val = json.loads(raw[s:e + 1])
                        return val if isinstance(val, dict) else None
                    except json.JSONDecodeError:
                        return None
                return None

        bad = []
        for i, r in enumerate(recs):
            obj = _try_parse(r["text"])
            if obj is not None:
                parsed[i] = obj
            else:
                bad.append(i)

        for retry in (1, 2):
            if not bad:
                break
            retry_msgs = [
                batch_messages[i] + [{"role": "user", "content": f"Return ONLY valid JSON matching the schema. (retry {retry})"}]
                for i in bad
            ]
            r_recs = self.chat_batch(retry_msgs, max_tokens=max_tokens, json_mode=True)
            next_bad = []
            for i, rr in zip(bad, r_recs):
                all_recs[i].append(rr)
                obj = _try_parse(rr["text"])
                if obj is not None:
                    parsed[i] = obj
                else:
                    next_bad.append(i)
            bad = next_bad

        for i in bad:
            parsed[i] = {}
        return [(p, rs) for p, rs in zip(parsed, all_recs)]
