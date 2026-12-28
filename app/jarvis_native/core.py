"""Small train-from-scratch causal language model for Jarvis M1.

This is a research baseline, not a production-grade assistant. It uses a
byte-level tokenizer and a compact decoder-only Transformer. Checkpoints are
accepted only in the GhostCorp-native format and carry model/config metadata.
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

try:
    import torch
    from torch import nn
    from torch.nn import functional as F
except ImportError as exc:  # pragma: no cover - exercised in minimal installs
    raise ImportError(
        "GhostCorp-native training requires optional dependencies: "
        "pip install -r requirements-jarvis-native.txt"
    ) from exc

FORMAT = "ghostcorp-native-transformer-v1"
PAD, BOS, EOS = 256, 257, 258
VOCAB_SIZE = 259


class ByteTokenizer:
    """Deterministic UTF-8 byte tokenizer with explicit boundary tokens."""

    vocab_size = VOCAB_SIZE

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        tokens = list(text.encode("utf-8"))
        return [BOS, *tokens, EOS] if add_special_tokens else tokens

    def decode(self, tokens: Iterable[int], skip_special_tokens: bool = True) -> str:
        raw = bytearray()
        for token in tokens:
            token = int(token)
            if 0 <= token <= 255:
                raw.append(token)
            elif token in (PAD, BOS, EOS) and not skip_special_tokens:
                raw.extend({PAD: b"<pad>", BOS: b"<bos>", EOS: b"<eos>"}[token])
            elif token not in (PAD, BOS, EOS):
                raise ValueError("token id is outside this tokenizer vocabulary")
        return raw.decode("utf-8", errors="replace")


@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int = VOCAB_SIZE
    block_size: int = 128
    width: int = 128
    heads: int = 4
    layers: int = 2
    dropout: float = 0.0

    def __post_init__(self):
        if self.vocab_size != VOCAB_SIZE:
            raise ValueError("M1 tokenizer and model vocabulary must match")
        if self.block_size < 4 or self.width < 8 or self.heads < 1 or self.layers < 1:
            raise ValueError("invalid model dimensions")
        if self.width % self.heads:
            raise ValueError("width must be divisible by heads")
        if not 0 <= self.dropout < 1:
            raise ValueError("dropout must be in [0, 1)")


class CausalBlock(nn.Module):
    def __init__(self, config: ModelConfig):
        super().__init__()
        self.norm1 = nn.LayerNorm(config.width)
        self.attn = nn.MultiheadAttention(
            config.width, config.heads, dropout=config.dropout, batch_first=True
        )
        self.norm2 = nn.LayerNorm(config.width)
        self.ff = nn.Sequential(
            nn.Linear(config.width, config.width * 4),
            nn.GELU(),
            nn.Linear(config.width * 4, config.width),
            nn.Dropout(config.dropout),
        )

    def forward(self, x):
        length = x.shape[1]
        mask = torch.triu(
            torch.ones(length, length, device=x.device, dtype=torch.bool), diagonal=1
        )
        h = self.norm1(x)
        x = x + self.attn(h, h, h, attn_mask=mask, need_weights=False)[0]
        return x + self.ff(self.norm2(x))


class GhostcorpCausalLM(nn.Module):
    """GhostCorp-defined decoder-only Transformer initialized from scratch."""

    def __init__(self, config: ModelConfig = ModelConfig()):
        super().__init__()
        self.config = config
        self.token_embedding = nn.Embedding(config.vocab_size, config.width)
        self.position_embedding = nn.Embedding(config.block_size, config.width)
        self.blocks = nn.ModuleList([CausalBlock(config) for _ in range(config.layers)])
        self.final_norm = nn.LayerNorm(config.width)
        self.output = nn.Linear(config.width, config.vocab_size, bias=False)
        self.output.weight = self.token_embedding.weight

    def forward(self, input_ids, targets=None):
        if input_ids.ndim != 2 or input_ids.shape[1] > self.config.block_size:
            raise ValueError("input_ids must be [batch, sequence] within block_size")
        positions = torch.arange(input_ids.shape[1], device=input_ids.device)
        x = self.token_embedding(input_ids) + self.position_embedding(positions)[None, :, :]
        for block in self.blocks:
            x = block(x)
        logits = self.output(self.final_norm(x))
        loss = None
        if targets is not None:
            loss = F.cross_entropy(
                logits.reshape(-1, self.config.vocab_size), targets.reshape(-1),
                ignore_index=PAD,
            )
        return logits, loss

    @torch.no_grad()
    def generate(self, input_ids, max_new_tokens: int = 32, temperature: float = 1.0):
        if max_new_tokens < 0 or max_new_tokens > 256:
            raise ValueError("max_new_tokens must be between 0 and 256")
        if not 0 < temperature <= 2:
            raise ValueError("temperature must be in (0, 2]")
        was_training = self.training
        self.eval()
        result = input_ids
        for _ in range(max_new_tokens):
            context = result[:, -self.config.block_size:]
            logits, _ = self(context)
            probs = torch.softmax(logits[:, -1, :] / temperature, dim=-1)
            next_token = torch.multinomial(probs, num_samples=1)
            result = torch.cat((result, next_token), dim=1)
            if torch.all(next_token == EOS):
                break
        self.train(was_training)
        return result


def seed_everything(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def training_windows(texts: Iterable[str], tokenizer: ByteTokenizer, block_size: int):
    """Yield next-token examples from supplied, already rights-cleared text."""
    for text in texts:
        ids = tokenizer.encode(text)
        for start in range(0, max(1, len(ids) - 1), block_size):
            chunk = ids[start:start + block_size + 1]
            if len(chunk) >= 2:
                x = chunk[:-1]
                y = chunk[1:]
                if len(x) < block_size:
                    x = x + [PAD] * (block_size - len(x))
                    y = y + [PAD] * (block_size - len(y))
                yield torch.tensor(x[:block_size]), torch.tensor(y[:block_size])


def train_from_scratch(
    texts: list[str], output_dir: str | Path, config: ModelConfig = ModelConfig(),
    steps: int = 20, learning_rate: float = 3e-4, seed: int = 17,
) -> dict:
    if not texts or any(not isinstance(t, str) or not t.strip() for t in texts):
        raise ValueError("texts must contain non-empty strings")
    if steps < 1 or steps > 10000:
        raise ValueError("steps must be between 1 and 10000")
    if not 0 < learning_rate <= 0.01:
        raise ValueError("learning_rate must be in (0, 0.01]")
    seed_everything(seed)
    model = GhostcorpCausalLM(config)
    tokenizer = ByteTokenizer()
    windows = list(training_windows(texts, tokenizer, config.block_size))
    if not windows:
        raise ValueError("dataset produced no training windows")
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    model.train()
    losses = []
    for step in range(steps):
        x, y = windows[step % len(windows)]
        _, loss = model(x.unsqueeze(0), y.unsqueeze(0))
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        losses.append(float(loss.detach()))
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    checkpoint = out / "jarvis-native.pt"
    payload = {
        "format": FORMAT,
        "config": asdict(config),
        "seed": seed,
        "steps": steps,
        "state_dict": model.state_dict(),
    }
    torch.save(payload, checkpoint)
    digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    manifest = {
        "format": FORMAT,
        "model": "GhostcorpCausalLM",
        "tokenizer": "ByteTokenizer-v1",
        "checkpoint": checkpoint.name,
        "sha256": digest,
        "seed": seed,
        "steps": steps,
        "examples": len(texts),
        "training_windows": len(windows),
        "parameters": sum(p.numel() for p in model.parameters()),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "final_training_loss": losses[-1],
        "dataset_provenance": "caller-supplied; caller must retain rights and source manifest",
        "release_status": "research_only",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def load_native_checkpoint(checkpoint_path: str | Path, device: str = "cpu"):
    """Load only this package's native format; external checkpoints are rejected."""
    payload = torch.load(checkpoint_path, map_location=device, weights_only=True)
    if not isinstance(payload, dict) or payload.get("format") != FORMAT:
        raise ValueError("checkpoint is not a GhostCorp-native model")
    config = ModelConfig(**payload["config"])
    model = GhostcorpCausalLM(config).to(device)
    model.load_state_dict(payload["state_dict"], strict=True)
    model.eval()
    return model, ByteTokenizer(), payload
