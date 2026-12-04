"""Create tiny, local-only ONNX test models. Requires the onnx test dependency."""
import argparse
import json
from pathlib import Path
import shutil

import onnx
from onnx import TensorProto, helper


def create(directory, tokenizer_root):
    directory.mkdir(parents=True, exist_ok=False)
    for name, labels in (("sentiment", ["negative", "positive"]), ("topic", ["science", "local"])):
        dest = directory / (name + "_model")
        dest.mkdir()
        for file in ("tokenizer.json", "tokenizer_config.json", "config.json"):
            shutil.copyfile(tokenizer_root / (name + "_model") / file, dest / file)
        config = json.loads((dest / "config.json").read_text())
        config["id2label"] = {str(i): label for i, label in enumerate(labels)}
        config["label2id"] = {label: i for i, label in enumerate(labels)}
        (dest / "config.json").write_text(json.dumps(config))
        # Two batch-sized logits computed from the local input; no trained weights.
        nodes = [helper.make_node("Cast", ["attention_mask"], ["mask"], to=TensorProto.FLOAT),
                 helper.make_node("ReduceMean", ["mask"], ["mean"], axes=[1], keepdims=1),
                 helper.make_node("Neg", ["mean"], ["negative"]),
                 helper.make_node("Concat", ["negative", "mean"], ["logits"], axis=1)]
        inputs = [helper.make_tensor_value_info(key, TensorProto.INT64, ["batch", "seq"])
                  for key in ("input_ids", "attention_mask")]
        output = helper.make_tensor_value_info("logits", TensorProto.FLOAT, ["batch", 2])
        graph = helper.make_graph(nodes, name + "-smoke-fixture", inputs, [output])
        model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)], ir_version=8)
        onnx.checker.check_model(model)
        onnx.save(model, dest / "model.onnx")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--tokenizer-root", type=Path, default=Path("services/news-model-api/models"))
    args = parser.parse_args()
    create(args.directory, args.tokenizer_root)
