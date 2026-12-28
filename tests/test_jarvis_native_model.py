import pytest

torch = pytest.importorskip("torch")

from app.jarvis_native.core import (
    BOS, EOS, ByteTokenizer, GhostcorpCausalLM, ModelConfig,
    load_native_checkpoint, train_from_scratch,
)


def test_byte_tokenizer_round_trip_and_boundaries():
    tokenizer = ByteTokenizer()
    ids = tokenizer.encode("GhostCorp 🛰")
    assert ids[0] == BOS and ids[-1] == EOS
    assert tokenizer.decode(ids) == "GhostCorp 🛰"


def test_model_shapes_and_causal_generation():
    config = ModelConfig(block_size=16, width=32, heads=4, layers=1)
    model = GhostcorpCausalLM(config)
    logits, loss = model(torch.tensor([[BOS, 71, 72, EOS]]),
                         torch.tensor([[71, 72, EOS, 0]]))
    assert logits.shape == (1, 4, config.vocab_size)
    assert loss is not None and torch.isfinite(loss)
    generated = model.generate(torch.tensor([[BOS, 71]]), max_new_tokens=2)
    assert generated.shape == (1, 4)


def test_train_save_reload_native_checkpoint(tmp_path):
    config = ModelConfig(block_size=16, width=32, heads=4, layers=1)
    manifest = train_from_scratch(
        ["GhostCorp builds its own intelligence.", "Jarvis is trained by GhostCorp."],
        tmp_path, config=config, steps=3, seed=123,
    )
    assert manifest["format"] == "ghostcorp-native-transformer-v1"
    assert manifest["parameters"] > 0
    assert len(manifest["sha256"]) == 64
    model, tokenizer, payload = load_native_checkpoint(tmp_path / "jarvis-native.pt")
    assert payload["seed"] == 123
    assert model(torch.tensor([[BOS, 71]]))[0].shape == (1, 2, config.vocab_size)
    assert tokenizer.decode(tokenizer.encode("Jarvis")) == "Jarvis"


def test_external_checkpoint_format_is_rejected(tmp_path):
    path = tmp_path / "external.pt"
    torch.save({"format": "some-other-model", "state_dict": {}}, path)
    with pytest.raises(ValueError, match="GhostCorp-native"):
        load_native_checkpoint(path)
